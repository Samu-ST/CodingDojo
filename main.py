import logging
import sys

from console import show_menu
from models import Book, Loan, User
from persistence import BOOKS_PATH, USERS_PATH, LOANS_PATH, load_archive, save_data


logger = logging.getLogger(__name__)


def main():
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logger.info("application_started")
    try:
        books = load_archive(BOOKS_PATH, Book, (int, str, str, str, int, str, int, int, int, int))
        users = load_archive(USERS_PATH, User, (int, str, str, str, str, int, int, int))
        loans = load_archive(LOANS_PATH, Loan, (int, int, int, str, str, str, int))
    except (OSError, ValueError) as error:
        logger.error("archive_load_failed error_type=%s", type(error).__name__)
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
