#!/bin/sh
# Run on cn01 from the project root. No Python or compiler required.
set -eu
export LC_ALL=C OMP_DYNAMIC=FALSE
out=${1:-build/benchmark_omp}
mkdir -p "$out"
reference="$out/seq"
check_numbers() {
    # Headers, missing fields and counts must match. Allow rounding in sums.
    awk -F, '
    NR==FNR {ref[FNR]=$0; rows=FNR; next}
    FNR==1 {if ($0!=ref[1]) exit 1; next}
    {
        if (NF!=split(ref[FNR],r,",")) exit 1
        for(i=1;i<=NF;i++) {
            if ($i==r[i]) continue
            if ($i=="" || r[i]=="" || i==1 || i==2 || i==7 || i==9) exit 1
            diff=$i-r[i]; if (diff<0) diff=-diff
            scale=r[i]<0 ? -r[i] : r[i]
            if (diff>1e-9*(1+scale)) exit 1
        }
    }
    END {if (FNR!=rows) exit 1}' "$1" "$2"
}
run() {
    mode=$1
    dir="$out/$mode"
    if [ "$mode" = seq ]; then
        ./build/sequential data/dataset.csv "$dir" 5 > "$dir.csv"
    else
        threads=${mode#omp}
        OMP_NUM_THREADS=$threads ./build/openmp data/dataset.csv "$dir" 5 > "$dir.csv" 2>"$dir.log" || {
            cat "$dir.log" >&2; exit 1
        }
        grep -qx "threads=$threads" "$dir.log"
    fi
    if [ "$round" = 0 ] && [ "$mode" = seq ]; then
        cp "$reference/assignments.csv" "$out/reference.csv"
        cp "$reference/clusters.csv" "$out/reference_clusters.csv"
        tail -1 "$dir.csv" > "$out/reference_time.csv"
        printf 'round,mode,%s\n' "$(head -1 "$dir.csv")" > "$out/times.csv"
    fi
    cmp "$out/reference.csv" "$dir/assignments.csv"
    check_numbers "$out/reference_clusters.csv" "$dir/clusters.csv"
    awk -F, 'NR==1 {for(i=1;i<=5;i++) r[i]=$i; next}
        FNR==2 {for(i=1;i<=4;i++) if ($i!=r[i]) exit 1
                d=$5-r[5]; if (d<0) d=-d
                if(d>1e-9*(1+r[5])) exit 1}' "$out/reference_time.csv" "$dir.csv"
    if [ "$round" != 0 ]; then
        printf '%s,%s,%s\n' "$round" "$mode" "$(tail -1 "$dir.csv")" >> "$out/times.csv"
    fi
}
for round in 0 1 2 3 4 5; do
    echo "round=$round"
    case $((round % 3)) in
        0) run seq; run omp1; run omp2 ;;
        1) run omp1; run omp2; run seq ;;
        2) run omp2; run seq; run omp1 ;;
    esac
done
sha256sum "$out/reference.csv" "$out/omp1/assignments.csv" "$out/omp2/assignments.csv"
