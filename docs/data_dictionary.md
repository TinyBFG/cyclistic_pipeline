# Cyclistic data dictionary and KPI definitions

## Source and cleaned ride fields

The processed CSV has one eligible row per `ride_id`. The cleaner retains the
first eligible record in source order across the complete published window.

| Field | Type and units | Origin, missing values and analytical role |
| --- | --- | --- |
| `ride_id` | Text | Source ID. Required. Preserve leading zeros. Counts trips after deduplication. |
| `rideable_type` | Text | Source bike label. Required. Preserve observed labels, including new ones. |
| `started_at`, `ended_at` | Local datetime | Source timestamps, parsed with whole or fractional seconds. Missing or invalid values exclude the ride. |
| `start_station_name`, `end_station_name` | Text | Optional source station names. May be absent. An unnamed start station is excluded from station rankings. |
| `member_casual` | Text | `member` or `casual` from the source. Other or missing values exclude the ride. |
| `ride_length` | Decimal minutes | Local end time minus local start time. Retain durations greater than zero and at most 1,440 minutes. |
| `year_month` | Text, YYYY-MM | Month from the start timestamp. Used for chronological reporting. |
| `month` | Text | Start month name. The companion month table aggregates matching names across years. |
| `day_of_week` | Text | Start weekday, Monday through Sunday. |
| `hour` | Whole number, 0–23 | Start hour. The BI export validates and stores it as an integer. |

Station IDs and source coordinates may appear in raw files. The production
reader projects the fields used by this analysis. Archive month and ride start
month can differ near month boundaries. Local wall-clock timestamps can limit
elapsed-duration accuracy around daylight-saving transitions.

## Analytical exports and measures

The activity export has one row per `year_month`, `day_of_week`, `hour`,
`member_casual` and `rideable_type`. Its ordinal `day_of_week_number` runs
from 1 for Monday to 7 for Sunday. The BI guide describes the grain and use
of each companion table. [BI export guide](bi_export_guide.md)

| KPI | Numerator and denominator | Grain and interpretation |
| --- | --- | --- |
| Rides | Sum of `total_rides`, with no denominator | Additive across disjoint activity groups. Counts eligible recorded trips for the selected filters. |
| Ride minutes | Sum of `total_ride_minutes`, with no denominator | Additive across disjoint activity groups. Measures total eligible duration in minutes. |
| Average ride minutes | Sum of `total_ride_minutes` divided by sum of `total_rides` | Recompute at the current filter grain. Return blank if there are zero eligible rides. Averaging group means can bias the result. |
| Median ride minutes | Middle value of sorted eligible ride durations, averaging the two central values for even counts | Calculated from ride-level durations by rider class in the companion summary. Group medians and activity totals cannot reconstruct combined medians. |
| Top station rides | Count of eligible trips starting at a named station, within one rider class | One row per selected station. A top-ten table is a ranked subset, so summing its rows understates total activity. |

Ride counts measure trips, and rider classes describe the category attached to
those trips. The data supports descriptive comparisons and lacks the rider
history and experimental evidence needed to estimate conversion effects.
