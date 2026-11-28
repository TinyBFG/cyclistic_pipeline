# Cleaning Methodology

This document explains how the project cleans and prepares Cyclistic/Divvy trip data for analysis.

## 1. Combine Monthly Files

All CSV files in `data/raw/` are loaded and combined into one dataset. The files are sorted by name before loading so the process is predictable.

## 2. Validate Required Columns

Each file must include the columns needed for the case study:

- `ride_id`
- `rideable_type`
- `started_at`
- `ended_at`
- `member_casual`

If a file is missing one of these columns, the project stops and reports the missing column.
Station names are optional.
Ride IDs are read as text, which preserves leading zeroes.

## 3. Convert Date and Time Fields

The `started_at` and `ended_at` columns are parsed as ISO 8601, including
mixed whole-second and fractional-second values. Rows with unparseable date or
time values are removed because duration and time-based analysis depend on them.

Divvy timestamps are treated as local wall-clock times. Elapsed minutes use
timestamp subtraction as supplied, so trips crossing a daylight-saving
transition can have inaccurate elapsed durations.

## 4. Create Analysis Fields

The project derives:

- `ride_length`: ride duration in minutes
- `day_of_week`: weekday name from the start time
- `year_month`: ride-start month in `YYYY-MM` format
- `month`: month name from the start time
- `hour`: hour of day from the start time

## 5. Remove Invalid Rides

The project removes rows when:

- required fields are missing
- `member_casual` is not `casual` or `member`
- `ride_length` is zero or negative
- `ride_length` is longer than 24 hours

The cutoff includes rides lasting exactly 24 hours. A nonmissing bike type is
required. Its source label is preserved, including new bike-type values.

## 6. Deduplicate Eligible Rides

After filtering, retain the first eligible row for each `ride_id` across the
combined files. The production loader orders files by filename and preserves
row order within each file. An ineligible copy cannot displace a valid copy.

## 7. Preserve Station Fields for Station Analysis

Missing station names are not used in top station tables. This keeps the station rankings focused on known station names while still allowing valid ride records to remain available for other analyses.

## 8. Export Cleaned Data

The cleaned dataset is exported to:

`data/processed/cyclistic_cleaned.csv`
