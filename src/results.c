#include "results.h"
#include <errno.h>
#include <math.h>
#include <stdlib.h>
#include <sys/stat.h>

FILE *output(const char *dir, const char *name) {
    char path[4096];
    if (snprintf(path,sizeof path,"%s/%s",dir,name) >= (int)sizeof path)
        fail("Output path too long");
    FILE *f = fopen(path,"w");
    if (!f) { perror(path); exit(EXIT_FAILURE); }
    return f;
}
void finish(FILE *f) {
    if (ferror(f) || fclose(f)) fail("Output write failed");
}

double summarize(Dataset d, const Point *centers, const int *labels, Stats *stats) {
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

void write_assignments(FILE *f, Dataset d, const int *labels) {
    for (size_t j=0; j<d.n; ++j) fprintf(f,"%s,%d\n",d.details[j].id,labels[j]+1);
}

void save(const char *dir, Dataset d, int k, const Point *centers,
          const int *labels, const Stats *stats, Scale scale) {
    if (mkdir(dir,0755) && errno != EEXIST) { perror(dir); exit(EXIT_FAILURE); }
    FILE *f = output(dir,"assignments.csv");
    fprintf(f,"id,cluster\n");
    write_assignments(f,d,labels);
    finish(f);
    save_clusters(dir,d.n,k,centers,stats,scale);
}

void save_clusters(const char *dir, size_t n, int k, const Point *centers,
                   const Stats *stats, Scale scale) {
    FILE *f = output(dir,"clusters.csv");
    fprintf(f,"cluster,count,percent,a,e,i,diameter_n,diameter_mean,albedo_n,albedo_mean,sse\n");
    for (int c=0; c<k; ++c) {
        Stats s = stats[c];
        Point p = centers[c];
        fprintf(f,"%d,%zu,%.8f,%.17g,%.17g,%.17g,%zu,",c+1,s.count,100.0*s.count/n,
                p.a*scale.sd.a+scale.mean.a,p.e*scale.sd.e+scale.mean.e,
                p.i*scale.sd.i+scale.mean.i,s.diam_n);
        if (s.diam_n) fprintf(f,"%.17g",s.diam_sum/s.diam_n);
        fprintf(f,",%zu,",s.albedo_n);
        if (s.albedo_n) fprintf(f,"%.17g",s.albedo_sum/s.albedo_n);
        fprintf(f,",%.17g\n",s.sse);
    }
    finish(f);
}
