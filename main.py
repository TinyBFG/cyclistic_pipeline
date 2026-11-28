import argparse
import logging
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from src.analyze_data import create_all_summary_tables, save_summary_tables
from src.clean_data import clean_trip_data
from src.download_data import (
    DivvyDataset,
    SNAPSHOT_MANIFEST,
    SnapshotComparison,
    acquire_missing_datasets,
    compare_local_snapshot,
    fetch_available_datasets,
    get_month_from_raw_csv,
    recover_raw_data_snapshot,
    refresh_raw_data_snapshot,
    select_latest_datasets,
)
from src.load_data import PIPELINE_INPUT_COLUMNS, find_csv_files, load_trip_files
from src.performance import (
    PeakMemoryMonitor,
    PerformanceMetrics,
    format_performance_report,
    measure_stage,
)
from src.utils import ensure_project_folders, lock_pipeline_run


PROJECT_ROOT = Path(__file__).resolve().parent
logger = logging.getLogger("cyclistic.pipeline")
RAW_DATASET_COUNT = 12
RefreshMode = Literal["run", "check"]
REFRESH_EXPORT_VERSION = "1"
ANALYTICAL_COLUMNS = {
    "ride_id",
    "rideable_type",
    "started_at",
    "ended_at",
    "member_casual",
    "ride_length",
    "day_of_week",
    "year_month",
    "month",
    "hour",
}


def parse_arguments(arguments: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line options for running the pipeline."""
    parser = argparse.ArgumentParser(
        description="Run the Cyclistic data pipeline.",
    )
    parser.add_argument(
        "--measure-performance",
        action="store_true",
        help="Report stage timings, total runtime, and sampled peak memory.",
    )
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument(
        "--cached-snapshot",
        type=Path,
        help="Read the monthly CSVs in this directory without checking the Divvy source.",
    )
    inputs.add_argument(
        "--refresh-if-changed",
        dest="refresh_mode",
        action="store_const",
        const="run",
        help="Refresh the managed snapshot and exports when their source or BI output changed.",
    )
    inputs.add_argument(
        "--check-refresh",
        dest="refresh_mode",
        action="store_const",
        const="check",
        help="Check refresh eligibility without downloading or rebuilding exports.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        help="Write pipeline artifacts under this directory instead of the checkout.",
    )
    return parser.parse_args(arguments)


def format_month_window(required_datasets: list[DivvyDataset]) -> str:
    """Return a readable first-month to last-month range for status output."""
    if not required_datasets:
        return "no monthly datasets found"

    return f"{required_datasets[0].month} to {required_datasets[-1].month}"


def inspect_source_snapshot(
    raw_data: Path,
) -> tuple[list[DivvyDataset], SnapshotComparison]:
    """List the current source window and compare it with the local snapshot."""
    logger.info("Checking Divvy data source")
    available_datasets = fetch_available_datasets()
    required_datasets = select_latest_datasets(
        available_datasets,
        dataset_count=RAW_DATASET_COUNT,
    )

    if not required_datasets:
        raise ValueError("No monthly Divvy datasets were found at the official source.")
    if len(required_datasets) != RAW_DATASET_COUNT:
        raise ValueError(
            f"Divvy listed {len(required_datasets)} distinct monthly datasets. "
            f"At least {RAW_DATASET_COUNT} are required to replace the snapshot."
        )

    logger.info("Required source window: %s", format_month_window(required_datasets))

    return required_datasets, compare_local_snapshot(
        required_datasets, raw_data, verify_provenance=True
    )


def snapshot_is_current(comparison: SnapshotComparison) -> bool:
    return (
        not comparison.missing_datasets
        and not comparison.obsolete_files
        and not comparison.unrecognized_files
    )


def ensure_latest_raw_snapshot(paths: dict[str, Path]) -> list[Path]:
    """Ensure data/raw contains the latest rolling Divvy raw-data snapshot."""
    recover_raw_data_snapshot(paths["raw_data"], paths["staging_data"])
    required_datasets, comparison = inspect_source_snapshot(paths["raw_data"])
    return update_raw_snapshot(paths, required_datasets, comparison)


def update_raw_snapshot(
    paths: dict[str, Path],
    required_datasets: list[DivvyDataset],
    comparison: SnapshotComparison,
) -> list[Path]:
    if snapshot_is_current(comparison):
        logger.info("Local raw-data snapshot is current")
        return find_csv_files(paths["raw_data"])

    if comparison.reusable_files:
        logger.info("Reusing %d existing monthly files", len(comparison.reusable_files))
    if comparison.missing_datasets:
        logger.info("Downloading %d missing monthly files", len(comparison.missing_datasets))
    if comparison.obsolete_files:
        logger.info("Removing %d obsolete monthly files after validation", len(comparison.obsolete_files))
    if comparison.unrecognized_files:
        logger.warning(
            "Removing %d unrecognized CSV files after validation", len(comparison.unrecognized_files)
        )

    with TemporaryDirectory(dir=paths["staging_data"], prefix="acquire-") as acquisition:
        acquired_files = acquire_missing_datasets(comparison.missing_datasets, Path(acquisition))
        refreshed_files = refresh_raw_data_snapshot(
            required_datasets,
            comparison,
            acquired_files,
            paths["raw_data"],
            paths["staging_data"],
        )
    logger.info("Raw-data snapshot updated successfully")
    return refreshed_files


def refresh_fingerprint(paths: dict[str, Path]) -> str | None:
    """Bind the last successful refresh to its source manifest and BI export."""
    files = (
        paths["raw_data"] / SNAPSHOT_MANIFEST,
        paths["tables"] / "ride_activity_summary.csv",
    )
    hashes = [REFRESH_EXPORT_VERSION]
    try:
        for path in files:
            with path.open("rb") as stream:
                hashes.append(file_digest(stream, "sha256").hexdigest())
    except FileNotFoundError:
        return None
    return "\n".join(hashes) + "\n"


def refresh_is_published(paths: dict[str, Path], receipt: Path) -> bool:
    if not receipt.is_file():
        return False
    return refresh_fingerprint(paths) == receipt.read_text(encoding="utf-8")


def validate_processed_data(dataframe) -> None:
    """Check that cleaned data is ready for analysis and export."""
    if dataframe.empty:
        raise ValueError("Cleaned dataset is empty after cleaning.")

    missing_columns = ANALYTICAL_COLUMNS.difference(dataframe.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"Cleaned dataset is missing analytical columns: {missing}")

    if dataframe["started_at"].isna().any() or dataframe["ended_at"].isna().any():
        raise ValueError("Cleaned dataset still contains invalid start or end times.")

    valid_durations = dataframe["ride_length"].between(0, 24 * 60, inclusive="right")
    if not valid_durations.fillna(False).all():
        raise ValueError("Cleaned dataset still contains invalid ride durations.")


def _run_pipeline(
    measure_performance: bool,
    timings: dict[str, float],
    cached_snapshot: Path | None = None,
    output_root: Path | None = None,
    refresh_mode: RefreshMode | None = None,
) -> None:
    """Run the pipeline stages and record optional stage timings."""
    stage = "starting"
    logger.info("Starting Cyclistic pipeline")

    try:
        stage = "preparing project folders"
        with measure_stage(stage, timings, enabled=measure_performance):
            paths = ensure_project_folders(output_root or PROJECT_ROOT)

        receipt = paths["staging_data"] / "refresh_receipt.sha256"
        stage = "refreshing raw data snapshot"
        if cached_snapshot is not None:
            stage = "selecting cached raw data snapshot"
        with measure_stage(stage, timings, enabled=measure_performance):
            if refresh_mode is not None:
                if refresh_mode == "check" and any(
                    (paths["staging_data"] / name).exists()
                    for name in ("raw_snapshot_backup_ready", "raw_snapshot_backup")
                ):
                    logger.info("Refresh required: pending snapshot recovery")
                    return
                if refresh_mode == "run":
                    recover_raw_data_snapshot(paths["raw_data"], paths["staging_data"])
                required_datasets, comparison = inspect_source_snapshot(paths["raw_data"])
                current = snapshot_is_current(comparison) and refresh_is_published(paths, receipt)
                logger.info("Refresh %s", "is current" if current else "required")
                if current or refresh_mode == "check":
                    return
                csv_files = update_raw_snapshot(paths, required_datasets, comparison)
            elif cached_snapshot is None:
                csv_files = ensure_latest_raw_snapshot(paths)
            else:
                csv_files = find_csv_files(cached_snapshot)
                months = [get_month_from_raw_csv(path) for path in csv_files]
                if len(months) != RAW_DATASET_COUNT or None in months:
                    raise ValueError(
                        f"A cached snapshot must contain {RAW_DATASET_COUNT} Divvy monthly CSVs."
                    )
                logger.info("Using cached snapshot: %s", ", ".join(months))
        if not csv_files:
            raise FileNotFoundError(
                f"No CSV files found in {paths['raw_data']}. "
                "The raw-data snapshot refresh did not produce input files."
            )

        receipt.unlink(missing_ok=True)
        stage = "loading raw trip data"
        logger.info("Loading raw trip data")
        with measure_stage(stage, timings, enabled=measure_performance):
            raw_trips = load_trip_files(csv_files, columns=PIPELINE_INPUT_COLUMNS)
            raw_row_count = len(raw_trips)

        stage = "cleaning and preparing trip data"
        logger.info("Cleaning and preparing trip data")
        with measure_stage(stage, timings, enabled=measure_performance):
            cleaned_trips = clean_trip_data(raw_trips)
            del raw_trips

        stage = "validating cleaned data"
        logger.info("Validating cleaned data")
        with measure_stage(stage, timings, enabled=measure_performance):
            validate_processed_data(cleaned_trips)

        stage = "creating summary tables"
        logger.info("Creating summary tables")
        with measure_stage(stage, timings, enabled=measure_performance):
            summary_tables = create_all_summary_tables(cleaned_trips)

        stage = "exporting cleaned data"
        logger.info("Exporting cleaned data")
        cleaned_path = paths["processed_data"] / "cyclistic_cleaned.csv"
        partial_export = cleaned_path.with_suffix(".csv.part")
        with measure_stage(stage, timings, enabled=measure_performance):
            try:
                cleaned_trips.to_csv(partial_export, index=False)
                partial_export.replace(cleaned_path)
            finally:
                partial_export.unlink(missing_ok=True)

        stage = "saving summary tables"
        with measure_stage(stage, timings, enabled=measure_performance):
            save_summary_tables(summary_tables, paths["tables"])

        stage = "creating charts"
        logger.info("Creating charts")
        with measure_stage(stage, timings, enabled=measure_performance):
            from src.visualize_data import create_all_charts

            create_all_charts(summary_tables, paths["charts"])

        if cached_snapshot is None:
            stage = "recording the completed refresh"
            fingerprint = refresh_fingerprint(paths)
            if fingerprint is not None:
                partial_receipt = receipt.with_suffix(".part")
                partial_receipt.write_text(fingerprint, encoding="utf-8")
                partial_receipt.replace(receipt)

    except Exception as error:
        logger.error("Pipeline failed while %s: %s", stage, error)
        raise

    cleaned_row_count = len(cleaned_trips)

    logger.info(
        "Pipeline completed: source_files=%d raw_rows=%d cleaned_rows=%d excluded_rows=%d",
        len(csv_files), raw_row_count, cleaned_row_count, raw_row_count - cleaned_row_count,
    )
    logger.info("Exports written: cleaned=%s tables=%s charts=%s", cleaned_path, paths["tables"], paths["charts"])


def main(
    measure_performance: bool = False,
    *,
    cached_snapshot: Path | None = None,
    output_root: Path | None = None,
    refresh_mode: RefreshMode | None = None,
) -> PerformanceMetrics:
    """Run the workflow and return any requested performance measurements."""
    if cached_snapshot is not None and refresh_mode is not None:
        raise ValueError("Cached snapshot and refresh modes are mutually exclusive.")
    timings: dict[str, float] = {}
    total_runtime: dict[str, float] = {}
    memory_monitor = PeakMemoryMonitor(enabled=measure_performance)

    with lock_pipeline_run(output_root or PROJECT_ROOT), memory_monitor:
        with measure_stage(
            "pipeline",
            total_runtime,
            enabled=measure_performance,
        ):
            _run_pipeline(measure_performance, timings, cached_snapshot, output_root, refresh_mode)

    sampled_peak_rss_bytes = (
        memory_monitor.peak_rss_bytes if measure_performance else None
    )
    metrics = PerformanceMetrics(
        stage_timings=timings,
        total_runtime_seconds=total_runtime.get("pipeline"),
        sampled_peak_rss_bytes=sampled_peak_rss_bytes,
    )
    if measure_performance:
        print()
        print(format_performance_report(metrics))
    return metrics


if __name__ == "__main__":
    command_line_arguments = parse_arguments()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    main(
        measure_performance=command_line_arguments.measure_performance,
        cached_snapshot=command_line_arguments.cached_snapshot,
        output_root=command_line_arguments.output_root,
        refresh_mode=command_line_arguments.refresh_mode,
    )
