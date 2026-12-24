CC ?= cc
CFLAGS ?= -O3 -std=c11 -Wall -Wextra -Wpedantic -ffp-contract=off
COMMON = src/dataset.c src/kmeans.c src/results.c
SOURCES = src/sequential.c $(COMMON)

build/sequential: $(SOURCES) src/asteroids.h src/results.h src/distributed.h
	mkdir -p build
	$(CC) $(CFLAGS) $(SOURCES) -o $@ -lm

.PHONY: run verify
run: build/sequential
	./build/sequential data/dataset.csv build/seq 5

verify: run
	python3 scripts/verify.py data/dataset.csv build/seq

OMP_CC ?= $(CC)
build/openmp: $(SOURCES) src/asteroids.h src/results.h src/distributed.h
	mkdir -p build
	$(OMP_CC) $(CFLAGS) -fopenmp $(SOURCES) -o $@ -lm

MPICC ?= mpicc
build/mpi: src/mpi.c $(COMMON) src/asteroids.h src/results.h src/distributed.h
	mkdir -p build
	$(MPICC) $(CFLAGS) -DUSE_MPI src/mpi.c $(COMMON) -o $@ -lm

build/hybrid: src/mpi.c $(COMMON) src/asteroids.h src/results.h src/distributed.h
	mkdir -p build
	$(MPICC) $(CFLAGS) -DUSE_MPI -fopenmp src/mpi.c $(COMMON) -o $@ -lm
