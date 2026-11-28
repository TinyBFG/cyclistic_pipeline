from contextlib import contextmanager
import os
from pathlib import Path


DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

MONTH_ORDER = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

RIDER_ORDER = ["casual", "member"]


@contextmanager
def lock_pipeline_run(project_root: Path):
    """Hold a process lock for the run's snapshot and output workspace."""
    lock_path = project_root / "data" / "staging" / ".pipeline.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as lock_file:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError(
                f"Could not lock pipeline workspace {project_root}. "
                "Another pipeline run may be active."
            ) from error
        yield


def ensure_project_folders(project_root: Path) -> dict[str, Path]:
    """Create expected project folders and return their paths."""
    paths = {
        "raw_data": project_root / "data" / "raw",
        "processed_data": project_root / "data" / "processed",
        "sample_data": project_root / "data" / "sample",
        "staging_data": project_root / "data" / "staging",
        "charts": project_root / "outputs" / "charts",
        "tables": project_root / "outputs" / "tables",
        "final_report": project_root / "outputs" / "final_report",
        "docs": project_root / "docs",
    }

    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)

    return paths
