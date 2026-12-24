#ifndef RESULTS_H
#define RESULTS_H
#include "asteroids.h"
#include <stdio.h>

typedef struct {
    size_t count, diam_n, albedo_n;
    double diam_sum, albedo_sum, sse;
} Stats;

FILE *output(const char *dir, const char *name);
void finish(FILE *f);
double summarize(Dataset d, const Point *centers, const int *labels, Stats *stats);
void write_assignments(FILE *f, Dataset d, const int *labels);
void save_clusters(const char *dir, size_t n, int k, const Point *centers,
                   const Stats *stats, Scale scale);
void save(const char *dir, Dataset d, int k, const Point *centers,
          const int *labels, const Stats *stats, Scale scale);
#endif
