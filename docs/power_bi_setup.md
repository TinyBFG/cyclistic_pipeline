# Local Power BI report

The local Power BI project was created in Desktop 2.159.1231.0, reopened,
refreshed, and checked against the pipeline's fixed verification export.
The project files and imported cache stay local because the project records
a machine-specific source path.

## Source and semantic model

Use the generated `outputs/tables/ride_activity_summary.csv` beneath the
pipeline or refresh workspace. In Desktop, use **Get data → Text/CSV**.
Select UTF-8, comma delimiter, and the options below. To repoint an existing
project, use **Transform data → Data source settings → Change Source**, or
edit the Source step and select **Close & Apply**.

| Columns | Power BI type |
| --- | --- |
| `year_month` | First-of-month date, displayed as `yyyy-MM` |
| `day_of_week`, `member_casual`, `rideable_type` | Text |
| `day_of_week_number`, `hour`, `total_rides` | Whole number |
| `total_ride_minutes` | Decimal number |

Sort `day_of_week` by `day_of_week_number`. Use `hour` as a categorical
axis in chronological order. Use `year_month` directly for month views and
sort it chronologically. The single activity table already contains every
dimension required for these views. It has one row per dimensions
combination documented in the [data dictionary](data_dictionary.md).

```dax
Rides = SUM(ride_activity_summary[total_rides])

Ride Minutes = SUM(ride_activity_summary[total_ride_minutes])

Average Ride Minutes = DIVIDE([Ride Minutes], [Rides])
```

## Report views and interactions

The verification page shows six bar charts, with one measure on the X axis
and one dimension on the Y axis.

| View | Measure | Dimension |
| --- | --- | --- |
| Rider volume | Rides | `member_casual` |
| Weighted duration by rider | Average Ride Minutes | `member_casual` |
| Monthly activity | Rides | `year_month` |
| Hourly activity | Rides | `hour` |
| Weekday activity | Rides | `day_of_week` |
| Bike mix | Rides | `rideable_type` |

Select a rider bar to highlight corresponding values in other views.
Select it again to restore the full context. The Desktop verification
confirmed this interaction. Leave count axes starting at zero. Use the
Filters pane for ad hoc page-level month, bike, and rider filters as needed.
Keep station rankings in a separate view or report because the activity CSV
has no station keys.

## Reconcile after refresh

Select **Refresh** and review its outcome. Run this unfiltered model query in
DAX Query View. Check report selections separately against the same CSV groups.

```dax
EVALUATE
ROW(
    "Export groups", COUNTROWS(ride_activity_summary),
    "Rides", [Rides],
    "Ride Minutes", [Ride Minutes],
    "Average Ride Minutes", [Average Ride Minutes]
)
```

For the sprint verification export, Desktop returned 7,234 groups,
479,809 rides, 6,119,626.52 minutes and 12.75 minutes per ride at the
displayed precision. These matched the pipeline's independently reconciled
export. The verification data takes a fixed number of source records from 12
archives, October 2025 through September 2026. Observed start months span
September 2025 through September 2026 because some rides fall outside their
archive month. Use a complete refreshed export to study monthly seasonality.

Save as a Power BI project for local editing. Keep local caches, settings
and absolute data-source paths outside version control.
