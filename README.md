# Cyclistic Bike-Share Case Study

This project completes the Google Data Analytics Cyclistic case study using Python.

## Business Question

How do annual members and casual riders use Cyclistic bikes differently?

## Project Purpose

The pipeline compares annual member and casual ride activity across the
12 most recently published months. It prepares validated descriptive
evidence for the analyst's membership-conversion work.

The stack is Python, pandas, Matplotlib, and pytest. The pipeline validates
source files before replacing the local snapshot, deduplicates eligible rides
across months, and reconciles BI counts and duration against cleaned rides.
On a fixed 480,000-row benchmark, median sampled peak memory fell 30.2%.
[Architecture](docs/architecture.md) ·
[Benchmark methodology](docs/performance_optimization.md) ·
[Data dictionary](docs/data_dictionary.md)

## Folder Structure

```text
cyclistic_case_study/
├── data/
│   ├── raw/          # Active rolling 12-month raw Divvy snapshot
│   ├── processed/    # Cleaned combined dataset is exported here
│   ├── sample/       # Small sample data for tests and examples
│   └── staging/      # Temporary download/extraction workspace
├── docs/
│   ├── bi_export_guide.md
│   ├── cleaning_methodology.md
│   ├── final_case_study.md
│   └── performance_baseline.md
├── outputs/
│   ├── charts/       # Exported PNG visualizations
│   ├── tables/       # Exported CSV summary tables
│   └── final_report/ # Optional location for final report exports
├── src/
│   ├── download_data.py
│   ├── load_data.py
│   ├── clean_data.py
│   ├── analyze_data.py
│   ├── visualize_data.py
│   └── utils.py
├── tests/
│   ├── test_analyze_data.py
│   └── test_clean_data.py
├── main.py
└── requirements.txt
```

## Data Source

See [data sources and licensing](docs/data_sources.md) for attribution and
the terms governing the trip history.

The project uses the official Divvy trip-data source:

https://divvy-tripdata.s3.amazonaws.com/index.html

When `python main.py` runs, the pipeline checks the official source, identifies the most recent 12 published monthly datasets, and compares those months against the local files in `data/raw/`.

The window uses the 12 most recent distinct months actually published. A missing
calendar month is skipped in favor of the next older published month. The
pipeline stops if the source lists fewer than 12 distinct months.

The snapshot manifest records the source URL, object size, ETag and modification time,
plus each extracted CSV's size and SHA-256. A month is reused when its source
metadata and local contents match. Older snapshots without a manifest require a
one-time refresh. Downloads are staged and checked before replacement, and the
previous snapshot can be restored if publishing fails. The pipeline takes an
exclusive lock on its workspace while it runs.

The `data/raw/` folder is treated as the active rolling 12-month snapshot used for the current analysis. It should not grow into a permanent archive of every historical month.

## How to Run the Project

1. Create an isolated environment. Local verification used Python 3.14.5
   on Windows. Automated tests use Python 3.14 on Ubuntu.

```powershell
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
```

2. Run the full analysis:

```powershell
./.venv/Scripts/python.exe main.py
```

The script automatically prepares the latest raw Divvy data before loading, cleaning, analyzing, and visualizing the trips.

The script creates:

- the active raw snapshot in `data/raw/`
- `data/processed/cyclistic_cleaned.csv`
- summary tables in `outputs/tables/`
- the BI-ready `outputs/tables/ride_activity_summary.csv`
- chart images in `outputs/charts/`

## BI-Ready Export

`outputs/tables/ride_activity_summary.csv` provides a shared, compact analytical
table for Power BI and Tableau Public. It supports monthly, weekday, hourly, rider,
and bike-type filtering while preserving the totals needed to calculate a correctly
weighted average ride duration.

See [`docs/bi_export_guide.md`](docs/bi_export_guide.md) for the grain, schema,
sorting fields, weighted-average formulas, reconciliation checks, and limitations.
The guide includes Tableau construction instructions. The
[Power BI setup guide](docs/power_bi_setup.md) describes the local report and
its Desktop verification.

## Performance Benchmarking

Performance measurement is optional. In PowerShell, run the full pipeline with
measurement enabled using:

```powershell
$env:MPLBACKEND = "Agg"
./.venv/Scripts/python.exe main.py --measure-performance
```

`MPLBACKEND=Agg` uses Matplotlib's non-interactive chart renderer, allowing chart
generation without requiring a desktop GUI while still producing the normal PNG
chart files. The pipeline prints a concise report containing:

- elapsed time for each pipeline stage
- total pipeline runtime
- sampled peak process memory in MiB

Performance measurement does not replace or change the cleaned dataset, summary
tables, or charts.

For a comparable before-and-after benchmark, hold the snapshot fixed and direct
the outputs to a separate workspace:

```powershell
Get-ChildItem data/raw -Filter *.csv | Sort-Object Name | Get-FileHash -Algorithm SHA256
./.venv/Scripts/python.exe main.py --measure-performance --cached-snapshot data/raw --output-root data/staging/benchmark
```

The cached run skips the source check and reports its monthly inputs. Use a fixed,
validated snapshot with 12 official monthly CSVs. Run it separately from any
online refresh targeting its input directory. The output directory can be reused
across sequential repetitions.

1. Use the same computer and Python environment.
2. Confirm both runs use the same CSV filenames and hashes.
3. Record the Git commit being measured with `git rev-parse --short HEAD`.
4. Close resource-heavy applications and keep the computer on the same power
   setting.
5. Run the command once as a warm-up, then collect at least three measured runs.
6. Compare the median total runtime and review stage timings and sampled peak
   memory for meaningful tradeoffs.

Peak memory is sampled periodically, so it is an estimate rather than a guaranteed
observation of every short-lived memory spike. Benchmark results should remain
local unless deliberately selected as a documentation artifact.
See [`docs/performance_optimization.md`](docs/performance_optimization.md) for the
measured before-and-after comparison.

## How to Run Tests

```powershell
./.venv/Scripts/python.exe -m pytest
```

The tests use small sample data and do not require the full Divvy dataset.

## Expected Outputs

The project produces:

- a clear business task statement
- a data source description
- an automated rolling 12-month raw-data snapshot
- documented cleaning and manipulation steps
- a reconciled BI-ready activity summary for Power BI or Tableau Public
- summary tables comparing casual riders and members
- polished charts for key usage patterns
- a case study template for analyst interpretation and recommendations

## Notes

The local pipeline maintains the latest 12 published months of official Divvy
data and produces a BI-ready CSV for the dashboard handoff.
The [local refresh guide](docs/refresh_setup.md) covers eligibility, logs and
the optional Windows task setup after review.
The [proposed v1.0.0 release notes](docs/release_notes_v1.0.0.md) summarize changes
and verification scope.
