CC ?= cc
CFLAGS ?= -O3 -std=c11 -Wall -Wextra -Wpedantic -ffp-contract=off
SOURCES = src/sequential.c src/dataset.c src/kmeans.c

build/sequential: $(SOURCES) src/asteroids.h
	mkdir -p build
	$(CC) $(CFLAGS) $(SOURCES) -o $@ -lm

.PHONY: run verify
run: build/sequential
	./build/sequential data/dataset.csv build/seq 5

verify: run
	python3 scripts/verify.py data/mba.csv build/seq
