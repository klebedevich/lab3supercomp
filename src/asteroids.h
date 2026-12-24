#ifndef ASTEROIDS_H
#define ASTEROIDS_H
#include <stddef.h>

typedef struct { double a, e, i; } Point;
typedef struct { char id[32]; double diameter, albedo; } Details;
typedef struct {
    size_t rows, n;
    Point *points;
    Details *details;
} Dataset;
typedef struct { Point mean, sd; } Scale;

void fail(const char *message);
Dataset load_csv(const char *path);
Scale standardize(Point *x, size_t n);
int kmeans(const Point *x, size_t n, int k, Point *centers, int *labels);
double distance2(Point x, Point y);
#endif
