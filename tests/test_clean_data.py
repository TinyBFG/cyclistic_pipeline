import pandas as pd
from pandas.testing import assert_frame_equal

from src.clean_data import add_analysis_fields, clean_trip_data
from src.load_data import load_trip_files


def test_ride_length_calculation():
    data = pd.DataFrame(
        {
            "ride_id": ["ride_1"],
            "rideable_type": ["classic_bike"],
            "started_at": ["2023-01-01 10:00:00"],
            "ended_at": ["2023-01-01 10:30:00"],
            "member_casual": ["member"],
        }
    )

    result = add_analysis_fields(data)

    assert result.loc[0, "ride_length"] == 30


def test_day_of_week_creation():
    data = pd.DataFrame(
        {
            "ride_id": ["ride_1"],
            "rideable_type": ["classic_bike"],
            "started_at": ["2023-01-02 10:00:00"],
            "ended_at": ["2023-01-02 10:30:00"],
            "member_casual": ["member"],
        }
    )

    result = add_analysis_fields(data)

    assert result.loc[0, "day_of_week"] == "Monday"


def test_year_month_preserves_year_and_removes_invalid_timestamps():
    data = pd.DataFrame(
        {
            "ride_id": ["december", "january", "invalid"],
            "rideable_type": ["classic_bike"] * 3,
            "started_at": [
                "2025-12-31 23:30:00",
                "2026-01-01 00:30:00",
                "not-a-timestamp",
            ],
            "ended_at": [
                "2025-12-31 23:45:00",
                "2026-01-01 00:45:00",
                "2026-01-01 01:00:00",
            ],
            "member_casual": ["member"] * 3,
        }
    )

    result = clean_trip_data(data)

    assert result["year_month"].tolist() == ["2025-12", "2026-01"]
    assert result["month"].tolist() == ["December", "January"]


def test_invalid_rides_are_removed():
    data = pd.DataFrame(
        {
            "ride_id": ["valid", "negative", "zero"],
            "rideable_type": ["classic_bike", "classic_bike", "classic_bike"],
            "started_at": [
                "2023-01-01 10:00:00",
                "2023-01-01 11:00:00",
                "2023-01-01 12:00:00",
            ],
            "ended_at": [
                "2023-01-01 10:20:00",
                "2023-01-01 10:30:00",
                "2023-01-01 12:00:00",
            ],
            "start_station_name": ["A", "B", "C"],
            "end_station_name": ["D", "E", "F"],
            "member_casual": ["member", "casual", "member"],
        }
    )

    result = clean_trip_data(data)

    assert result["ride_id"].tolist() == ["valid"]


def test_missing_required_values_are_removed():
    data = pd.DataFrame(
        {
            "ride_id": ["valid", None],
            "rideable_type": ["classic_bike", "classic_bike"],
            "started_at": ["2023-01-01 10:00:00", "2023-01-01 10:00:00"],
            "ended_at": ["2023-01-01 10:20:00", "2023-01-01 10:20:00"],
            "start_station_name": ["A", "B"],
            "end_station_name": ["C", "D"],
            "member_casual": ["member", "casual"],
        }
    )

    result = clean_trip_data(data)

    assert len(result) == 1
    assert result.loc[0, "ride_id"] == "valid"


def test_first_valid_duplicate_is_retained_across_source_files(tmp_path):
    first_month = tmp_path / "202512-divvy-tripdata.csv"
    second_month = tmp_path / "202601-divvy-tripdata.csv"
    columns = ["ride_id", "rideable_type", "started_at", "ended_at", "member_casual"]
    pd.DataFrame(
        [
            ["recover", "classic_bike", "2025-12-31 10:00:00", "bad", "casual"],
            ["prefer", "classic_bike", "2025-12-31 10:00:00", "2025-12-31 11:00:00", "casual"],
        ],
        columns=columns,
    ).to_csv(first_month, index=False)
    pd.DataFrame(
        [
            ["prefer", "electric_bike", "2026-01-01 10:00:00", "2026-01-01 10:10:00", "member"],
            ["recover", "electric_bike", "2026-01-01 10:00:00", "2026-01-02 10:00:00", "member"],
            ["over", "electric_bike", "2026-01-01 10:00:00", "2026-01-02 10:00:01", "member"],
        ],
        columns=columns,
    ).assign(start_station_name=None).to_csv(second_month, index=False)
    raw = load_trip_files([first_month, second_month])
    original = raw.copy()

    cleaned = clean_trip_data(raw)

    assert_frame_equal(raw, original)
    assert cleaned["ride_id"].tolist() == ["prefer", "recover"]
    assert cleaned["year_month"].tolist() == ["2025-12", "2026-01"]
    assert cleaned["member_casual"].tolist() == ["casual", "member"]
    assert cleaned["ride_length"].tolist() == [60.0, 1440.0]
    assert cleaned["start_station_name"].isna().all()


def test_mixed_timestamp_precision_and_leading_zero_ids_are_preserved(tmp_path):
    raw_file = tmp_path / "202512-divvy-tripdata.csv"
    raw_file.write_text(
        "ride_id,rideable_type,started_at,ended_at,member_casual\n"
        "001,classic_bike,2025-12-01 10:00:00,2025-12-01 10:01:00,member\n"
        "1,electric_bike,2025-12-01 10:00:00.000,2025-12-01 10:01:00.500,casual\n"
        "2,electric_bike,2025-02-30 10:00:00,2025-12-01 10:01:00,casual\n"
    )

    cleaned = clean_trip_data(load_trip_files([raw_file]))

    assert cleaned["ride_id"].tolist() == ["001", "1"]
    assert cleaned["member_casual"].tolist() == ["member", "casual"]
    assert cleaned["ride_length"].tolist() == [1.0, 60.5 / 60]
