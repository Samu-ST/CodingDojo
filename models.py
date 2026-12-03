"""Records retain archive field order; inactive records keep their identity and history."""

from dataclasses import dataclass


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
