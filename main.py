import logging
import sqlite3
import sys

from console import show_menu
from persistence import load_data, save_data


logger = logging.getLogger(__name__)


def main():
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logger.info("application_started")
    try:
        books, users, loans = load_data()
    except (OSError, ValueError, OverflowError, sqlite3.Error) as error:
        logger.error("database_load_failed error_type=%s", type(error).__name__)
        print(f"Error while loading data: {error}", file=sys.stderr)
        return 1

    print("Library management system started.")
    try:
        show_menu(books, users, loans)
    except EOFError:
        logger.info("input_closed unsaved_changes_discarded=true")
        print("\nInput closed.", file=sys.stderr)
        return 1

    saved = save_data(books, users, loans)
    logger.info("application_stopped saved=%s", saved)
    return 0 if saved else 1


if __name__ == "__main__":
    sys.exit(main())
