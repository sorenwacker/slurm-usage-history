"""Yearly job-history files: merged under a lock and replaced atomically, never overwritten blind.

A cluster's history for a year lives in one parquet file. A file that cannot be read is
left as it is and the merge fails, because writing the new jobs in its place would delete
the year's history.
"""

import fcntl
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

# Read once at import, while no other thread can observe the temporary umask change
_UMASK = os.umask(0)
os.umask(_UMASK)


class HistoryFileError(RuntimeError):
    """An existing history file cannot be read; it was left unchanged."""


@contextmanager
def _directory_lock(directory: Path) -> Iterator[None]:
    """Exclusive lock on a directory, shared by threads and processes, without adding a file to it."""
    fd = os.open(directory, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)  # closing releases the lock


def _replace_parquet(path: Path, df: pd.DataFrame) -> None:
    """Write ``df`` beside ``path`` and rename it over ``path``; the name never ends in .parquet until complete."""
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    os.close(fd)
    try:
        df.to_parquet(temporary, index=False, engine="pyarrow")
        os.chmod(temporary, path.stat().st_mode & 0o777 if path.exists() else 0o666 & ~_UMASK)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def merge_into_year_file(year_file: Path, jobs: pd.DataFrame) -> pd.DataFrame:
    """Add ``jobs`` to ``year_file``; a job already present is replaced by its newer record.

    Returns:
        The merged history of the year

    Raises:
        HistoryFileError: If ``year_file`` exists but cannot be read
    """
    year_file.parent.mkdir(parents=True, exist_ok=True)
    with _directory_lock(year_file.parent):
        if year_file.exists():
            try:
                existing = pd.read_parquet(year_file)
            except Exception as e:
                msg = f"{year_file} cannot be read ({e}); it was left unchanged"
                raise HistoryFileError(msg) from e
            merged = pd.concat([existing, jobs], ignore_index=True)
        else:
            merged = jobs
        if "JobID" in merged.columns:
            merged = merged.drop_duplicates(subset=["JobID"], keep="last")
        _replace_parquet(year_file, merged)
    return merged
