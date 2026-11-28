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

Missing rider and bike classifications are excluded during cleaning. Rider types
are restricted to `member` and `casual`. Bike types retain the source values.
Valid rides with missing station names contribute to the activity table.

## Reconciliation Guarantees

Before export, the pipeline verifies that:

- the sum of `total_rides` equals the number of cleaned rides
- the sum of `total_ride_minutes` matches cleaned `ride_length` within a strict
  floating-point tolerance of `1e-12` relative or `1e-6` minutes absolute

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

## Build the Tableau workbook

1. Connect to the activity CSV as a text file. Set `year_month` to text, `hour`
   and `day_of_week_number` to whole numbers, and `total_ride_minutes` to
   decimal. Put `hour` and the weekday fields in Dimensions.
2. Create `Ride Start Month` with
   `DATEPARSE("yyyy-MM-dd", [year_month] + "-01")`.
   Put the date at continuous month grain on Columns,
   `SUM([total_rides])` on Rows, and `member_casual` on Color.
   [Tableau date functions](https://help.tableau.com/current/pro/desktop/en-us/functions_functions_date.htm)
3. Build a weekday-by-hour heat map. Put discrete `hour` on Columns and
   `day_of_week` on Rows. Sort weekdays by ascending minimum
   `day_of_week_number`. Use square marks, color by `SUM([total_rides])`, and
   split the views by rider type or add a rider filter.
4. Create a rider-type bar chart for the weighted average duration using the
   calculated field above. Include `SUM([total_rides])` in the tooltip so readers
   can interpret averages for small groups.
5. Add a month-range filter and rider- and bike-type filters. Apply them to the
   sheets that share this data source. With filters cleared, check ride count
   and duration against the cleaned dataset. Under a filter, verify one cell
   against the corresponding rows in the activity CSV.

## Companion exports

| CSV | Grain and use |
| --- | --- |
| `member_type_summary.csv` | Rider type. Ride count, mean minutes, and median minutes. Duration statistics are rounded to two decimals at this grain. |
| `rides_by_day.csv` | Weekday and rider type. Ride count across the snapshot. |
| `rides_by_hour.csv` | Start hour and rider type. Ride count across the snapshot. |
| `rides_by_month.csv` | Calendar month name and rider type. Ride count across the snapshot. Use the activity export for chronological year-month analysis. |
| `bike_type_usage.csv` | Bike type and rider type. Ride count across the snapshot. |
| `top_start_stations_casual.csv`, `top_start_stations_member.csv` | One row per named station in the top ten for the indicated rider type. Counts exclude rides without a known start station. |
| `data/processed/cyclistic_cleaned.csv` | One eligible row per ride ID, with start/end timestamps, derived dimensions, optional station names, and duration in minutes. |

Each summary describes the same trips at a different grain. Load the activity
CSV as the workbook's fact table and use the companion tables for standalone
checks and station views.

## Refresh Workflow

Run the pipeline normally:

```powershell
python main.py
```

The pipeline refreshes `ride_activity_summary.csv` along with the existing cleaned
dataset, summary tables, and charts. Power BI or Tableau can then refresh from the
updated CSV without participating in data acquisition, cleaning, or validation.
