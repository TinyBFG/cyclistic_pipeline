from pathlib import Path

import pandas as pd
import pytest

import main
from src.download_data import DivvyDataset
from src.load_data import load_trip_data


def write_trip_csv(path, rows):
    pd.DataFrame(rows).to_csv(path, index=False)


def valid_trip_rows():
    return [
        {
            "ride_id": "ride_1",
            "rideable_type": "classic_bike",
            "started_at": "2023-01-01 10:00:00",
            "ended_at": "2023-01-01 10:30:00",
            "start_station_name": "Station A",
            "end_station_name": "Station B",
            "member_casual": "member",
        },
        {
            "ride_id": "ride_2",
            "rideable_type": "electric_bike",
            "started_at": "2023-01-02 11:00:00",
            "ended_at": "2023-01-02 11:45:00",
            "start_station_name": "Station C",
            "end_station_name": "Station D",
            "member_casual": "casual",
        },
    ]


def read_analytical_outputs(project_root: Path) -> dict[str, bytes]:
    """Read processed and summary CSV outputs for exact comparison."""
    output_files = [
        project_root / "data" / "processed" / "cyclistic_cleaned.csv",
        *sorted((project_root / "outputs" / "tables").glob("*.csv")),
    ]
    return {
        str(output_file.relative_to(project_root)): output_file.read_bytes()
        for output_file in output_files
    }


def make_dataset(month: str) -> DivvyDataset:
    key_month = month.replace("-", "")
    key = f"{key_month}-divvy-tripdata.zip"
    return DivvyDataset(
        month=month,
        key=key,
        url=f"https://divvy-tripdata.s3.amazonaws.com/{key}",
        size=12345,
        last_modified="2026-01-01T00:00:00.000Z",
    )


def test_parse_arguments_controls_performance_measurement():
    default_arguments = main.parse_arguments([])
    measured_arguments = main.parse_arguments(["--measure-performance"])

    assert default_arguments.measure_performance is False
    assert measured_arguments.measure_performance is True


def test_cached_snapshot_runs_offline_in_separate_output_root(tmp_path, monkeypatch):
    snapshot = tmp_path / "inputs"
    snapshot.mkdir()
    raw_file = snapshot / "202301-divvy-tripdata.csv"
    write_trip_csv(raw_file, valid_trip_rows())
    raw_contents = raw_file.read_bytes()
    output_root = tmp_path / "artifacts"
    monkeypatch.setattr(main, "RAW_DATASET_COUNT", 1)

    def unexpected_acquisition():
        pytest.fail("Cached snapshot runs must not contact the source.")

    monkeypatch.setattr(main, "fetch_available_datasets", unexpected_acquisition)
    main.main(cached_snapshot=snapshot, output_root=output_root)

    assert raw_file.read_bytes() == raw_contents
    assert (output_root / "outputs" / "tables" / "ride_activity_summary.csv").is_file()


def test_failed_bi_validation_preserves_previous_cleaned_export(tmp_path, monkeypatch, caplog):
    snapshot = tmp_path / "inputs"
    snapshot.mkdir()
    write_trip_csv(snapshot / "202301-divvy-tripdata.csv", valid_trip_rows())
    processed = tmp_path / "data" / "processed"
    processed.mkdir(parents=True)
    previous = processed / "cyclistic_cleaned.csv"
    previous.write_bytes(b"previous export\n")
    monkeypatch.setattr(main, "RAW_DATASET_COUNT", 1)

    def fail_validation(cleaned):
        raise ValueError("BI totals disagree")

    monkeypatch.setattr(main, "create_all_summary_tables", fail_validation)
    with pytest.raises(ValueError, match="BI totals disagree"):
        main.main(cached_snapshot=snapshot, output_root=tmp_path)

    assert previous.read_bytes() == b"previous export\n"
    assert "Pipeline failed while creating summary tables: BI totals disagree" in caplog.text


def mock_current_raw_snapshot(monkeypatch, months: list[str]) -> list[DivvyDataset]:
    datasets = [make_dataset(month) for month in months]

    monkeypatch.setattr(main, "RAW_DATASET_COUNT", len(datasets))
    monkeypatch.setattr(main, "fetch_available_datasets", lambda: datasets)
    return datasets


def test_locked_workspace_rejects_second_run_and_releases_lock(tmp_path):
    with main.lock_pipeline_run(tmp_path):
        with pytest.raises(RuntimeError, match="Could not lock pipeline workspace"):
            main.main(output_root=tmp_path)
    with main.lock_pipeline_run(tmp_path):
        pass


def test_refresh_check_and_repeat_skip_acquisition_and_rebuild(tmp_path, monkeypatch, caplog):
    datasets = mock_current_raw_snapshot(monkeypatch, ["2023-01"])
    publish_fixture_snapshot(tmp_path, datasets, valid_trip_rows())
    caplog.set_level("INFO", logger="cyclistic.pipeline")

    def unexpected_acquisition(*args):
        pytest.fail("A verified snapshot must be reused.")

    monkeypatch.setattr(main, "acquire_missing_datasets", unexpected_acquisition)
    output = tmp_path / "outputs" / "tables" / "ride_activity_summary.csv"
    main.main(output_root=tmp_path, refresh_mode="check")
    assert not output.exists()
    assert "Refresh required" in caplog.messages

    main.main(output_root=tmp_path, refresh_mode="run")
    expected_output = output.read_bytes()

    def unexpected_load(*args, **kwargs):
        pytest.fail("A verified refresh must skip trip loading.")

    with monkeypatch.context() as check:
        check.setattr(main, "load_trip_files", unexpected_load)
        main.main(output_root=tmp_path, refresh_mode="run")
    assert output.read_bytes() == expected_output
    assert "Refresh is current" in caplog.messages

    output.write_bytes(b"damaged\n")
    main.main(output_root=tmp_path, refresh_mode="run")
    assert output.read_bytes() == expected_output

    receipt = tmp_path / "data" / "staging" / "refresh_receipt.sha256"
    monkeypatch.setattr(main, "REFRESH_EXPORT_VERSION", "changed-export-contract")
    assert not main.refresh_is_published(main.ensure_project_folders(tmp_path), receipt)

    raw_data = tmp_path / "data" / "raw"
    main.main(cached_snapshot=raw_data, output_root=tmp_path)
    assert not receipt.exists()


def test_failed_refresh_without_receipt_is_retried(tmp_path, monkeypatch):
    datasets = mock_current_raw_snapshot(monkeypatch, ["2023-01"])
    publish_fixture_snapshot(tmp_path, datasets, valid_trip_rows())
    receipt = tmp_path / "data" / "staging" / "refresh_receipt.sha256"

    def fail_validation(cleaned):
        raise ValueError("deliberate validation failure")

    with monkeypatch.context() as failure:
        failure.setattr(main, "create_all_summary_tables", fail_validation)
        with pytest.raises(ValueError, match="deliberate validation failure"):
            main.main(output_root=tmp_path, refresh_mode="run")
    assert not receipt.exists()

    main.main(output_root=tmp_path, refresh_mode="run")
    assert receipt.is_file()


def publish_fixture_snapshot(tmp_path, datasets, rows):
    staging_folder = tmp_path / "data" / "staging"
    raw_folder = tmp_path / "data" / "raw"
    staging_folder.mkdir(parents=True)
    csv_paths = [staging_folder / dataset.key.replace(".zip", ".csv") for dataset in datasets]
    for csv_path in csv_paths:
        write_trip_csv(csv_path, rows)
    main.refresh_raw_data_snapshot(
        datasets,
        main.compare_local_snapshot(datasets, raw_folder),
        csv_paths,
        raw_folder,
        staging_folder,
    )


def test_main_fails_clearly_when_no_official_datasets_exist(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(main, "fetch_available_datasets", lambda: [])

    with pytest.raises(ValueError, match="No monthly Divvy datasets"):
        main.main()


def test_incomplete_source_listing_leaves_active_snapshot_intact(tmp_path, monkeypatch):
    dataset = make_dataset("2023-01")
    publish_fixture_snapshot(tmp_path, [dataset], valid_trip_rows())
    paths = main.ensure_project_folders(tmp_path)
    raw_before = {path.name: path.read_bytes() for path in paths["raw_data"].iterdir()}
    monkeypatch.setattr(main, "RAW_DATASET_COUNT", 2)
    monkeypatch.setattr(main, "fetch_available_datasets", lambda: [dataset, dataset])

    with pytest.raises(ValueError, match="1 distinct monthly datasets"):
        main.ensure_latest_raw_snapshot(paths)

    assert {path.name: path.read_bytes() for path in paths["raw_data"].iterdir()} == raw_before


def test_missing_required_input_columns_identifies_file_and_columns(tmp_path):
    raw_folder = tmp_path / "data" / "raw"
    raw_folder.mkdir(parents=True)
    bad_file = raw_folder / "bad_month.csv"
    write_trip_csv(
        bad_file,
        [
            {
                "ride_id": "ride_1",
                "rideable_type": "classic_bike",
                "started_at": "2023-01-01 10:00:00",
                "member_casual": "member",
            }
        ],
    )

    with pytest.raises(ValueError, match="bad_month.csv.*ended_at"):
        load_trip_data(raw_folder)


def test_main_processes_valid_raw_data_and_creates_outputs(
    tmp_path,
    monkeypatch,
    capsys,
    caplog,
):
    caplog.set_level("INFO", logger="cyclistic.pipeline")
    monkeypatch.setattr(main, "PROJECT_ROOT", tmp_path)
    datasets = mock_current_raw_snapshot(monkeypatch, ["2023-01"])
    publish_fixture_snapshot(tmp_path, datasets, valid_trip_rows())

    metrics = main.main(measure_performance=True)

    activity_summary_path = (
        tmp_path / "outputs" / "tables" / "ride_activity_summary.csv"
    )
    assert (tmp_path / "data" / "processed" / "cyclistic_cleaned.csv").exists()
    assert (tmp_path / "outputs" / "tables" / "member_type_summary.csv").exists()
    assert activity_summary_path.exists()
    assert (tmp_path / "outputs" / "charts" / "total_rides_by_rider_type.png").exists()
    activity_summary = pd.read_csv(activity_summary_path)
    assert activity_summary.columns.tolist() == [
        "year_month",
        "day_of_week",
        "day_of_week_number",
        "hour",
        "member_casual",
        "rideable_type",
        "total_rides",
        "total_ride_minutes",
    ]
    assert set(metrics.stage_timings) == {
        "preparing project folders",
        "refreshing raw data snapshot",
        "loading raw trip data",
        "cleaning and preparing trip data",
        "validating cleaned data",
        "exporting cleaned data",
        "creating summary tables",
        "saving summary tables",
        "creating charts",
    }
    assert all(duration >= 0 for duration in metrics.stage_timings.values())
    assert metrics.total_runtime_seconds is not None
    assert metrics.total_runtime_seconds >= sum(metrics.stage_timings.values())
    assert metrics.sampled_peak_rss_bytes is not None
    assert metrics.sampled_peak_rss_bytes > 0
    assert "Performance report" in capsys.readouterr().out
    assert "source_files=1 raw_rows=2 cleaned_rows=2 excluded_rows=0" in caplog.text


def test_main_downloads_missing_data_before_loading(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(main, "PROJECT_ROOT", tmp_path)
    mock_current_raw_snapshot(monkeypatch, ["2023-01"])
    csv_header = (
        "ride_id,rideable_type,started_at,ended_at,"
        "start_station_name,end_station_name,member_casual\n"
    )
    csv_row = (
        "ride_1,classic_bike,2023-01-01 10:00:00,2023-01-01 10:30:00,"
        "Station A,Station B,member\n"
    )

    def fake_acquire_missing_datasets(missing_datasets, staging_folder):
        staging_folder.mkdir(parents=True, exist_ok=True)
        acquired_files = []
        for dataset in missing_datasets:
            csv_path = staging_folder / dataset.key.replace(".zip", ".csv")
            csv_path.write_text(csv_header + csv_row)
            acquired_files.append(csv_path)
        return acquired_files

    monkeypatch.setattr(
        main,
        "acquire_missing_datasets",
        fake_acquire_missing_datasets,
    )

    metrics = main.main()

    assert (tmp_path / "data" / "raw" / "202301-divvy-tripdata.csv").exists()
    assert (tmp_path / "data" / "processed" / "cyclistic_cleaned.csv").exists()
    assert metrics.stage_timings == {}
    assert metrics.total_runtime_seconds is None
    assert metrics.sampled_peak_rss_bytes is None
    assert "Performance report" not in capsys.readouterr().out


def test_performance_measurement_does_not_change_analytical_outputs(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(main, "PROJECT_ROOT", tmp_path)
    datasets = mock_current_raw_snapshot(monkeypatch, ["2023-01"])
    publish_fixture_snapshot(tmp_path, datasets, valid_trip_rows())

    main.main(measure_performance=False)
    outputs_without_measurement = read_analytical_outputs(tmp_path)

    main.main(measure_performance=True)
    outputs_with_measurement = read_analytical_outputs(tmp_path)

    assert outputs_with_measurement == outputs_without_measurement


def test_processed_data_validation_rejects_invalid_ride_lengths():
    data = pd.DataFrame(
        {
            "ride_id": ["ride_1"],
            "rideable_type": ["classic_bike"],
            "started_at": pd.to_datetime(["2023-01-01 10:00:00"]),
            "ended_at": pd.to_datetime(["2023-01-01 09:00:00"]),
            "member_casual": ["member"],
            "ride_length": [-60],
            "day_of_week": ["Sunday"],
            "year_month": ["2023-01"],
            "month": ["January"],
            "hour": [10],
        }
    )

    with pytest.raises(ValueError, match="invalid ride durations"):
        main.validate_processed_data(data)
