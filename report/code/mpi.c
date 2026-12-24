#define _POSIX_C_SOURCE 200809L
#include "distributed.h"
#include "results.h"
#include <mpi.h>
#ifdef _OPENMP
#include <omp.h>
#endif
#include <errno.h>
#include <limits.h>
#include <stdlib.h>
#include <sys/stat.h>

static int rank, ranks;
static size_t total;
static double *weights_by_rank;

void fail(const char *message) {
    fprintf(stderr,"Rank %d: %s\n",rank,message);
#ifdef _OPENMP
    // MPI_THREAD_FUNNELED разрешает вызовы MPI только из главного потока.
    if (omp_get_thread_num() != 0) exit(EXIT_FAILURE);
#endif
    MPI_Abort(MPI_COMM_WORLD,1);
    exit(EXIT_FAILURE);
}

static void *allocate(size_t n, size_t size) {
    void *p = calloc(n ? n : 1,size);
    if (!p) fail("Out of memory");
    return p;
}

size_t global_count(void) { return total; }

// Передаём по три координаты без зависимости от выравнивания структуры.
void combine_points(Point *points, int count) {
    double sums[3*count];
    for (int c=0; c<count; ++c) {
        sums[3*c] = points[c].a;
        sums[3*c+1] = points[c].e;
        sums[3*c+2] = points[c].i;
    }
    MPI_Allreduce(MPI_IN_PLACE,sums,3*count,MPI_DOUBLE,MPI_SUM,MPI_COMM_WORLD);
    for (int c=0; c<count; ++c)
        points[c] = (Point){sums[3*c],sums[3*c+1],sums[3*c+2]};
}

size_t combine_counts(size_t *counts, int k, size_t changed) {
    unsigned long long data[k+1];
    for (int c=0; c<k; ++c) data[c] = counts[c];
    data[k] = changed;
    MPI_Allreduce(MPI_IN_PLACE,data,k+1,MPI_UNSIGNED_LONG_LONG,MPI_SUM,MPI_COMM_WORLD);
    for (int c=0; c<k; ++c) counts[c] = data[c];
    return data[k];
}

// K-means++: один случайный порог на всю выборку. Все процессы видят
// одинаковые веса частей. Только владелец выбранной точки ищет её локально.
Point select_center(const Point *x, size_t n, const double *weights,
                    double local_weight, double fraction) {
    MPI_Allgather(&local_weight,1,MPI_DOUBLE,weights_by_rank,1,MPI_DOUBLE,MPI_COMM_WORLD);
    double sum = 0;
    for (int r=0; r<ranks; ++r) sum += weights_by_rank[r];
    if (!(sum > 0)) fail("Too few distinct points");
    double target = fraction*sum;
    int owner = 0;
    while (owner < ranks && target >= weights_by_rank[owner])
        target -= weights_by_rank[owner++];
    if (owner == ranks) fail("Invalid sampling threshold");
    double xyz[3];
    if (rank == owner) {
        size_t j = 0;
        if (weights) {
            while (j<n && target>=weights[j]) target -= weights[j++];
        } else j = (size_t)target;
        if (j>=n) fail("Invalid center index");
        xyz[0] = x[j].a; xyz[1] = x[j].e; xyz[2] = x[j].i;
    }
    MPI_Bcast(xyz,3,MPI_DOUBLE,owner,MPI_COMM_WORLD);
    return (Point){xyz[0],xyz[1],xyz[2]};
}

static double reduce_stats(Stats *s, int k) {
    unsigned long long counts[3*k];
    double values[3*k];
    for (int c=0; c<k; ++c) {
        counts[3*c] = s[c].count;
        counts[3*c+1] = s[c].diam_n;
        counts[3*c+2] = s[c].albedo_n;
        values[3*c] = s[c].diam_sum;
        values[3*c+1] = s[c].albedo_sum;
        values[3*c+2] = s[c].sse;
    }
    MPI_Allreduce(MPI_IN_PLACE,counts,3*k,MPI_UNSIGNED_LONG_LONG,MPI_SUM,MPI_COMM_WORLD);
    MPI_Allreduce(MPI_IN_PLACE,values,3*k,MPI_DOUBLE,MPI_SUM,MPI_COMM_WORLD);
    double sse = 0;
    for (int c=0; c<k; ++c) {
        s[c] = (Stats){counts[3*c],counts[3*c+1],counts[3*c+2],
                       values[3*c],values[3*c+1],values[3*c+2]};
        sse += s[c].sse;
    }
    return sse;
}

// Отправляем готовые строки CSV один раз. Порядок рангов совпадает
// с порядком диапазонов в файле. Только ранг 0 пишет на диск.
static void gather_csv(const char *dir, Dataset d, const int *labels) {
    char *buf = NULL;
    size_t len = 0;
    FILE *mem = open_memstream(&buf,&len);
    if (!mem) fail("Cannot allocate CSV buffer");
    write_assignments(mem,d,labels);
    finish(mem);
    if (len > INT_MAX) fail("Local output too large for MPI_Gatherv");
    int bytes = (int)len, *sizes = NULL, *offsets = NULL, size = 0;
    char *all = NULL;
    if (!rank) {
        sizes = allocate(ranks,sizeof *sizes);
        offsets = allocate(ranks,sizeof *offsets);
    }
    MPI_Gather(&bytes,1,MPI_INT,sizes,1,MPI_INT,0,MPI_COMM_WORLD);
    if (!rank) {
        for (int r=0; r<ranks; ++r) {
            if (sizes[r] > INT_MAX-size) fail("CSV too large for MPI_Gatherv");
            offsets[r] = size;
            size += sizes[r];
        }
        all = allocate(size,1);
    }
    MPI_Gatherv(buf,bytes,MPI_CHAR,all,sizes,offsets,MPI_CHAR,0,MPI_COMM_WORLD);
    if (!rank) {
        if (mkdir(dir,0755) && errno!=EEXIST) fail("Cannot create output directory");
        FILE *f = output(dir,"assignments.csv");
        fprintf(f,"id,cluster\n");
        if (fwrite(all,1,size,f)!=(size_t)size) fail("CSV write failed");
        finish(f);
    }
    free(buf); free(all); free(sizes); free(offsets);
}

int main(int argc, char **argv) {
#ifdef _OPENMP
    int provided;
    MPI_Init_thread(&argc,&argv,MPI_THREAD_FUNNELED,&provided);
    if (provided < MPI_THREAD_FUNNELED) fail("MPI_THREAD_FUNNELED is required");
    omp_set_dynamic(0);
#else
    MPI_Init(&argc,&argv);
#endif
    MPI_Comm_rank(MPI_COMM_WORLD,&rank);
    MPI_Comm_size(MPI_COMM_WORLD,&ranks);
    if (argc!=4) fail("Usage: mpi INPUT.csv OUTPUT_DIR K");
    char *end;
    long arg = strtol(argv[3],&end,10);
    if (*end || arg<1 || arg>100) fail("Expected K in 1..100");
    int k = (int)arg;
    char host[MPI_MAX_PROCESSOR_NAME];
    int length;
    MPI_Get_processor_name(host,&length);
    const char *threads = getenv("OMP_NUM_THREADS");

    MPI_Barrier(MPI_COMM_WORLD);
    double start = MPI_Wtime();
    struct stat st;
    if (stat(argv[1],&st) || !S_ISREG(st.st_mode)) fail("Expected regular input file");
    int team;
    Dataset d = read_part(argv[1],st.st_size*rank/ranks,st.st_size*(rank+1)/ranks,&team);
    unsigned long long sizes[2] = {d.rows,d.n};
    MPI_Allreduce(MPI_IN_PLACE,sizes,2,MPI_UNSIGNED_LONG_LONG,MPI_SUM,MPI_COMM_WORLD);
    total = sizes[1];
    if (total < (size_t)k) fail("K exceeds sample size");
    double loaded = MPI_Wtime();
    Scale scale = standardize(d.points,d.n);
    double normalized = MPI_Wtime();
    weights_by_rank = allocate(ranks,sizeof(double));
    Point *centers = allocate(k,sizeof *centers);
    Stats *stats = allocate(k,sizeof *stats);
    int *labels = allocate(d.n,sizeof *labels);
    int iters = kmeans(d.points,d.n,k,centers,labels);
    double clustered = MPI_Wtime();
    summarize(d,centers,labels,stats);
    double sse = reduce_stats(stats,k);
    double counted = MPI_Wtime();
    gather_csv(argv[2],d,labels);
    if (!rank) save_clusters(argv[2],total,k,centers,stats,scale);
    double saved = MPI_Wtime();
    double times[] = {loaded-start,normalized-loaded,clustered-normalized,
                      counted-clustered,saved-counted,saved-start}, max_times[6];
    MPI_Reduce(times,max_times,6,MPI_DOUBLE,MPI_MAX,0,MPI_COMM_WORLD);
    fprintf(stderr,"rank=%d host=%s OMP_NUM_THREADS=%s team=%d rows=%zu mba=%zu\n",
            rank,host,threads ? threads : "unset",team,d.rows,d.n);
    if (!rank) {
        puts("rows,mba,k,iterations,sse,load_s,normalize_s,kmeans_s,stats_s,save_s,total_s");
        printf("%llu,%zu,%d,%d,%.10f",sizes[0],total,k,iters,sse);
        for (int j=0; j<6; ++j) printf(",%.6f",max_times[j]);
        putchar('\n');
    }
    free(weights_by_rank); free(labels); free(stats); free(centers);
    free(d.points); free(d.details);
    MPI_Finalize();
    return 0;
}
