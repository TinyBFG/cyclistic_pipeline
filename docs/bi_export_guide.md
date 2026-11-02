# BI-Ready Ride Activity Export

## Purpose

The pipeline creates a compact activity table for interactive analysis in Power BI
or Tableau Public:

`outputs/tables/ride_activity_summary.csv`

Both dashboard tools use the same CSV. Neither tool is required to run the Python
pipeline, and the project does not maintain separate Power BI and Tableau data
pipelines.

## Grain

Each row represents one unique combination of:

- `year_month`
- `day_of_week`
- `hour`
- `member_casual`
- `rideable_type`

The `day_of_week_number` column is a sorting attribute determined by
`day_of_week`; it does not create an additional analytical level.

## Schema

| Column | Type | Description |
| --- | --- | --- |
| `year_month` | text | Ride-start month formatted as `YYYY-MM` |
| `day_of_week` | text | Ride-start weekday name |
| `day_of_week_number` | integer | Monday `1` through Sunday `7` |
| `hour` | integer | Ride-start hour from `0` through `23` |
| `member_casual` | text | Rider type: `member` or `casual` |
| `rideable_type` | text | Bike type supplied by the source data |
| `total_rides` | integer | Number of cleaned rides in the group |
| `total_ride_minutes` | decimal | Sum of cleaned ride duration in minutes |

`year_month` is derived from `started_at`, not from a source filename. This matters
because a monthly source file can contain a small number of rides whose timestamps
fall near a neighboring month boundary. The `YYYY-MM` format also sorts
chronologically as text.

## Correct Weighted Average

The export intentionally stores total duration instead of a precomputed average.
Average ride duration must be calculated as:

```text
SUM(total_ride_minutes) / SUM(total_rides)
```

Do not average subgroup averages. Doing so gives small groups the same influence as
large groups and can produce an incorrect result when dashboard filters combine
multiple rows.

### Power BI Measure

```text
Average Ride Minutes =
DIVIDE(
    SUM(ride_activity_summary[total_ride_minutes]),
    SUM(ride_activity_summary[total_rides])
)
```

In Power BI, set `day_of_week` to sort by `day_of_week_number`.

### Tableau Calculated Field

```text
SUM([total_ride_minutes]) / SUM([total_rides])
```

In Tableau, sort `day_of_week` in ascending order using
`day_of_week_number` as the sort field.

## Supported Analysis

The export supports:

- total rides and total ride duration
- correctly weighted average ride duration
- monthly trends across calendar years
- weekday and hourly usage patterns
- member-versus-casual comparisons
- bike-type comparisons
- interactive filtering across all included dimensions

The baseline dataset produced 8,079 grouped rows from 6,166,404 cleaned rides in a
read-only schema trial.

## Reconciliation Guarantees

Before export, the pipeline verifies that:

- the sum of `total_rides` equals the number of cleaned rides
- the sum of `total_ride_minutes` matches cleaned `ride_length` within a strict
  floating-point tolerance

If either check fails, the pipeline raises an error instead of exporting an
incorrect BI summary.

## Intentional Limitations

This table does not support:

- individual ride inspection
- median or percentile ride duration
- ride-duration distributions
- exact calendar-date analysis
- station or route analysis
- unique rider counts, because the source has no rider identifier

Station analysis remains in the separate top-station CSV files. Adding station
names to the activity grain would substantially increase row count and mix a
different analytical subject into the primary activity table.

## Refresh Workflow

Run the pipeline normally:

```powershell
python main.py
```

The pipeline refreshes `ride_activity_summary.csv` along with the existing cleaned
dataset, summary tables, and charts. Power BI or Tableau can then refresh from the
updated CSV without participating in data acquisition, cleaning, or validation.
