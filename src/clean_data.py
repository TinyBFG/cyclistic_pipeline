import pandas as pd

# Station fields are optional for time and rider-type analysis.
REQUIRED_NON_NULL_COLUMNS = [
    "ride_id",
    "rideable_type",
    "started_at",
    "ended_at",
    "member_casual",
]


def add_analysis_fields(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Add ride duration and time-based analysis fields."""
    trips = dataframe.copy()
    for column in ("started_at", "ended_at"):
        trips[column] = pd.to_datetime(trips[column], format="ISO8601", errors="coerce")
        if trips[column].dt.tz is not None:
            raise ValueError(f"{column} must contain local timestamps without UTC offsets.")

    trips["ride_length"] = (
        trips["ended_at"] - trips["started_at"]
    ).dt.total_seconds() / 60
    trips["day_of_week"] = trips["started_at"].dt.day_name()
    trips["year_month"] = trips["started_at"].dt.strftime("%Y-%m")
    trips["month"] = trips["started_at"].dt.month_name()
    trips["hour"] = trips["started_at"].dt.hour

    return trips


def remove_invalid_rides(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Remove rows that cannot support reliable analysis."""
    valid = dataframe["ride_length"].gt(0) & dataframe["ride_length"].le(24 * 60)
    valid &= dataframe["member_casual"].isin(["casual", "member"])
    for column in REQUIRED_NON_NULL_COLUMNS:
        valid &= dataframe[column].notna()
    return dataframe.loc[valid].drop_duplicates(subset=["ride_id"], ignore_index=True)


def clean_trip_data(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Clean raw Cyclistic/Divvy trip data and create analysis fields."""
    trips = add_analysis_fields(dataframe)
    trips = remove_invalid_rides(trips)

    selected_columns = [
        "ride_id",
        "rideable_type",
        "started_at",
        "ended_at",
        "start_station_name",
        "end_station_name",
        "member_casual",
        "ride_length",
        "day_of_week",
        "year_month",
        "month",
        "hour",
    ]
    available_columns = [
        column for column in selected_columns if column in trips.columns
    ]
    return trips.loc[:, available_columns]
