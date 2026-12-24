#define _POSIX_C_SOURCE 200809L
#include "results.h"
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

void fail(const char *message) {
    fprintf(stderr,"%s\n",message);
    exit(EXIT_FAILURE);
}

static double now(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC,&ts)) fail("Clock error");
    return ts.tv_sec + 1e-9 * ts.tv_nsec;
}

int main(int argc, char **argv) {
    if (argc != 4) fail("Usage: sequential INPUT.csv OUTPUT_DIR K");
    char *end;
    long arg = strtol(argv[3],&end,10);
    if (*end || arg < 1 || arg > 100) fail("Expected K in 1..100");
    int k = (int)arg;
    double start = now();
    Dataset d = load_csv(argv[1]);
    double loaded = now();
    if (d.n < (size_t)k) fail("K exceeds sample size");
    Scale scale = standardize(d.points,d.n);
    double normalized = now();
    Point *centers = calloc(k,sizeof *centers);
    Stats *stats = calloc(k,sizeof *stats);
    int *labels = malloc(d.n*sizeof *labels);
    if (!centers || !stats || !labels) fail("Out of memory");
    int iters = kmeans(d.points,d.n,k,centers,labels);
    double clustered = now();
    double sse = summarize(d,centers,labels,stats);
    double counted = now();
    save(argv[2],d,k,centers,labels,stats,scale);
    double saved = now();
    puts("rows,mba,k,iterations,sse,load_s,normalize_s,kmeans_s,stats_s,save_s,total_s");
    printf("%zu,%zu,%d,%d,%.10f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n",
           d.rows,d.n,k,iters,sse,loaded-start,normalized-loaded,clustered-normalized,
           counted-clustered,saved-counted,saved-start);
    free(labels); free(stats); free(centers); free(d.details); free(d.points);
    return 0;
}
