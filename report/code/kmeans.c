#include "asteroids.h"
#ifdef USE_MPI
#include "distributed.h"
#endif
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static void add(Point *s, Point p) {
    s->a += p.a; s->e += p.e; s->i += p.i;
}
#ifdef _OPENMP
// Каждый поток складывает координаты в собственную копию Point.
#pragma omp declare reduction(point_sum : Point : add(&omp_out, omp_in)) initializer(omp_priv = (Point){0})
#endif
static Point divide(Point p, size_t n) {
    return (Point){p.a/n, p.e/n, p.i/n};
}
static Point delta(Point x, Point y) {
    return (Point){x.a-y.a, x.e-y.e, x.i-y.i};
}
double distance2(Point x, Point y) {
    Point d = delta(x,y);
    return d.a*d.a + d.e*d.e + d.i*d.i;
}

Scale standardize(Point *x, size_t n) {
    Point sum = {0}, squares = {0};
#ifdef _OPENMP
    #pragma omp parallel for schedule(static) reduction(point_sum:sum)
#endif
    for (size_t j=0; j<n; ++j) add(&sum, x[j]);
    size_t total = n;
#ifdef USE_MPI
    total = global_count();
    combine_points(&sum,1);
#endif
    Point mean = divide(sum,total);
#ifdef _OPENMP
    #pragma omp parallel for schedule(static) reduction(point_sum:squares)
#endif
    for (size_t j=0; j<n; ++j) {
        Point d = delta(x[j],mean);
        add(&squares, (Point){d.a*d.a, d.e*d.e, d.i*d.i});
    }
#ifdef USE_MPI
    combine_points(&squares,1);
#endif
    Point sd = {sqrt(squares.a/total), sqrt(squares.e/total), sqrt(squares.i/total)};
    if (!sd.a || !sd.e || !sd.i) fail("Constant orbital feature");
#ifdef _OPENMP
    #pragma omp parallel for schedule(static)
#endif
    for (size_t j=0; j<n; ++j) {
        Point d = delta(x[j],mean);
        x[j] = (Point){d.a/sd.a, d.e/sd.e, d.i/sd.i};
    }
    return (Scale){mean,sd};
}

// Фиксированный генератор для одинаковой инициализации на Mac и Linux.
static double sample(uint32_t *state) {
    *state = *state * 1664525u + 1013904223u;
    return *state / 4294967296.0;
}

// K-means++: вероятность выбора следующей точки пропорциональна
// квадрату расстояния до ближайшего из уже выбранных центров.
static void initialize(const Point *x, size_t n, Point *centers, int k) {
    uint32_t seed = 42;
    double *best = malloc((n ? n : 1) * sizeof *best);
    if (!best) fail("Out of memory");
#ifdef USE_MPI
    centers[0] = select_center(x,n,NULL,(double)n,sample(&seed));
#else
    centers[0] = x[(size_t)(sample(&seed)*n)];
#endif
    for (int c=1; c<k; ++c) {
        double sum = 0;
        for (size_t j=0; j<n; ++j) {
            double d = distance2(x[j], centers[c-1]);
            if (c == 1 || d < best[j]) best[j] = d;
            sum += best[j];
        }
#ifdef USE_MPI
        centers[c] = select_center(x,n,best,sum,sample(&seed));
#else
        if (!(sum > 0)) fail("Too few distinct points");
        double target = sample(&seed)*sum;
        size_t j = 0;
        while (j+1 < n && target >= best[j]) target -= best[j++];
        centers[c] = x[j];
#endif
    }
    free(best);
}

int kmeans(const Point *x, size_t n, int k, Point *centers, int *labels) {
    initialize(x,n,centers,k);
    Point *sums = calloc(k,sizeof *sums);
    size_t *counts = calloc(k,sizeof *counts);
    if (!sums || !counts) fail("Out of memory");
    for (size_t j=0; j<n; ++j) labels[j] = -1;
    for (int iter=1; iter<=300; ++iter) {
        memset(sums,0,k*sizeof *sums);
        memset(counts,0,k*sizeof *counts);
        size_t changed = 0;
#ifdef _OPENMP
        #pragma omp parallel for schedule(static) reduction(+:changed,counts[:k]) reduction(point_sum:sums[:k])
#endif
        for (size_t j=0; j<n; ++j) {
            int nearest = 0;
            double best = distance2(x[j],centers[0]);
            for (int c=1; c<k; ++c) {
                double d = distance2(x[j],centers[c]);
                if (d < best) { best = d; nearest = c; }
            }
            changed += labels[j] != nearest;
            labels[j] = nearest;
            add(&sums[nearest], x[j]);
            ++counts[nearest];
        }
#ifdef USE_MPI
        combine_points(sums,k);
        changed = combine_counts(counts,k,changed);
#endif
        for (int c=0; c<k; ++c) {
            if (!counts[c]) fail("Empty cluster");
            centers[c] = divide(sums[c],counts[c]);
        }
        if (!changed) { free(sums); free(counts); return iter; }
    }
    fail("No convergence in 300 iterations");
    return 0;
}
