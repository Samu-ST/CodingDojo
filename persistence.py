import logging
import os
import shutil
import sys
import tempfile
from dataclasses import astuple
from pathlib import Path


DATA_DIR = Path("data")
BOOKS_PATH = DATA_DIR / "books.txt"
USERS_PATH = DATA_DIR / "users.txt"
LOANS_PATH = DATA_DIR / "loans.txt"

logger = logging.getLogger(__name__)


def load_archive(path, record_type, converters):
    """Only an absent file means an empty collection; unreadable or malformed files fail."""
    try:
        archive = path.open(encoding="utf-8")
    except FileNotFoundError:
        logger.info("archive_missing model=%s", record_type.__name__)
        return []

    records = []
    with archive:
        for line_number, line in enumerate(archive, start=1):
            if not line.strip():
                continue
            values = line.rstrip("\r\n").split("|")
            if len(values) != len(converters):
                raise ValueError(f"{path}:{line_number}: expected {len(converters)} fields, found {len(values)}")
            try:
                fields = [convert(value) for convert, value in zip(converters, values)]
            except ValueError as error:
                raise ValueError(f"{path}:{line_number}: invalid numeric field") from error
            records.append(record_type(*fields))
    logger.info("archive_loaded model=%s records=%d", record_type.__name__, len(records))
    return records


def save_data(books, users, loans):
    """Stage all files before replacement and roll back handled replacement failures.

    Backups survive a failed rollback for manual recovery. Separate filesystem
    replacements are not a transaction against power loss or concurrent writers.
    """
    staging = None
    replaced = []
    preserve_backups = False
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".library-save-", dir=DATA_DIR))
        archives = ((BOOKS_PATH, books), (USERS_PATH, users), (LOANS_PATH, loans))
        backups = {}
        for path, records in archives:
            if path.exists():
                backup = staging / (path.name + ".bak")
                shutil.copyfile(path, backup)
                backups[path] = backup
            else:
                backups[path] = None
            with (staging / (path.name + ".new")).open("w", encoding="utf-8") as archive:
                for record in records:
                    values = list(map(str, astuple(record)))
                    if any(character in value for value in values for character in "|\r\n"):
                        raise ValueError("Invalid archive separator in record.")
                    archive.write("|".join(values) + "\n")
                archive.flush()
                os.fsync(archive.fileno())
        for path, _ in archives:
            os.replace(staging / (path.name + ".new"), path)
            replaced.append(path)
    except (OSError, ValueError) as error:
        logger.error("archive_save_failed error_type=%s", type(error).__name__)
        print(f"Error while saving data: {error}", file=sys.stderr)
        for path in reversed(replaced):
            try:
                backup = backups[path]
                if backup is None:
                    path.unlink()
                else:
                    os.replace(backup, path)
            except OSError:
                preserve_backups = True
                logger.critical("archive_recovery_failed backups_retained=true")
                print(f"Recovery failed for {path}; backup files retained in {staging}.", file=sys.stderr)
        return False
    finally:
        if staging is not None and not preserve_backups:
            try:
                shutil.rmtree(staging)
            except OSError:
                logger.warning("archive_cleanup_failed")
                print(f"Could not remove temporary save files in {staging}.", file=sys.stderr)
    logger.info("archives_saved books=%d users=%d loans=%d", len(books), len(users), len(loans))
    return True
"""UTF-8, pipe-separated archives; conversion errors must never trigger a save."""

