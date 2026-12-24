#include "asteroids.h"
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static void add(Point *s, Point p) {
    s->a += p.a; s->e += p.e; s->i += p.i;
}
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
    for (size_t j=0; j<n; ++j) add(&sum, x[j]);
    Point mean = divide(sum,n);
    for (size_t j=0; j<n; ++j) {
        Point d = delta(x[j],mean);
        add(&squares, (Point){d.a*d.a, d.e*d.e, d.i*d.i});
    }
    Point sd = {sqrt(squares.a/n), sqrt(squares.e/n), sqrt(squares.i/n)};
    if (!sd.a || !sd.e || !sd.i) fail("Constant orbital feature");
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
    double *best = malloc(n * sizeof *best);
    if (!best) fail("Out of memory");
    centers[0] = x[(size_t)(sample(&seed)*n)];
    for (int c=1; c<k; ++c) {
        double sum = 0;
        for (size_t j=0; j<n; ++j) {
            double d = distance2(x[j], centers[c-1]);
            if (c == 1 || d < best[j]) best[j] = d;
            sum += best[j];
        }
        if (!(sum > 0)) fail("Too few distinct points");
        double target = sample(&seed)*sum;
        size_t j = 0;
        while (j+1 < n && target >= best[j]) target -= best[j++];
        centers[c] = x[j];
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
        for (int c=0; c<k; ++c) {
            if (!counts[c]) fail("Empty cluster");
            centers[c] = divide(sums[c],counts[c]);
        }
        if (!changed) { free(sums); free(counts); return iter; }
    }
    fail("No convergence in 300 iterations");
    return 0;
}
