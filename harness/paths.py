"""File locations, all relative to the repository root."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

PACKAGE = REPO_ROOT / "harness"
TASK_FILES = REPO_ROOT / "task"
SANDBOX_FILES = PACKAGE / "sandbox_files"
CONDITIONS_FILE = PACKAGE / "conditions.json"
SCHEDULES = PACKAGE / "schedules"

# Run records, labels and transcripts of the batches you run yourself. Not committed.
RESULTS = REPO_ROOT / "results"


def rel(path: Path) -> str:
    """Path relative to the repository root, as a string, for records and messages."""
    return str(Path(path).resolve().relative_to(REPO_ROOT))
