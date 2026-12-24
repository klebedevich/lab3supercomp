#define _POSIX_C_SOURCE 200809L
#include "asteroids.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <sys/stat.h>
#include <errno.h>

typedef struct {
    size_t count, diam_n, albedo_n;
    double diam_sum, albedo_sum, sse;
} Stats;

void fail(const char *message) {
    fprintf(stderr,"%s\n",message);
    exit(EXIT_FAILURE);
}

static double now(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC,&ts)) fail("Clock error");
    return ts.tv_sec + 1e-9 * ts.tv_nsec;
}

static FILE *output(const char *dir, const char *name) {
    char path[4096];
    if (snprintf(path,sizeof path,"%s/%s",dir,name) >= (int)sizeof path)
        fail("Output path too long");
    FILE *f = fopen(path,"w");
    if (!f) { perror(path); exit(EXIT_FAILURE); }
    return f;
}
static void finish(FILE *f) {
    if (ferror(f) || fclose(f)) fail("Output write failed");
}

static double summarize(Dataset d, const Point *centers, const int *labels, Stats *stats) {
    double sse = 0;
    for (size_t j=0; j<d.n; ++j) {
        int c = labels[j];
        Stats *s = &stats[c];
        ++s->count;
        double dist = distance2(d.points[j],centers[c]);
        s->sse += dist;
        sse += dist;
        Details r = d.details[j];
        if (isfinite(r.diameter)) { s->diam_sum += r.diameter; ++s->diam_n; }
        if (isfinite(r.albedo)) { s->albedo_sum += r.albedo; ++s->albedo_n; }
    }
    return sse;
}

static void save(const char *dir, Dataset d, int k, const Point *centers,
                 const int *labels, const Stats *stats, Scale scale) {
    if (mkdir(dir,0755) && errno != EEXIST) { perror(dir); exit(EXIT_FAILURE); }
    FILE *f = output(dir,"assignments.csv");
    fprintf(f,"id,cluster\n");
    for (size_t j=0; j<d.n; ++j) fprintf(f,"%s,%d\n",d.details[j].id,labels[j]+1);
    finish(f);
    f = output(dir,"clusters.csv");
    fprintf(f,"cluster,count,percent,a,e,i,diameter_n,diameter_mean,albedo_n,albedo_mean,sse\n");
    for (int c=0; c<k; ++c) {
        Stats s = stats[c];
        Point p = centers[c];
        fprintf(f,"%d,%zu,%.8f,%.17g,%.17g,%.17g,%zu,",c+1,s.count,100.0*s.count/d.n,
                p.a*scale.sd.a+scale.mean.a,p.e*scale.sd.e+scale.mean.e,
                p.i*scale.sd.i+scale.mean.i,s.diam_n);
        if (s.diam_n) fprintf(f,"%.17g",s.diam_sum/s.diam_n);
        fprintf(f,",%zu,",s.albedo_n);
        if (s.albedo_n) fprintf(f,"%.17g",s.albedo_sum/s.albedo_n);
        fprintf(f,",%.17g\n",s.sse);
    }
    finish(f);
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
