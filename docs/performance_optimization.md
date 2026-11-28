# Cached-snapshot performance comparison

The comparison isolates the CSV projection and cleaning changes in `4c7c7ac`
against the preceding benchmark-capable implementation in `73d1d2b`. It uses
the same fixed input files and runs the full local workflow through CSV and PNG
export. Source listing and downloads are outside the timed work.

## Input and environment

- Windows 11 build 26300, Intel Core i5-8250U, 7.92 GiB installed RAM.
- Python 3.14.5, pandas 3.0.3, NumPy 2.4.6, Matplotlib 3.10.9, psutil 7.2.2.
- Twelve cached Divvy CSVs for October 2025 through September 2026. The sample
  takes the first 40,000 data records per file in original file order. Use it as
  a fixed workload for performance measurement.
- 480,000 loaded rows and 479,809 retained rows in each run.
- SHA-256 of the sorted per-file digest listing was
  `78cbcbc17c856661603bcfa4a3adbaf54815a3a15b112d1644792c79d8461175`.
  The listing uses `filename hash` and one LF per line.
- The runner samples this Python process's RSS every 100 ms. Startup before
  `main()` is outside the measurement. Stage times use a monotonic clock.

## Reproduce

Take the same locally cached source months. Use the CSV reader to take complete
records, which can span more than one physical line. Run this from the repository
root with the pinned direct dependencies installed:

```python
import csv
import hashlib
from itertools import islice
from pathlib import Path

sample = Path("data/staging/benchmark_sample")
sample.mkdir(parents=True, exist_ok=True)
for raw in sorted(Path("data/raw").glob("*.csv")):
    output = sample / raw.name
    with raw.open(encoding="utf-8", newline="") as source:
        with output.open("w", encoding="utf-8", newline="") as target:
            csv.writer(target, lineterminator="\n").writerows(
                islice(csv.reader(source), 40_001)
            )
    with output.open("rb") as written:
        print(output.name, hashlib.file_digest(written, "sha256").hexdigest())
```

Use the same sample directory in both revisions. Run each revision once for
warmup, then alternate one baseline and one optimized run for three measured
pairs. Use the same output root, pass the same options, and check hashes and row
counts before interpreting the comparison. Run one pipeline process at a time.

```powershell
python main.py --measure-performance --cached-snapshot data/staging/benchmark_sample --output-root data/staging/benchmark
```

## Measurements

| Run | Baseline elapsed | Optimized elapsed | Baseline peak RSS | Optimized peak RSS |
| --- | ---: | ---: | ---: | ---: |
| Warmup | 21.51 s | 18.54 s | 490.55 MiB | 354.80 MiB |
| 1 | 25.38 s | 18.76 s | 505.25 MiB | 352.85 MiB |
| 2 | 19.73 s | 17.69 s | 519.79 MiB | 352.80 MiB |
| 3 | 20.20 s | 18.25 s | 498.07 MiB | 352.77 MiB |
| Median of measured runs | **20.20 s** | **18.25 s** | **505.25 MiB** | **352.80 MiB** |

Sampled peak RSS fell **30.2%** on this workload. Median CSV loading time
fell from 2.43 s to 1.91 s and median cleaning time from 7.02 s to 5.61 s.
The cleaned CSV and eight summary tables matched by SHA-256.

## Tradeoffs

The CLI reads seven source fields at most, builds one eligibility mask, and
releases the raw frame after cleaning. The cleaner still deduplicates globally
in source order and preserves compatible CSV outputs. Peak RSS is sampled, so
the measured maximum can miss short-lived allocations. Wall-clock results can
vary with file-system activity in the synchronized workspace.

The historical full-data result remains in [the performance baseline](performance_baseline.md).
The before-and-after sample cannot establish full-production time or memory.
Available RAM during the sprint was below the historical peak, so the final
revision was verified end-to-end using the fixed sample.
