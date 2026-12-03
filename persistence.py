"""SQLite snapshots with a transactional, one-time import of the legacy archives."""

import logging
import sqlite3
import sys
from contextlib import closing
from dataclasses import astuple, fields
from pathlib import Path

from models import Book, Loan, User


DATA_DIR = Path("data")
DATABASE_PATH = DATA_DIR / "library.sqlite3"
BOOKS_PATH = DATA_DIR / "books.txt"
USERS_PATH = DATA_DIR / "users.txt"
LOANS_PATH = DATA_DIR / "loans.txt"
SCHEMA_VERSION = 1
TABLES = (
    ("books", Book, BOOKS_PATH),
    ("users", User, USERS_PATH),
    ("loans", Loan, LOANS_PATH),
)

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


def _column_names(record_type):
    return ", ".join(f'"{field.name}"' for field in fields(record_type))


def _write_records(connection, collections):
    for (table, record_type, _), records in zip(TABLES, collections):
        connection.execute(f'DELETE FROM "{table}"')
        placeholders = ", ".join("?" for _ in range(len(fields(record_type)) + 1))
        connection.executemany(
            f'INSERT INTO "{table}" (position, {_column_names(record_type)}) VALUES ({placeholders})',
            ((position, *astuple(record)) for position, record in enumerate(records)),
        )


def _initialize_database(connection):
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version == SCHEMA_VERSION:
        return
    if version != 0:
        raise ValueError(f"Unsupported database schema version: {version}")

    collections = [
        load_archive(path, record_type, tuple(field.type for field in fields(record_type)))
        for _, record_type, path in TABLES
    ]
    for table, record_type, _ in TABLES:
        columns = ", ".join(
            f'"{field.name}" {"INTEGER" if field.type is int else "TEXT"} NOT NULL'
            for field in fields(record_type)
        )
        # Position preserves sorted lists and accepts duplicate IDs from legacy archives.
        connection.execute(f'CREATE TABLE "{table}" (position INTEGER PRIMARY KEY, {columns})')
    _write_records(connection, collections)
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    logger.info("legacy_import_staged")


def _read_records(connection):
    return tuple(
        [
            record_type(*row)
            for row in connection.execute(
                f'SELECT {_column_names(record_type)} FROM "{table}" ORDER BY position'
            )
        ]
        for table, record_type, _ in TABLES
    )


def update_data(operation):
    """Read, mutate and write one snapshot while holding the SQLite write lock."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE_PATH)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        _initialize_database(connection)
        collections = _read_records(connection)
        result = operation(*collections)
        _write_records(connection, collections)
        return result


def load_data():
    """Initialize and import atomically, then read all collections from one snapshot."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE_PATH)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        _initialize_database(connection)
        collections = _read_records(connection)
    logger.info("database_loaded books=%d users=%d loans=%d", *(len(records) for records in collections))
    return collections


def save_data(books, users, loans):
    """Commit all three collections together; any failure rolls back the full snapshot."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(DATABASE_PATH)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            _initialize_database(connection)
            _write_records(connection, (books, users, loans))
    except (OSError, ValueError, OverflowError, sqlite3.Error) as error:
        logger.error("database_save_failed error_type=%s", type(error).__name__)
        print(f"Error while saving data: {error}", file=sys.stderr)
        return False
    logger.info("database_saved books=%d users=%d loans=%d", len(books), len(users), len(loans))
    return True

