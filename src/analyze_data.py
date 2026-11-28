from math import isclose
from pathlib import Path

import pandas as pd

from src.utils import DAY_ORDER, MONTH_ORDER


def summarize_ride_activity(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate cleaned rides at the approved BI activity grain."""
    group_columns = [
        "year_month",
        "day_of_week",
        "hour",
        "member_casual",
        "rideable_type",
    ]
    summary = (
        dataframe.groupby(group_columns, dropna=False, sort=False)
        .agg(
            total_rides=("ride_id", "size"),
            total_ride_minutes=("ride_length", "sum"),
        )
        .reset_index()
    )
    day_numbers = {day: number for number, day in enumerate(DAY_ORDER, start=1)}
    summary["day_of_week_number"] = summary["day_of_week"].map(day_numbers)
    valid_hours = summary["hour"].between(0, 23) & summary["hour"].mod(1).eq(0)
    if (
        summary[group_columns].isna().any().any()
        or summary["day_of_week_number"].isna().any()
        or not valid_hours.all()
        or not summary["year_month"].str.fullmatch(r"\d{4}-(0[1-9]|1[0-2])").all()
        or not summary["member_casual"].isin(["member", "casual"]).all()
    ):
        raise ValueError("Ride activity summary contains an invalid grouping key.")
    summary["hour"] = summary["hour"].astype("int64")

    output_columns = [
        "year_month",
        "day_of_week",
        "day_of_week_number",
        "hour",
        "member_casual",
        "rideable_type",
        "total_rides",
        "total_ride_minutes",
    ]
    sort_columns = [
        "year_month",
        "day_of_week_number",
        "hour",
        "member_casual",
        "rideable_type",
    ]
    return (
        summary.loc[:, output_columns]
        .sort_values(sort_columns)
        .reset_index(drop=True)
    )


def validate_ride_activity_summary(
    dataframe: pd.DataFrame,
    summary: pd.DataFrame,
) -> None:
    """Verify that BI activity metrics reconcile to the cleaned ride data."""
    expected_rides = len(dataframe)
    actual_rides = int(summary["total_rides"].sum())
    if actual_rides != expected_rides:
        raise ValueError(
            "Ride activity summary count does not reconcile: "
            f"expected {expected_rides}, got {actual_rides}."
        )

    expected_minutes = float(dataframe["ride_length"].sum())
    actual_minutes = float(summary["total_ride_minutes"].sum())
    if not isclose(
        actual_minutes,
        expected_minutes,
        rel_tol=1e-12,
        abs_tol=1e-6,
    ):
        raise ValueError(
            "Ride activity summary duration does not reconcile: "
            f"expected {expected_minutes}, got {actual_minutes}."
        )


def summarize_by_member_type(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Calculate ride totals and ride length statistics by rider type."""
    summary = (
        dataframe.groupby("member_casual")
        .agg(
            total_rides=("ride_id", "count"),
            average_ride_length=("ride_length", "mean"),
            median_ride_length=("ride_length", "median"),
        )
        .reset_index()
    )
    summary["average_ride_length"] = summary["average_ride_length"].round(2)
    summary["median_ride_length"] = summary["median_ride_length"].round(2)
    return summary


def rides_by_day(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Count rides by day of week and rider type."""
    summary = (
        dataframe.groupby(["day_of_week", "member_casual"])
        .size()
        .reset_index(name="total_rides")
    )
    summary["day_of_week"] = pd.Categorical(
        summary["day_of_week"], categories=DAY_ORDER, ordered=True
    )
    return summary.sort_values(["day_of_week", "member_casual"]).reset_index(drop=True)


def rides_by_month(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Count rides by month and rider type."""
    summary = (
        dataframe.groupby(["month", "member_casual"])
        .size()
        .reset_index(name="total_rides")
    )
    summary["month"] = pd.Categorical(
        summary["month"], categories=MONTH_ORDER, ordered=True
    )
    return summary.sort_values(["month", "member_casual"]).reset_index(drop=True)


def rides_by_hour(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Count rides by hour of day and rider type."""
    return (
        dataframe.groupby(["hour", "member_casual"])
        .size()
        .reset_index(name="total_rides")
        .sort_values(["hour", "member_casual"])
        .reset_index(drop=True)
    )


def bike_type_usage(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Count bike type usage by rider type."""
    return (
        dataframe.groupby(["rideable_type", "member_casual"])
        .size()
        .reset_index(name="total_rides")
        .sort_values(["rideable_type", "member_casual"])
        .reset_index(drop=True)
    )


def top_start_stations(
    dataframe: pd.DataFrame, rider_type: str, limit: int = 10
) -> pd.DataFrame:
    """Return the most common start stations for one rider type."""
    if "start_station_name" not in dataframe.columns:
        return pd.DataFrame(columns=["start_station_name", "total_rides"])

    station_data = dataframe[
        (dataframe["member_casual"] == rider_type)
        & dataframe["start_station_name"].notna()
    ]
    return (
        station_data.groupby("start_station_name")
        .size()
        .reset_index(name="total_rides")
        .sort_values("total_rides", ascending=False)
        .head(limit)
        .reset_index(drop=True)
    )


def create_all_summary_tables(dataframe: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Create all summary tables required for the case study."""
    ride_activity_summary = summarize_ride_activity(dataframe)
    validate_ride_activity_summary(dataframe, ride_activity_summary)

    return {
        "ride_activity_summary": ride_activity_summary,
        "member_type_summary": summarize_by_member_type(dataframe),
        "rides_by_day": rides_by_day(dataframe),
        "rides_by_month": rides_by_month(dataframe),
        "rides_by_hour": rides_by_hour(dataframe),
        "bike_type_usage": bike_type_usage(dataframe),
        "top_start_stations_casual": top_start_stations(dataframe, "casual"),
        "top_start_stations_member": top_start_stations(dataframe, "member"),
    }


def save_summary_tables(
    summary_tables: dict[str, pd.DataFrame], output_folder: Path
) -> None:
    """Export summary tables as CSV files."""
    output_folder.mkdir(parents=True, exist_ok=True)
    for table_name, table in summary_tables.items():
        destination = output_folder / f"{table_name}.csv"
        partial = destination.with_suffix(".csv.part")
        try:
            table.to_csv(partial, index=False)
            partial.replace(destination)
        finally:
            partial.unlink(missing_ok=True)
