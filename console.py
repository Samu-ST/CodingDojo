import logging
import re
from datetime import date, timedelta

from models import Book, Loan, User
from persistence import save_data


logger = logging.getLogger(__name__)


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


def update_fields(record, fields):
    """Collect every answer before applying edits, so interrupted input changes nothing."""
    changes = {name: read_field(prompt) for name, prompt in fields}
    for name, value in changes.items():
        if value.strip():
            setattr(record, name, value)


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

    update_fields(book, (
        ("title", "New title (blank to keep current): "),
        ("author", "New author (blank to keep current): "),
        ("category", "New category (blank to keep current): "),
        ("isbn", "New ISBN (blank to keep current): "),
    ))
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

    update_fields(user, (
        ("first_name", "New first name (blank to keep current): "),
        ("last_name", "New last name (blank to keep current): "),
        ("phone", "New phone (blank to keep current): "),
        ("email", "New email (blank to keep current): "),
    ))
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
    """Check current eligibility; historical loan totals do not determine the user limit."""
    book_id = read_positive_id("Book ID: ")
    user_id = read_positive_id("User ID: ")
    book = find_by_id(books, book_id)
    user = find_by_id(users, user_id)
    if book is None or user is None:
        logger.info("loan_rejected reason=unknown_record")
        print("Book or user not found.")
        return
    if not book.is_active or not user.is_active:
        logger.info("loan_rejected reason=inactive_record")
        print("Book and user must be active.")
        return
    if book.available_copies <= 0:
        logger.info("loan_rejected reason=unavailable")
        print("No available copies.")
        return
    if sum(loan.user_id == user_id and bool(loan.is_active) for loan in loans) >= user.max_loans:
        logger.info("loan_rejected reason=loan_limit")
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
    logger.info("loan_created")
    print(f"Loan created with ID {loan.id}. Due date: {loan.due_date}")


def return_loan(books, loans):
    """Close an open loan once, even if its book or user was later deactivated."""
    loan_id = read_positive_id("Loan ID to close: ")
    loan = find_by_id(loans, loan_id)
    if loan is None:
        logger.info("return_rejected reason=unknown_loan")
        print(f"Loan {loan_id} not found.")
        return
    if not loan.is_active:
        logger.info("return_rejected reason=already_closed")
        print(f"Loan {loan_id} is already closed.")
        return
    book = find_by_id(books, loan.book_id)
    if book is None:
        logger.info("return_rejected reason=unknown_book")
        print(f"Book {loan.book_id} not found.")
        return
    if book.available_copies >= book.total_copies:
        logger.info("return_rejected reason=invalid_availability")
        print("Invalid book availability; return cancelled.")
        return

    book.available_copies += 1
    loan.return_date = date.today().isoformat()
    loan.is_active = 0
    # Historical totals count loans created, not currently open loans.
    logger.info("loan_returned")
    print(f"Loan closed on {loan.return_date}.")


def list_active_loans(loans):
    active_loans = [loan for loan in loans if loan.is_active]
    for loan in active_loans:
        print(f"[{loan.id}] User {loan.user_id} | Book {loan.book_id} | {loan.loan_date} -> {loan.due_date}")

    if not active_loans:
        print("No active loan.")


def is_overdue(loan, today):
    """Canonical ISO dates compare chronologically; a loan due today is not overdue."""
    return bool(loan.is_active) and loan.due_date < today


def list_overdue_loans(loans):
    today = date.today().isoformat()
    overdue_loans = [loan for loan in loans if is_overdue(loan, today)]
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


def show_statistics(books, users, loans):
    active_books = [book for book in books if book.is_active]
    active_users = [user for user in users if user.is_active]
    active_loans = [loan for loan in loans if loan.is_active]
    today = date.today().isoformat()
    overdue = sum(is_overdue(loan, today) for loan in loans)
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


def run_menu(title, actions, exit_label="Back"):
    while True:
        print(f"\n===== {title} =====")
        for number, (label, _) in enumerate(actions, start=1):
            print(f"{number}. {label}")
        print(f"0. {exit_label}")
        choice = read_number_in_range("Choice: ", 0, len(actions))
        if choice == 0:
            return
        actions[choice - 1][1]()


def sort_books(books, field):
    books.sort(key=lambda book: getattr(book, field))
    print(f"Books sorted by {field}.")


def show_book_menu(books):
    run_menu("BOOK MANAGEMENT", (
        ("Add book", lambda: add_book(books)),
        ("Update Book", lambda: edit_book(books)),
        ("Deactivate book", lambda: deactivate_book(books)),
        ("Search book", lambda: search_books(books)),
        ("View Books", lambda: list_books(books, active_only=True)),
        ("Sort by title", lambda: sort_books(books, "title")),
        ("Sort by author", lambda: sort_books(books, "author")),
        ("Sort by year", lambda: sort_books(books, "year")),
    ))


def show_user_menu(users, loans):
    run_menu("USER MANAGEMENT", (
        ("Add user", lambda: add_user(users)),
        ("Update User", lambda: edit_user(users)),
        ("Deactivate user", lambda: deactivate_user(users)),
        ("Search user", lambda: search_users(users)),
        ("View users", lambda: list_users(users, active_only=True)),
        ("User loan history", lambda: show_loan_history(loans, read_positive_id("User ID: "))),
    ))


def show_loan_menu(books, users, loans):
    run_menu("LOAN MANAGEMENT", (
        ("Create loan", lambda: create_loan(books, users, loans)),
        ("Return Book", lambda: return_loan(books, loans)),
        ("View active loans", lambda: list_active_loans(loans)),
        ("View overdue loans", lambda: list_overdue_loans(loans)),
    ))


def statistics_with_pause(books, users, loans):
    show_statistics(books, users, loans)
    input("\nPress enter to Continue...")


def save_with_notification(books, users, loans):
    if save_data(books, users, loans):
        print("Data saved successfully.")
    else:
        print("Error while saving data.")


def show_menu(books, users, loans):
    run_menu("LIBRARY", (
        ("Book management", lambda: show_book_menu(books)),
        ("User management", lambda: show_user_menu(users, loans)),
        ("Loan management", lambda: show_loan_menu(books, users, loans)),
        ("Statistics", lambda: statistics_with_pause(books, users, loans)),
        ("Save Data", lambda: save_with_notification(books, users, loans)),
    ), exit_label="Exit")
