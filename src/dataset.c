#define _POSIX_C_SOURCE 200809L
#include "distributed.h"
#ifdef _OPENMP
#include <omp.h>
#include <sys/stat.h>
#endif
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void invalid(size_t line, const char *reason) {
    fprintf(stderr, "CSV line %zu: %s\n", line, reason);
    exit(EXIT_FAILURE);
}

// В этом наборе одна запись занимает одну строку. Сохраняем пустые поля
// и обрабатываем запятые и двойные кавычки внутри кавычек.
static int split(char *p, char **fields, size_t line) {
    int count = 0;
    for (;;) {
        if (count == 45) invalid(line, "too many columns");
        char *out = p;
        fields[count++] = out;
        if (*p == '"') {
            ++p;
            for (;;) {
                if (!*p) invalid(line, "unterminated quote");
                if (*p == '"') {
                    ++p;
                    if (*p != '"') break;
                }
                *out++ = *p++;
            }
            if (*p && *p != ',') invalid(line, "unexpected text after quote");
        } else {
            p += strcspn(p, ",");
            out = p;
        }
        int last = !*p;
        *out = 0;
        if (last) return count;
        ++p;
    }
}

static char *trim(char *s) {
    while (isspace((unsigned char)*s)) ++s;
    size_t n = strlen(s);
    while (n && isspace((unsigned char)s[n-1])) s[--n] = 0;
    return s;
}

static double number(char *s, size_t line, int optional) {
    s = trim(s);
    if (optional && !*s) return NAN;
    char *end;
    double v = strtod(s, &end);
    if (s == end || *end || !isfinite(v)) invalid(line, "invalid number");
    return v;
}

static Dataset read_range(const char *path, off_t start, off_t end) {
    FILE *file = fopen(path, "r");
    if (!file) { perror(path); exit(EXIT_FAILURE); }
    Dataset d = {0};
    char *buf = NULL, *fields[45];
    size_t size = 0, capacity = 0, line = 0;
    enum { ID, A, E, I, DIAM, ALBEDO, CLASS, NCOLS };
    const char *names[] = {"id","a","e","i","diameter","albedo","class"};
    int col[NCOLS];
    off_t pos = 0;
    ssize_t bytes;
    while ((line == 0 || end < 0 || pos < end) &&
           (bytes = getline(&buf, &size, file)) >= 0) {
        pos += bytes;
        ++line;
        buf[strcspn(buf, "\r\n")] = 0;
        if (split(buf, fields, line) != 45) invalid(line, "expected 45 columns");
        if (line == 1) {
            for (int j = 0; j < NCOLS; ++j) {
                int b = 0;
                while (b < 45 && strcmp(fields[b], names[j])) ++b;
                if (b == 45) invalid(line, names[j]);
                col[j] = b;
            }
            // Берём записи, начало которых попало в [start, end).
            // Если граница ровно на начале строки, читаем только предыдущий LF.
            if (start > pos) {
                if (fseeko(file, start-1, SEEK_SET)) fail("Cannot seek in CSV");
                bytes = getline(&buf, &size, file);
                if (bytes < 0) fail("Cannot read CSV boundary");
                pos = start-1 + bytes;
            }
            continue;
        }
        ++d.rows;
        if (strcmp(trim(fields[col[CLASS]]), "MBA")) continue;
        if (d.n == capacity) {
            capacity = capacity ? 2 * capacity : 4096;
            d.points = realloc(d.points, capacity * sizeof *d.points);
            d.details = realloc(d.details, capacity * sizeof *d.details);
            if (!d.points || !d.details) fail("Out of memory");
        }
        Point x = {number(fields[col[A]], line, 0), number(fields[col[E]], line, 0),
                   number(fields[col[I]], line, 0)};
        if (x.a <= 0 || x.e < 0 || x.e >= 1 || x.i < 0 || x.i > 180)
            invalid(line, "invalid orbit");
        Details *r = &d.details[d.n];
        char *id = trim(fields[col[ID]]);
        if (!*id || strlen(id) >= sizeof r->id || strpbrk(id, ",\"")) invalid(line,"bad id");
        strcpy(r->id, id);
        r->diameter = number(fields[col[DIAM]], line, 1);
        r->albedo = number(fields[col[ALBEDO]], line, 1);
        d.points[d.n++] = x;
    }
    if (ferror(file) || (!feof(file) && (end < 0 || pos < end))) fail("CSV read error");
    free(buf);
    fclose(file);
    return d;
}

// Один процесс обрабатывает [start,end). В гибридном режиме каждый
// поток работает только внутри диапазона своего MPI-процесса.
Dataset read_part(const char *path, off_t start, off_t end, int *team) {
#ifndef _OPENMP
    *team = 1;
    return read_range(path, start, end);
#else
    off_t span = end - start;
    Dataset *parts = calloc(omp_get_max_threads(), sizeof *parts);
    if (!parts) fail("Out of memory");
    int threads = 0;
    #pragma omp parallel
    {
        int t = omp_get_thread_num(), nt = omp_get_num_threads();
        if (t == 0) threads = nt;
        parts[t] = read_range(path, start + span*t/nt, start + span*(t+1)/nt);
    }
    *team = threads;
    // Сохраняем порядок строк и, следовательно, индексы для K-means++.
    Dataset d = parts[0];
    size_t total = 0;
    for (int t=0; t<threads; ++t) total += parts[t].n;
    if (total > d.n) {
        d.points = realloc(d.points, total * sizeof *d.points);
        d.details = realloc(d.details, total * sizeof *d.details);
        if (!d.points || !d.details) fail("Out of memory");
    }
    for (int t=1; t<threads; ++t) {
        Dataset part = parts[t];
        d.rows += part.rows;
        if (part.n) {
            memcpy(d.points+d.n, part.points, part.n*sizeof *d.points);
            memcpy(d.details+d.n, part.details, part.n*sizeof *d.details);
            d.n += part.n;
        }
        free(part.points);
        free(part.details);
    }
    free(parts);
    return d;
#endif
}

Dataset load_csv(const char *path) {
    int team;
#ifndef _OPENMP
    Dataset d = read_part(path,0,-1,&team);
#else
    struct stat st;
    if (stat(path, &st) || !S_ISREG(st.st_mode)) fail("Expected a regular CSV file");
    Dataset d = read_part(path,0,st.st_size,&team);
    fprintf(stderr,"threads=%d\n",team);
#endif
    if (!d.n) fail("No MBA objects");
    return d;
}
