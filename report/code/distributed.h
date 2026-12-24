#ifndef DISTRIBUTED_H
#define DISTRIBUTED_H
#include "asteroids.h"
#include <sys/types.h>

Dataset read_part(const char *path, off_t start, off_t end, int *team);
size_t global_count(void);
void combine_points(Point *points, int count);
size_t combine_counts(size_t *counts, int k, size_t changed);
Point select_center(const Point *x, size_t n, const double *weights,
                    double local_weight, double fraction);
#endif
