import os
import re
import shutil
import sys
import tempfile
from dataclasses import astuple, dataclass
from datetime import date, timedelta
from pathlib import Path


DATA_DIR = Path("data")
BOOKS_PATH = DATA_DIR / "books.txt"
USERS_PATH = DATA_DIR / "users.txt"
LOANS_PATH = DATA_DIR / "loans.txt"


@dataclass
class Book:
    id: int = 0
    title: str = ""
    author: str = ""
    category: str = ""
    year: int = 0
    isbn: str = ""
    total_copies: int = 0
    available_copies: int = 0
    total_loans: int = 0
    is_active: int = 0


@dataclass
class User:
    id: int = 0
    first_name: str = ""
    last_name: str = ""
    phone: str = ""
    email: str = ""
    max_loans: int = 0
    total_loans: int = 0
    is_active: int = 0


@dataclass
class Loan:
    id: int = 0
    user_id: int = 0
    book_id: int = 0
    loan_date: str = ""
    due_date: str = ""
    return_date: str = ""
    is_active: int = 0


def read_field(prompt, *, required=False):
    while True:
        value = input(prompt)
        if required and not value.strip():
            print("A value is required.")
        elif not any(character in value for character in "|\r\n"):
            return value
        else:
            print("Archive separators and line breaks are not allowed.")


def read_number(prompt):
    while True:
        text = input(prompt).strip()
        if re.fullmatch(r"[+-]?[0-9]+", text):
            try:
                return int(text)
            except ValueError:
                pass
        print("Invalid integer. Try again.")


def read_number_in_range(prompt, minimum, maximum):
    while True:
        value = read_number(prompt)
        if minimum <= value <= maximum:
            return value
        print(f"Enter a value between {minimum} and {maximum}.")


def read_positive_id(prompt):
    while True:
        value = read_number(prompt)
        if value > 0:
            return value
        print("ID must be positive.")


def next_record_id(records):
    return max(0, max((record.id for record in records), default=0)) + 1


def find_by_id(records, record_id):
    return next((record for record in records if record.id == record_id), None)


def add_book(books):
    book = Book(id=next_record_id(books), is_active=1)
    book.title = read_field("Title: ", required=True)
    book.author = read_field("Author: ", required=True)
    book.category = read_field("Category: ")
    book.year = read_number_in_range("Year: ", 1, 9999)
    book.isbn = read_field("ISBN: ")
    book.total_copies = read_number_in_range("Total quantity: ", 1, 1000000)
    book.available_copies = book.total_copies

    books.append(book)
    print(f"Book added with ID {book.id}.")


def edit_book(books):
    book_id = read_positive_id("Book ID to update: ")
    book = find_by_id(books, book_id)
    if book is None:
        print(f"Book {book_id} not found.")
        return

    title = read_field("New title (blank to keep current): ")
    author = read_field("New author (blank to keep current): ")
    category = read_field("New category (blank to keep current): ")
    isbn = read_field("New ISBN (blank to keep current): ")
    if title.strip():
        book.title = title
    if author.strip():
        book.author = author
    if category.strip():
        book.category = category
    if isbn.strip():
        book.isbn = isbn

    print("Book updated.")


def deactivate_book(books):
    book_id = read_positive_id("Book ID to deactivate: ")
    book = find_by_id(books, book_id)
    if book is None:
        print(f"Book {book_id} not found.")
        return
    book.is_active = 0
    print("Book deactivated.")


def search_books(books):
    query = input("Search by title/author/category: ").casefold()
    found = False
    for book in books:
        if book.is_active and any(query in field.casefold() for field in (book.title, book.author, book.category)):
            print(f"[{book.id}] {book.title} | {book.author} | {book.category} | {book.year} | avail. {book.available_copies}/{book.total_copies}")
            found = True

    if not found:
        print("No books found.")


def list_books(books, active_only):
    if not books:
        print("No books available.")
        return

    for book in books:
        if active_only and not book.is_active:
            continue
        status = "active" if book.is_active else "deactivated"
        print(f"[{book.id}] {book.title}")
        print(f"    Author: {book.author}")
        print(f"    Category: {book.category} | Year: {book.year} | ISBN: {book.isbn}")
        print(f"    Availability: {book.available_copies}/{book.total_copies} | Total loans: {book.total_loans} | Status: {status}")


def add_user(users):
    user = User(id=next_record_id(users), is_active=1)
    user.first_name = read_field("First: ", required=True)
    user.last_name = read_field("Last name: ", required=True)
    user.phone = read_field("Phone: ")
    user.email = read_field("Email: ")
    user.max_loans = read_number_in_range("Maximum active loans: ", 1, 20)

    users.append(user)
    print(f"User added with ID {user.id}.")


def edit_user(users):
    user_id = read_positive_id("User ID to update: ")
    user = find_by_id(users, user_id)
    if user is None:
        print(f"User {user_id} not found.")
        return

    first_name = read_field("New first name (blank to keep current): ")
    last_name = read_field("New last name (blank to keep current): ")
    phone = read_field("New phone (blank to keep current): ")
    email = read_field("New email (blank to keep current): ")
    if first_name.strip():
        user.first_name = first_name
    if last_name.strip():
        user.last_name = last_name
    if phone.strip():
        user.phone = phone
    if email.strip():
        user.email = email

    print("User updated.")


def deactivate_user(users):
    user_id = read_positive_id("User ID to deactivate: ")
    user = find_by_id(users, user_id)
    if user is None:
        print(f"User {user_id} not found.")
        return
    user.is_active = 0
    print("User deactivated.")


def search_users(users):
    query = input("Search by first name/last name/email: ").casefold()
    found = False
    for user in users:
        if user.is_active and any(query in field.casefold() for field in (user.first_name, user.last_name, user.email)):
            print(f"[{user.id}] {user.first_name} {user.last_name} | {user.phone} | {user.email} | max {user.max_loans}")
            found = True

    if not found:
        print("No users found.")


def list_users(users, active_only):
    if not users:
        print("No users available.")
        return

    for user in users:
        if active_only and not user.is_active:
            continue
        status = "active" if user.is_active else "deactivated"
        print(f"[{user.id}] {user.first_name} {user.last_name}")
        print(f"    Phone: {user.phone} | Email: {user.email}")
        print(f"    Max loans: {user.max_loans} | Total loans: {user.total_loans} | Status: {status}")


def create_loan(books, users, loans):
    book_id = read_positive_id("Book ID: ")
    user_id = read_positive_id("User ID: ")
    book = find_by_id(books, book_id)
    user = find_by_id(users, user_id)
    if book is None or user is None:
        print("Book or user not found.")
        return
    if not book.is_active or not user.is_active:
        print("Book and user must be active.")
        return
    if book.available_copies <= 0:
        print("No available copies.")
        return
    if sum(loan.user_id == user_id and bool(loan.is_active) for loan in loans) >= user.max_loans:
        print("User loan limit reached.")
        return

    today = date.today()
    loan = Loan(
        id=next_record_id(loans),
        user_id=user_id,
        book_id=book_id,
        loan_date=today.isoformat(),
        due_date=(today + timedelta(days=14)).isoformat(),
        is_active=1,
    )
    loans.append(loan)
    book.available_copies -= 1
    book.total_loans += 1
    user.total_loans += 1
    print(f"Loan created with ID {loan.id}. Due date: {loan.due_date}")


def return_loan(books, loans):
    loan_id = read_positive_id("Loan ID to close: ")
    loan = find_by_id(loans, loan_id)
    if loan is None:
        print(f"Loan {loan_id} not found.")
        return
    if not loan.is_active:
        print(f"Loan {loan_id} is already closed.")
        return
    book = find_by_id(books, loan.book_id)
    if book is None:
        print(f"Book {loan.book_id} not found.")
        return
    if book.available_copies >= book.total_copies:
        print("Invalid book availability; return cancelled.")
        return

    book.available_copies += 1
    loan.return_date = date.today().isoformat()
    loan.is_active = 0
    print(f"Loan closed on {loan.return_date}.")


def list_active_loans(loans):
    active_loans = [loan for loan in loans if loan.is_active]
    for loan in active_loans:
        print(f"[{loan.id}] User {loan.user_id} | Book {loan.book_id} | {loan.loan_date} -> {loan.due_date}")

    if not active_loans:
        print("No active loan.")


def list_overdue_loans(loans):
    today = date.today().isoformat()
    overdue_loans = [loan for loan in loans if loan.is_active and loan.due_date < today]
    for loan in overdue_loans:
        print(f"[{loan.id}] User {loan.user_id} | Book {loan.book_id} | overdue on {loan.due_date}")

    if not overdue_loans:
        print("No overdue loan.")


def show_loan_history(loans, user_id):
    user_loans = [loan for loan in loans if loan.user_id == user_id]
    for loan in user_loans:
        returned = loan.return_date or "-"
        status = "active" if loan.is_active else "closed"
        print(f"[{loan.id}] Book {loan.book_id} | {loan.loan_date} -> {loan.due_date} | Returned: {returned} | Status: {status}")

    if not user_loans:
        print("No loans found for the selected user.")


def load_archive(path, record_type, converters):
    try:
        archive = path.open(encoding="utf-8")
    except FileNotFoundError:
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
    return records


def save_data(books, users, loans):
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
    except (OSError, ValueError, UnicodeError) as error:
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
                print(f"Recovery failed for {path}; backup files retained in {staging}.", file=sys.stderr)
        return False
    finally:
        if staging is not None and not preserve_backups:
            try:
                shutil.rmtree(staging)
            except OSError:
                print(f"Could not remove temporary save files in {staging}.", file=sys.stderr)
    return True


def show_statistics(books, users, loans):
    active_books = [book for book in books if book.is_active]
    active_users = [user for user in users if user.is_active]
    active_loans = [loan for loan in loans if loan.is_active]
    today = date.today().isoformat()
    overdue = sum(loan.due_date < today for loan in active_loans)
    best_book = max(active_books, key=lambda book: book.total_loans, default=None)
    best_user = max(active_users, key=lambda user: user.total_loans, default=None)

    print("\n===== STATISTICS =====")
    print(f"Active books: {len(active_books)}")
    print(f"Active users: {len(active_users)}")
    print(f"Active loans: {len(active_loans)}")
    print(f"Overdue loan: {overdue}")
    print(f"Catalog Size: {len(active_books)}")
    if best_book is not None:
        print(f"Most borrowed book: {best_book.title} ({best_book.total_loans} loans)")
    if best_user is not None:
        print(f"Most active user: {best_user.first_name} {best_user.last_name} ({best_user.total_loans} loans)")


def show_menu(books, users, loans):
    while True:
        print("\n===== LIBRARY =====")
        print("1. Book management")
        print("2. User management")
        print("3. Loan management")
        print("4. Statistics")
        print("5. Save Data\n")
        print("0. Exit")
        main_choice = read_number_in_range("Choice: ", 0, 5)

        match main_choice:
            case 1:
                while True:
                    print("\n===== BOOK MANAGEMENT =====")
                    print("1. Add book")
                    print("2. Update Book")
                    print("3. Deactivate book")
                    print("4. Search book")
                    print("5. View Books")
                    print("6. Sort by title")
                    print("7. Sort by author")
                    print("8. Sort by year")
                    print("0. Back")
                    submenu_choice = read_number_in_range("Choice: ", 0, 8)

                    match submenu_choice:
                        case 0:
                            break
                        case 1:
                            add_book(books)
                        case 2:
                            edit_book(books)
                        case 3:
                            deactivate_book(books)
                        case 4:
                            search_books(books)
                        case 5:
                            list_books(books, active_only=True)
                        case 6:
                            books.sort(key=lambda book: book.title)
                            print("Books sorted by title.")
                        case 7:
                            books.sort(key=lambda book: book.author)
                            print("Books sorted by author.")
                        case 8:
                            books.sort(key=lambda book: book.year)
                            print("Books sorted by year.")
            case 2:
                while True:
                    print("\n===== USER MANAGEMENT =====")
                    print("1. Add user")
                    print("2. Update User")
                    print("3. Deactivate user")
                    print("4. Search user")
                    print("5. View users")
                    print("6. User loan history")
                    print("0. Back")
                    submenu_choice = read_number_in_range("Choice: ", 0, 6)

                    match submenu_choice:
                        case 0:
                            break
                        case 1:
                            add_user(users)
                        case 2:
                            edit_user(users)
                        case 3:
                            deactivate_user(users)
                        case 4:
                            search_users(users)
                        case 5:
                            list_users(users, active_only=True)
                        case 6:
                            user_id = read_positive_id("User ID: ")
                            show_loan_history(loans, user_id)
            case 3:
                while True:
                    print("\n===== LOAN MANAGEMENT =====")
                    print("1. Create loan")
                    print("2. Return Book")
                    print("3. View active loans")
                    print("4. View overdue loans")
                    print("0. Back")
                    submenu_choice = read_number_in_range("Choice: ", 0, 4)

                    match submenu_choice:
                        case 0:
                            break
                        case 1:
                            create_loan(books, users, loans)
                        case 2:
                            return_loan(books, loans)
                        case 3:
                            list_active_loans(loans)
                        case 4:
                            list_overdue_loans(loans)
            case 4:
                show_statistics(books, users, loans)
                input("\nPress enter to Continue...")
            case 5:
                if save_data(books, users, loans):
                    print("Data saved successfully.")
                else:
                    print("Error while saving data.")
            case 0:
                return


def main():
    try:
        books = load_archive(BOOKS_PATH, Book, (int, str, str, str, int, str, int, int, int, int))
        users = load_archive(USERS_PATH, User, (int, str, str, str, str, int, int, int))
        loans = load_archive(LOANS_PATH, Loan, (int, int, int, str, str, str, int))
    except (OSError, ValueError) as error:
        print(f"Error while loading data: {error}", file=sys.stderr)
        return 1

    print("Library management system started.")
    try:
        show_menu(books, users, loans)
    except EOFError:
        print("\nInput closed.", file=sys.stderr)
        return 1

    return 0 if save_data(books, users, loans) else 1


if __name__ == "__main__":
    sys.exit(main())
