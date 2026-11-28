from dataclasses import replace
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

import src.download_data as download_data
from src.download_data import (
    DivvyDataset,
    acquire_dataset,
    acquire_missing_datasets,
    compare_local_snapshot,
    extract_dataset_csv,
    get_month_from_raw_csv,
    parse_dataset_listing,
    refresh_raw_data_snapshot,
    select_latest_datasets,
    validate_downloaded_csv,
)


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


def make_zip_file(zip_path: Path, member_name: str, contents: str) -> None:
    with ZipFile(zip_path, "w") as archive:
        archive.writestr(member_name, contents)


def required_header() -> str:
    return "ride_id,rideable_type,started_at,ended_at,member_casual\n"


def make_s3_listing(keys: list[str], continuation_token: str | None = None) -> str:
    contents = "\n".join(
        f"""
        <Contents>
            <Key>{key}</Key>
            <LastModified>2026-01-01T00:00:00.000Z</LastModified>
            <Size>12345</Size>
        </Contents>
        """
        for key in keys
    )
    next_token = ""
    if continuation_token:
        next_token = f"<NextContinuationToken>{continuation_token}</NextContinuationToken>"

    return f"""
    <ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
        {contents}
        {next_token}
    </ListBucketResult>
    """


def test_parse_dataset_listing_keeps_only_monthly_divvy_zip_files():
    xml_text = make_s3_listing(
        [
            "202512-divvy-tripdata.zip",
            "202601-divvy-tripdata.zip",
            "readme.txt",
            "Divvy_Trips_2019_Q1.zip",
        ]
    )

    datasets, next_token = parse_dataset_listing(xml_text)

    assert next_token is None
    assert [dataset.month for dataset in datasets] == ["2025-12", "2026-01"]
    assert datasets[0].key == "202512-divvy-tripdata.zip"
    assert datasets[0].url == "https://divvy-tripdata.s3.amazonaws.com/202512-divvy-tripdata.zip"


def test_parse_dataset_listing_returns_continuation_token_when_present():
    xml_text = make_s3_listing(["202601-divvy-tripdata.zip"], continuation_token="next-page")

    datasets, next_token = parse_dataset_listing(xml_text)

    assert len(datasets) == 1
    assert next_token == "next-page"


def test_fetch_available_datasets_rejects_repeated_page_token(monkeypatch):
    truncated = make_s3_listing(["202601-divvy-tripdata.zip"], "repeat")
    requested = []

    def fetch_page(token):
        requested.append(token)
        return truncated

    monkeypatch.setattr(download_data, "fetch_bucket_listing_xml", fetch_page)
    with pytest.raises(ValueError, match="repeated a listing continuation token"):
        download_data.fetch_available_datasets()
    assert requested == [None, "repeat"]


def test_select_latest_datasets_returns_newest_months_in_order():
    xml_text = make_s3_listing(
        [
            "202501-divvy-tripdata.zip",
            "202502-divvy-tripdata.zip",
            "202503-divvy-tripdata.zip",
            "202504-divvy-tripdata.zip",
        ]
    )
    datasets, _ = parse_dataset_listing(xml_text)

    latest_datasets = select_latest_datasets(datasets, dataset_count=3)

    assert [dataset.month for dataset in latest_datasets] == [
        "2025-02",
        "2025-03",
        "2025-04",
    ]


def test_select_latest_datasets_rejects_invalid_count():
    with pytest.raises(ValueError, match="dataset_count"):
        select_latest_datasets([], dataset_count=0)


def test_select_latest_datasets_uses_distinct_published_months_across_year_boundary():
    december = make_dataset("2025-12")
    february = make_dataset("2026-02")
    revised_february = replace(february, last_modified="2026-03-05T00:00:00.000Z")
    assert select_latest_datasets([revised_february, december, february], 2) == [
        december,
        revised_february,
    ]


def test_get_month_from_raw_csv_reads_official_monthly_filename(tmp_path):
    file_path = tmp_path / "202601-divvy-tripdata.csv"

    month = get_month_from_raw_csv(file_path)

    assert month == "2026-01"


def test_get_month_from_raw_csv_ignores_unrecognized_filename(tmp_path):
    file_path = tmp_path / "sample_trips.csv"

    month = get_month_from_raw_csv(file_path)

    assert month is None


def test_compare_local_snapshot_when_current(tmp_path):
    required_datasets = [
        make_dataset("2026-01"),
        make_dataset("2026-02"),
        make_dataset("2026-03"),
    ]
    for dataset in required_datasets:
        (tmp_path / dataset.key.replace(".zip", ".csv")).write_text("ride_id\n")

    comparison = compare_local_snapshot(required_datasets, tmp_path)

    assert sorted(comparison.reusable_files) == ["2026-01", "2026-02", "2026-03"]
    assert comparison.missing_datasets == []
    assert comparison.obsolete_files == []
    assert comparison.unrecognized_files == []


def test_compare_local_snapshot_identifies_missing_months(tmp_path):
    required_datasets = [
        make_dataset("2026-01"),
        make_dataset("2026-02"),
        make_dataset("2026-03"),
    ]
    (tmp_path / "202601-divvy-tripdata.csv").write_text("ride_id\n")
    (tmp_path / "202603-divvy-tripdata.csv").write_text("ride_id\n")

    comparison = compare_local_snapshot(required_datasets, tmp_path)

    assert sorted(comparison.reusable_files) == ["2026-01", "2026-03"]
    assert [dataset.month for dataset in comparison.missing_datasets] == ["2026-02"]


def test_compare_local_snapshot_identifies_obsolete_months(tmp_path):
    required_datasets = [
        make_dataset("2026-02"),
        make_dataset("2026-03"),
    ]
    obsolete_file = tmp_path / "202601-divvy-tripdata.csv"
    obsolete_file.write_text("ride_id\n")
    (tmp_path / "202602-divvy-tripdata.csv").write_text("ride_id\n")

    comparison = compare_local_snapshot(required_datasets, tmp_path)

    assert sorted(comparison.reusable_files) == ["2026-02"]
    assert comparison.obsolete_files == [obsolete_file]


def test_compare_local_snapshot_keeps_unrecognized_files_separate(tmp_path):
    required_datasets = [make_dataset("2026-01")]
    unrecognized_file = tmp_path / "notes.csv"
    unrecognized_file.write_text("not,a,monthly,file\n")

    comparison = compare_local_snapshot(required_datasets, tmp_path)

    assert comparison.reusable_files == {}
    assert [dataset.month for dataset in comparison.missing_datasets] == ["2026-01"]
    assert comparison.obsolete_files == []
    assert comparison.unrecognized_files == [unrecognized_file]


def test_extract_dataset_csv_extracts_and_renames_monthly_csv(tmp_path):
    dataset = make_dataset("2026-01")
    zip_path = tmp_path / dataset.key
    make_zip_file(
        zip_path,
        "original-name.csv",
        "ride_id,rideable_type,started_at,ended_at,member_casual\n",
    )
    staging_folder = tmp_path / "staging"

    csv_path = extract_dataset_csv(dataset, zip_path, staging_folder)

    assert csv_path.name == "202601-divvy-tripdata.csv"
    assert (
        csv_path.read_text()
        == "ride_id,rideable_type,started_at,ended_at,member_casual\n"
    )


def test_extract_dataset_csv_rejects_zip_without_csv(tmp_path):
    dataset = make_dataset("2026-01")
    zip_path = tmp_path / dataset.key
    make_zip_file(zip_path, "readme.txt", "not csv")

    with pytest.raises(ValueError, match="No CSV file"):
        extract_dataset_csv(dataset, zip_path, tmp_path)


def test_extract_dataset_csv_rejects_ambiguous_members(tmp_path):
    dataset = make_dataset("2026-01")
    zip_path = tmp_path / dataset.key
    with ZipFile(zip_path, "w") as archive:
        archive.writestr("first.csv", required_header())
        archive.writestr("second.csv", required_header())

    with pytest.raises(ValueError, match="Multiple CSV files"):
        extract_dataset_csv(dataset, zip_path, tmp_path)
    assert not (tmp_path / "202601-divvy-tripdata.csv").exists()


def test_download_dataset_zip_discards_short_attempts(tmp_path, monkeypatch):
    dataset = make_dataset("2026-01")
    payloads = iter([b"truncated", b"x" * dataset.size])
    monkeypatch.setattr(
        download_data, "urlopen", lambda *args, **kwargs: BytesIO(next(payloads))
    )
    monkeypatch.setattr(download_data, "sleep", lambda seconds: None)

    zip_path = download_data.download_dataset_zip(dataset, tmp_path)

    assert zip_path.stat().st_size == dataset.size
    assert list(tmp_path.iterdir()) == [zip_path]


def test_validate_downloaded_csv_accepts_required_columns(tmp_path):
    csv_path = tmp_path / "202601-divvy-tripdata.csv"
    csv_path.write_text("ride_id,rideable_type,started_at,ended_at,member_casual\n")

    validate_downloaded_csv(csv_path)


def test_validate_downloaded_csv_rejects_missing_required_columns(tmp_path):
    csv_path = tmp_path / "202601-divvy-tripdata.csv"
    csv_path.write_text("ride_id,rideable_type,started_at,member_casual\n")

    with pytest.raises(ValueError, match="ended_at"):
        validate_downloaded_csv(csv_path)


def test_acquire_dataset_downloads_extracts_validates_and_removes_zip(tmp_path):
    source_zip = tmp_path / "source.zip"
    make_zip_file(
        source_zip,
        "inside.csv",
        required_header() + "ride,classic_bike,2026-01-01,2026-01-02,member\n",
    )
    dataset = make_dataset("2026-01")
    dataset = DivvyDataset(
        month=dataset.month,
        key=dataset.key,
        url=source_zip.as_uri(),
        size=source_zip.stat().st_size,
        last_modified=dataset.last_modified,
    )
    staging_folder = tmp_path / "staging"

    csv_path = acquire_dataset(dataset, staging_folder)

    assert csv_path.name == "202601-divvy-tripdata.csv"
    assert csv_path.exists()
    assert not (staging_folder / dataset.key).exists()


def test_acquire_missing_datasets_returns_all_staged_csv_files(tmp_path):
    first_zip = tmp_path / "first.zip"
    second_zip = tmp_path / "second.zip"
    csv_contents = required_header() + "ride,classic_bike,2026-01-01,2026-01-02,member\n"
    make_zip_file(first_zip, "first.csv", csv_contents)
    make_zip_file(second_zip, "second.csv", csv_contents)
    first_dataset = make_dataset("2026-01")
    second_dataset = make_dataset("2026-02")
    datasets = [
        DivvyDataset(
            month=first_dataset.month,
            key=first_dataset.key,
            url=first_zip.as_uri(),
            size=first_zip.stat().st_size,
            last_modified=first_dataset.last_modified,
        ),
        DivvyDataset(
            month=second_dataset.month,
            key=second_dataset.key,
            url=second_zip.as_uri(),
            size=second_zip.stat().st_size,
            last_modified=second_dataset.last_modified,
        ),
    ]

    acquired_files = acquire_missing_datasets(datasets, tmp_path / "staging")

    assert [file.name for file in acquired_files] == [
        "202601-divvy-tripdata.csv",
        "202602-divvy-tripdata.csv",
    ]


@pytest.mark.parametrize(
    ("body", "message"), [("", "no data records"), ("ride,classic_bike\n", "malformed record")]
)
def test_acquire_dataset_rejects_incomplete_csv(tmp_path, body, message):
    source_zip = tmp_path / "source.zip"
    make_zip_file(source_zip, "inside.csv", required_header() + body)
    dataset = replace(
        make_dataset("2026-01"), url=source_zip.as_uri(), size=source_zip.stat().st_size
    )
    with pytest.raises(ValueError, match=message):
        acquire_dataset(dataset, tmp_path / "staging")


def test_refresh_raw_data_snapshot_replaces_raw_folder_with_desired_months(tmp_path):
    raw_folder = tmp_path / "raw"
    staging_folder = tmp_path / "staging"
    raw_folder.mkdir()
    staging_folder.mkdir()
    required_datasets = [make_dataset("2026-02"), make_dataset("2026-03")]
    obsolete_file = raw_folder / "202601-divvy-tripdata.csv"
    reusable_file = raw_folder / "202602-divvy-tripdata.csv"
    unrecognized_file = raw_folder / "notes.csv"
    acquired_file = staging_folder / "202603-divvy-tripdata.csv"

    obsolete_file.write_text(required_header())
    reusable_file.write_text(required_header())
    unrecognized_file.write_text("notes\n")
    acquired_file.write_text(required_header())
    comparison = compare_local_snapshot(required_datasets, raw_folder)

    refreshed_files = refresh_raw_data_snapshot(
        required_datasets,
        comparison,
        [acquired_file],
        raw_folder,
        staging_folder,
    )

    assert [file.name for file in refreshed_files] == [
        "202602-divvy-tripdata.csv",
        "202603-divvy-tripdata.csv",
    ]
    assert not obsolete_file.exists()
    assert not unrecognized_file.exists()
    verified = compare_local_snapshot(required_datasets, raw_folder, verify_provenance=True)
    assert verified.missing_datasets == []

    revised = replace(required_datasets[0], last_modified="2026-04-01T00:00:00.000Z")
    changed_csv = raw_folder / "202603-divvy-tripdata.csv"
    changed_csv.write_text(required_header().replace("ride_id", "ride_xx"))
    stale = compare_local_snapshot([revised, required_datasets[1]], raw_folder, verify_provenance=True)
    assert stale.missing_datasets == [revised, required_datasets[1]]


def test_refresh_raw_data_snapshot_preserves_previous_snapshot_when_validation_fails(
    tmp_path,
):
    raw_folder = tmp_path / "raw"
    staging_folder = tmp_path / "staging"
    raw_folder.mkdir()
    staging_folder.mkdir()
    required_datasets = [make_dataset("2026-02"), make_dataset("2026-03")]
    january_file = raw_folder / "202601-divvy-tripdata.csv"
    february_file = raw_folder / "202602-divvy-tripdata.csv"
    invalid_acquired_file = staging_folder / "202603-divvy-tripdata.csv"

    january_file.write_text(required_header())
    february_file.write_text(required_header())
    invalid_acquired_file.write_text(
        "ride_id,rideable_type,started_at,member_casual\n"
    )
    comparison = compare_local_snapshot(required_datasets, raw_folder)

    with pytest.raises(ValueError, match="ended_at"):
        refresh_raw_data_snapshot(
            required_datasets,
            comparison,
            [invalid_acquired_file],
            raw_folder,
            staging_folder,
        )

    assert sorted(file.name for file in raw_folder.glob("*.csv")) == [
        "202601-divvy-tripdata.csv",
        "202602-divvy-tripdata.csv",
    ]
    assert not (raw_folder / "202603-divvy-tripdata.csv").exists()


def test_refresh_raw_data_snapshot_requires_all_missing_months_before_replacing(
    tmp_path,
):
    raw_folder = tmp_path / "raw"
    staging_folder = tmp_path / "staging"
    raw_folder.mkdir()
    staging_folder.mkdir()
    required_datasets = [make_dataset("2026-02"), make_dataset("2026-03")]
    january_file = raw_folder / "202601-divvy-tripdata.csv"
    february_file = raw_folder / "202602-divvy-tripdata.csv"

    january_file.write_text(required_header())
    february_file.write_text(required_header())
    comparison = compare_local_snapshot(required_datasets, raw_folder)

    with pytest.raises(ValueError, match="2026-03"):
        refresh_raw_data_snapshot(
            required_datasets,
            comparison,
            [],
            raw_folder,
            staging_folder,
        )

    assert sorted(file.name for file in raw_folder.glob("*.csv")) == [
        "202601-divvy-tripdata.csv",
        "202602-divvy-tripdata.csv",
    ]


def test_refresh_raw_data_snapshot_restores_backup_when_replacement_fails(
    tmp_path,
    monkeypatch,
):
    raw_folder = tmp_path / "raw"
    staging_folder = tmp_path / "staging"
    raw_folder.mkdir()
    staging_folder.mkdir()
    required_datasets = [make_dataset("2026-02"), make_dataset("2026-03")]
    january_file = raw_folder / "202601-divvy-tripdata.csv"
    february_file = raw_folder / "202602-divvy-tripdata.csv"
    acquired_file = staging_folder / "202603-divvy-tripdata.csv"

    january_file.write_text(required_header())
    february_file.write_text(required_header())
    acquired_file.write_text(required_header())
    comparison = compare_local_snapshot(required_datasets, raw_folder)
    original_copy2 = download_data.shutil.copy2

    def fail_when_copying_replacement_to_raw(source, destination):
        source_path = Path(source)
        destination_path = Path(destination)
        if (
            source_path.parent.name == "raw_snapshot_replacement"
            and destination_path.parent == raw_folder
        ):
            raise OSError("simulated copy failure")
        return original_copy2(source, destination)

    monkeypatch.setattr(
        download_data.shutil,
        "copy2",
        fail_when_copying_replacement_to_raw,
    )

    with pytest.raises(RuntimeError, match="previous snapshot was restored"):
        refresh_raw_data_snapshot(
            required_datasets,
            comparison,
            [acquired_file],
            raw_folder,
            staging_folder,
        )

    assert sorted(file.name for file in raw_folder.glob("*.csv")) == [
        "202601-divvy-tripdata.csv",
        "202602-divvy-tripdata.csv",
    ]


def test_interrupted_snapshot_recovery_can_retry_after_write_failure(tmp_path, monkeypatch):
    raw_folder = tmp_path / "raw"
    staging_folder = tmp_path / "staging"
    backup_folder = staging_folder / "raw_snapshot_backup_ready"
    raw_folder.mkdir()
    backup_folder.mkdir(parents=True)
    (raw_folder / "partial.csv").write_text("partial replacement\n")
    original = backup_folder / "202601-divvy-tripdata.csv"
    original.write_text(required_header())

    def fail_copy(source, destination):
        raise OSError("simulated disk write failure")

    with monkeypatch.context() as patch:
        patch.setattr(download_data.shutil, "copy2", fail_copy)
        with pytest.raises(RuntimeError, match="Its backup is at"):
            download_data.recover_raw_data_snapshot(raw_folder, staging_folder)

    assert original.read_text() == required_header()
    download_data.recover_raw_data_snapshot(raw_folder, staging_folder)
    assert (raw_folder / original.name).read_text() == required_header()
    assert not (raw_folder / "partial.csv").exists()
    assert not backup_folder.exists()
