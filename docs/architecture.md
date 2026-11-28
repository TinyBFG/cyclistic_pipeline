# Pipeline architecture

```mermaid
flowchart LR
    source["Divvy listing and ZIP archive"] --> acquire["Validated acquisition"]
    acquire --> raw["Active raw CSVs + source manifest"]
    cache["Fixed cached snapshot"] --> load["Load analytical columns"]
    raw --> load
    load --> clean["Parse, filter and deduplicate across months"]
    clean --> analytics["Aggregate and reconcile ride activity"]
    clean --> processed["Processed ride CSV"]
    analytics --> tables["BI and companion CSVs"]
    analytics --> charts["Headless PNG charts"]
    tables --> receipt["Successful refresh receipt"]
    raw --> receipt
```

| Module | Responsibility |
| --- | --- |
| `main.py` | CLI, workspace locking, source selection, orchestration, log messages, and the refresh eligibility and receipt checks. |
| `src/download_data.py` | Listings, retries, ZIP validation, provenance comparison, temporary extraction and snapshot recovery. |
| `src/load_data.py` and `src/clean_data.py` | Schema checks, column projection, timestamp and duration processing, eligibility and deterministic global deduplication. |
| `src/analyze_data.py` | Companion summaries and activity aggregation, count and duration reconciliation, and table exports. |
| `src/visualize_data.py` | Matplotlib charts with the offscreen renderer. |
| `src/utils.py` and `src/performance.py` | Directory and OS lock handling, monotonic stage timings and sampled process memory. |

The rolling window uses the newest 12 distinct months listed. It can span
more than 12 calendar months when publications are missing. The manifest
records source identity and the size and hash of each local CSV. Acquisition
validates files before installing them and supports recovery if replacing an
active snapshot is interrupted. Routine tests exercise these paths with small
local fixtures.

The pipeline combines the selected input columns to preserve global first-valid
deduplication. One input frame and one eligibility mask reduce the measured
memory cost. See [performance measurements](performance_optimization.md) for
the reproducible sample benchmark and its limitations.

The runner checks duration and required fields, then reconciles the
multidimensional activity table before replacing the cleaned CSV. Table and
PNG writes follow. Each CSV replaces its previous complete file atomically.
A failure can still leave a mix of artifact versions across files. Consumers
should wait for a successful run before reading a complete new set.
The refresh receipt binds the source manifest and activity CSV after the
pipeline completes.

Cached mode reads an immutable monthly file set and bypasses acquisition.
Recurring refresh uses the regular managed snapshot and one workspace lock.
The Windows helper captures the latest run's log and exit status in its own
workspace. [Refresh setup](refresh_setup.md)
