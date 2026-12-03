"""Verified editions and an explicit, repeatable import into the library."""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

import persistence
from console import next_record_id
from models import Book


MANIFEST_PATH = Path(__file__).with_name("catalog_books.json")


def normalize_isbn(value):
    """Use ISBN-13 as identity, including equivalent ISBN-10 editions."""
    value = re.sub(r"[\s-]", "", value).upper()
    if re.fullmatch(r"[0-9]{9}[0-9X]", value):
        if sum((10 - index) * (10 if char == "X" else int(char)) for index, char in enumerate(value)) % 11:
            return None
        prefix = "978" + value[:9]
        check = (-sum(int(char) * (1 if index % 2 == 0 else 3) for index, char in enumerate(prefix))) % 10
        return prefix + str(check)
    if re.fullmatch(r"[0-9]{13}", value):
        if sum(int(char) * (1 if index % 2 == 0 else 3) for index, char in enumerate(value)) % 10 == 0:
            return value
    return None


def load_editions(path=MANIFEST_PATH):
    records = json.loads(path.read_text(encoding="utf-8"))
    editions = {}
    for record in records:
        isbn = normalize_isbn(record["isbn"])
        if not isbn or isbn in editions:
            raise ValueError("ISBN non valido o duplicato nel catalogo di esempio.")
        if not isinstance(record["year"], int) or not 1 <= record["year"] <= 9999:
            raise ValueError("Anno non valido nel catalogo di esempio.")
        for field in ("title", "author", "category", "publisher"):
            if not isinstance(record[field], str) or not record[field].strip() or any(char in record[field] for char in "|\r\n"):
                raise ValueError(f"Campo {field} non valido nel catalogo di esempio.")
        if (
            not re.fullmatch(r"https://openlibrary\.org/books/OL[0-9]+M", record["edition_url"])
            or record["metadata_url"] != record["edition_url"] + ".json"
            or not re.fullmatch(r"https://covers\.openlibrary\.org/b/id/[0-9]+-M\.jpg\?default=false", record["cover_url"])
        ):
            raise ValueError("Fonte o provider non consentito nel catalogo di esempio.")
        editions[isbn] = record
    return editions


def import_books(copies=3):
    if not isinstance(copies, int) or not 1 <= copies <= 1000000:
        raise ValueError("Il numero di copie deve essere tra 1 e 1000000.")
    editions = load_editions()

    def operation(books, users, loans):
        existing = {normalize_isbn(book.isbn) for book in books}
        added = 0
        for isbn, record in editions.items():
            if isbn in existing:
                continue
            books.append(Book(
                id=next_record_id(books), title=record["title"], author=record["author"],
                category=record["category"], year=record["year"], isbn=record["isbn"],
                total_copies=copies, available_copies=copies, is_active=1,
            ))
            existing.add(isbn)
            added += 1
        return added

    return persistence.update_data(operation)


def main():
    parser = argparse.ArgumentParser(description="Importa i libri verificati senza modificare i record esistenti.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Cartella dati SQLite da aggiornare.")
    parser.add_argument("--copies", type=int, default=3, help="Copie dimostrative per ogni nuovo libro.")
    args = parser.parse_args()
    persistence.DATA_DIR = args.data_dir
    persistence.DATABASE_PATH = args.data_dir / "library.sqlite3"
    persistence.TABLES = tuple(
        (name, model, args.data_dir / path.name)
        for name, model, path in persistence.TABLES
    )
    try:
        added = import_books(args.copies)
    except (OSError, ValueError, KeyError, OverflowError, sqlite3.Error) as error:
        print(f"Importazione annullata: {error}", file=sys.stderr)
        return 1
    print(f"Libri aggiunti: {added}. Record esistenti conservati.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
