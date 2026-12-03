import contextlib
from copy import deepcopy
from dataclasses import astuple, fields
from datetime import date
import io
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import console as app
import main as entry
import persistence as storage


ROOT = Path(__file__).resolve().parent


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.books = [app.Book(id=1, title="Example", total_copies=2, available_copies=2, is_active=1)]
        self.users = [app.User(id=1, first_name="Reader", max_loans=2, is_active=1)]
        self.loans = []

    def interact(self, function, *args, answers=()):
        with patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(io.StringIO()) as output:
            result = function(*args)
        return result, output.getvalue()

    def test_submenu_limits_include_back_and_last_option(self):
        for maximum in (4, 6, 8):
            for value in (0, maximum):
                with self.subTest(maximum=maximum, value=value):
                    result, _ = self.interact(app.read_number_in_range, "", 0, maximum, answers=[str(value)])
                    self.assertEqual(value, result)

    def test_submenus_return_to_main_menu(self):
        for section in (1, 2, 3):
            with self.subTest(section=section):
                self.interact(app.show_menu, [], [], [], answers=[str(section), "0", "0"])

    def test_last_book_and_user_options_are_reachable(self):
        self.books.append(app.Book(id=2, year=1990))
        self.books[0].year = 2020
        self.interact(app.show_menu, self.books, [], [], answers=["1", "8", "0", "0"])
        self.assertEqual([2, 1], [book.id for book in self.books])
        _, output = self.interact(app.show_menu, [], [], [], answers=["2", "6", "1", "0", "0"])
        self.assertIn("No loans", output)

    def test_invalid_menu_choices_do_not_dispatch_actions(self):
        action = unittest.mock.Mock()
        self.interact(app.run_menu, "TEST", (("Run", action),), answers=["-1", "2", "1", "0"])
        action.assert_called_once_with()

    def test_create_and_return_loan_updates_counters_once(self):
        self.interact(app.create_loan, self.books, self.users, self.loans, answers=["1", "1"])
        self.assertEqual((1, 1, 1), (self.books[0].available_copies, self.books[0].total_loans, self.users[0].total_loans))
        loan = self.loans[0]
        self.assertEqual(14, (date.fromisoformat(loan.due_date) - date.fromisoformat(loan.loan_date)).days)
        self.assertEqual("", loan.return_date)
        self.interact(app.return_loan, self.books, self.loans, answers=["1"])
        closed = deepcopy((self.books, self.loans))
        self.interact(app.return_loan, self.books, self.loans, answers=["1"])
        self.assertEqual(closed, (self.books, self.loans))
        self.assertEqual(2, self.books[0].available_copies)
        self.assertEqual(0, loan.is_active)
        self.assertEqual(date.today().isoformat(), loan.return_date)

    def test_unknown_loan_does_not_change_state(self):
        before = deepcopy(self.books)
        self.interact(app.return_loan, self.books, self.loans, answers=["99"])
        self.assertEqual(before, self.books)

    def test_overdue_menu_excludes_due_today_future_and_closed_loans(self):
        today = date.today().isoformat()
        loans = [
            app.Loan(id=1, due_date="2000-01-01", is_active=1),
            app.Loan(id=2, due_date=today, is_active=1),
            app.Loan(id=3, due_date="9999-12-31", is_active=1),
            app.Loan(id=4, due_date="2000-01-01", is_active=0),
        ]
        _, output = self.interact(app.show_menu, [], [], loans, answers=["3", "4", "0", "0"])
        self.assertIn("[1]", output)
        for excluded in (2, 3, 4):
            self.assertNotIn(f"[{excluded}]", output)

    def test_overdue_menu_reports_empty_results(self):
        _, output = self.interact(app.show_menu, [], [], [], answers=["3", "4", "0", "0"])
        self.assertIn("No overdue loan.", output)

    def test_invalid_loan_requests_do_not_mutate_any_collection(self):
        for condition in ("unknown_book", "unknown_user", "inactive_book", "inactive_user", "unavailable", "limit"):
            with self.subTest(condition=condition):
                books, users, loans = deepcopy((self.books, self.users, self.loans))
                answers = ["1", "1"]
                if condition == "unknown_book":
                    answers[0] = "99"
                elif condition == "unknown_user":
                    answers[1] = "99"
                elif condition == "inactive_book":
                    books[0].is_active = 0
                elif condition == "inactive_user":
                    users[0].is_active = 0
                elif condition == "unavailable":
                    books[0].available_copies = 0
                else:
                    loans.extend(app.Loan(user_id=1, is_active=1) for _ in range(2))
                before = deepcopy((books, users, loans))
                self.interact(app.create_loan, books, users, loans, answers=answers)
                self.assertEqual(before, (books, users, loans))

    def test_input_validation_reprompts_without_partial_additions(self):
        self.interact(
            app.add_book, self.books,
            answers=[" ", "Title", "Author", "", "0", "10000", "2020", "", "0", "2"],
        )
        self.assertEqual(2, len(self.books))
        self.assertEqual((2020, 2), (self.books[-1].year, self.books[-1].total_copies))
        value, _ = self.interact(app.read_positive_id, "", answers=["bad", "-1", "0", " 2 "])
        self.assertEqual(2, value)
        value, _ = self.interact(app.read_field, "", answers=["bad|field", "line\nbreak", "ok"])
        self.assertEqual("ok", value)

    def test_interrupted_edit_preserves_the_original_record(self):
        original = deepcopy(self.books)
        with patch("builtins.input", side_effect=["1", "New title", EOFError()]):
            with self.assertRaises(EOFError):
                app.edit_book(self.books)
        self.assertEqual(original, self.books)

    def test_user_edit_keeps_blank_fields_and_is_not_partial_on_eof(self):
        self.interact(app.edit_user, self.users, answers=["1", "   ", "Last", "", ""])
        self.assertEqual(("Reader", "Last"), (self.users[0].first_name, self.users[0].last_name))
        before = deepcopy(self.users)
        with patch("builtins.input", side_effect=["1", "Changed", EOFError()]):
            with self.assertRaises(EOFError):
                app.edit_user(self.users)
        self.assertEqual(before, self.users)

    def test_return_of_deactivated_book_is_allowed(self):
        self.interact(app.create_loan, self.books, self.users, self.loans, answers=["1", "1"])
        self.books[0].is_active = 0
        self.interact(app.return_loan, self.books, self.loans, answers=["1"])
        self.assertEqual(2, self.books[0].available_copies)

    def test_missing_archive_is_empty_but_other_read_errors_are_not_hidden(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "missing.txt"
            self.assertEqual([], storage.load_archive(path, app.Loan, (int,) * 7))
            with patch.object(Path, "open", side_effect=PermissionError("denied")):
                with self.assertRaises(PermissionError):
                    storage.load_archive(path, app.Loan, (int,) * 7)

    def test_malformed_archive_aborts_before_any_save(self):
        for content in (b"bad|line\n", b"\xff\n"):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as root:
                with contextlib.chdir(root):
                    Path("data").mkdir()
                    Path("data/books.txt").write_bytes(content)
                    with patch.object(entry, "save_data") as save, contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(1, entry.main())
                    save.assert_not_called()
                    self.assertEqual(content, Path("data/books.txt").read_bytes())

    def test_failed_save_rolls_back_changes_in_all_tables(self):
        with tempfile.TemporaryDirectory() as root, contextlib.chdir(root):
            self.assertTrue(storage.save_data(self.books, self.users, self.loans))
            original = deepcopy((self.books, self.users, self.loans))
            with contextlib.closing(sqlite3.connect(storage.DATABASE_PATH)) as connection, connection:
                connection.execute(
                    "CREATE TRIGGER reject_users BEFORE INSERT ON users "
                    "BEGIN SELECT RAISE(ABORT, 'simulated failure'); END"
                )
            self.books[0].title = "Changed"
            self.users[0].first_name = "Changed"
            self.loans.append(app.Loan(id=1))
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertFalse(storage.save_data(self.books, self.users, self.loans))
            self.assertEqual(original, storage.load_data())

    def test_sql_parameters_preserve_special_text_without_executing_it(self):
        with tempfile.TemporaryDirectory() as root, contextlib.chdir(root):
            self.books[0].title = "O'Brien | \u00e8 ; DROP TABLE users; --"
            self.assertTrue(storage.save_data(self.books, self.users, self.loans))
            self.assertEqual((self.books, self.users, self.loans), storage.load_data())

    def test_operational_logs_do_not_contain_record_content_or_ids(self):
        self.books[0].title = "Private Book Title"
        self.users[0].email = "private@example.invalid"
        with self.assertLogs("console", level="INFO") as events:
            self.interact(app.create_loan, self.books, self.users, self.loans, answers=["1", "1"])
            self.interact(app.return_loan, self.books, self.loans, answers=["1"])
        self.assertIn("loan_created", events.output[0])
        self.assertIn("loan_returned", events.output[1])
        for event in events.output:
            self.assertNotIn("Private", event)
            self.assertNotIn("@", event)
            self.assertNotIn("id=", event)

    def test_failed_save_logs_type_without_exception_content(self):
        with patch.object(Path, "mkdir", side_effect=PermissionError("private@example.invalid")):
            with self.assertLogs("persistence", level="ERROR") as events:
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertFalse(storage.save_data([], [], []))
        self.assertIn("PermissionError", events.output[0])
        self.assertNotIn("private@", events.output[0])

    def test_cli_round_trip_leaves_original_archives_untouched(self):
        names = ("books.txt", "users.txt", "loans.txt")
        original = {name: (ROOT / "data" / name).read_bytes() for name in names}
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "data"
            data.mkdir()
            for name in names:
                shutil.copyfile(ROOT / "data" / name, data / name)
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "main.py")], input="1\n0\n2\n0\n3\n0\n5\n0\n",
                text=True, capture_output=True, cwd=directory, timeout=5,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("", result.stderr)
            self.assertIn("Data saved", result.stdout)
            self.assertTrue((data / "library.sqlite3").is_file())
            with contextlib.chdir(directory):
                actual = storage.load_data()
            expected = tuple(
                storage.load_archive(ROOT / path, record_type, tuple(field.type for field in fields(record_type)))
                for _, record_type, path in storage.TABLES
            )
            self.assertEqual(expected, actual)
            for name in names:
                self.assertEqual(original[name], (data / name).read_bytes())
        self.assertEqual(original, {name: (ROOT / "data" / name).read_bytes() for name in names})


class SQLitePersistenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.working_directory = contextlib.chdir(self.directory.name)
        self.working_directory.__enter__()
        self.addCleanup(self.working_directory.__exit__, None, None, None)
        self.collections = (
            [
                app.Book(7, "Title", "Author", "", 2000, "0000123", 5, 3, 10, 0),
                app.Book(2, "Other " + "x" * 550, "", "Category", 1999, "", 2, 1, 4, 1),
            ],
            [app.User(3, "First", "Last", "00123456789", "", 5, 20, 0)],
            [
                app.Loan(9, 3, 7, "2000-01-01", "2000-01-15", "", 1),
                app.Loan(1, 3, 7, "1999-01-01", "1999-01-15", "1999-01-10", 0),
            ],
        )

    def write_legacy_archives(self):
        storage.DATA_DIR.mkdir()
        for (_, _, path), records in zip(storage.TABLES, self.collections):
            path.write_text("".join("|".join(map(str, astuple(record))) + "\n" for record in records), encoding="utf-8")
        return {path: path.read_bytes() for _, _, path in storage.TABLES}

    def assert_uninitialized(self):
        with contextlib.closing(sqlite3.connect(storage.DATABASE_PATH)) as connection:
            self.assertEqual(0, connection.execute("PRAGMA user_version").fetchone()[0])
            self.assertEqual([], connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())

    def test_first_load_imports_all_fields_and_preserves_legacy_files(self):
        originals = self.write_legacy_archives()
        self.assertEqual(self.collections, storage.load_data())
        self.assertEqual(originals, {path: path.read_bytes() for path in originals})
        with contextlib.closing(sqlite3.connect(storage.DATABASE_PATH)) as connection:
            self.assertEqual(1, connection.execute("PRAGMA user_version").fetchone()[0])

    def test_initialized_database_never_reimports_legacy_archives(self):
        self.write_legacy_archives()
        self.assertEqual(self.collections, storage.load_data())
        for _, _, path in storage.TABLES:
            path.write_text("not|a|valid|archive\n", encoding="utf-8")
        with patch.object(storage, "load_archive", side_effect=AssertionError("unexpected legacy read")):
            self.assertEqual(self.collections, storage.load_data())
            self.assertTrue(storage.save_data(*self.collections))
            self.assertEqual(self.collections, storage.load_data())

    def test_empty_initialized_database_does_not_reimport_populated_archives(self):
        originals = self.write_legacy_archives()
        storage.load_data()
        self.assertTrue(storage.save_data([], [], []))
        self.assertEqual(([], [], []), storage.load_data())
        self.assertEqual(originals, {path: path.read_bytes() for path in originals})

    def test_fresh_directory_initializes_empty_collections_once(self):
        self.assertEqual(([], [], []), storage.load_data())
        storage.BOOKS_PATH.write_text("bad|archive\n", encoding="utf-8")
        self.assertEqual(([], [], []), storage.load_data())
        self.assertTrue(storage.save_data([], [], []))

    def test_missing_individual_legacy_file_imports_an_empty_collection(self):
        self.write_legacy_archives()
        storage.USERS_PATH.unlink()
        books, _, loans = self.collections
        self.assertEqual((books, [], loans), storage.load_data())

    def test_invalid_legacy_archive_rolls_back_and_can_be_retried(self):
        for _, _, path in storage.TABLES:
            with self.subTest(path=path):
                originals = self.write_legacy_archives()
                path.write_text("bad|archive\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    storage.load_data()
                self.assert_uninitialized()
                for original_path, contents in originals.items():
                    if original_path != path:
                        self.assertEqual(contents, original_path.read_bytes())
                path.write_bytes(originals[path])
                self.assertEqual(self.collections, storage.load_data())
                for child in storage.DATA_DIR.iterdir():
                    child.unlink()
                storage.DATA_DIR.rmdir()

    def test_failure_after_import_preparation_rolls_back_schema_rows_and_marker(self):
        originals = self.write_legacy_archives()
        initialize = storage._initialize_database

        def fail(connection):
            initialize(connection)
            raise sqlite3.OperationalError("simulated initialization failure")

        with patch.object(storage, "_initialize_database", side_effect=fail):
            with self.assertRaises(sqlite3.OperationalError):
                storage.load_data()
        self.assert_uninitialized()
        self.assertEqual(originals, {path: path.read_bytes() for path in originals})
        self.assertEqual(self.collections, storage.load_data())

    def test_failed_first_save_keeps_migration_retryable(self):
        originals = self.write_legacy_archives()
        books, users, loans = deepcopy(self.collections)
        books[0].id = None
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertFalse(storage.save_data(books, users, loans))
        self.assert_uninitialized()
        self.assertEqual(self.collections, storage.load_data())
        self.assertEqual(originals, {path: path.read_bytes() for path in originals})

    def test_invalid_legacy_integer_does_not_initialize_database(self):
        originals = self.write_legacy_archives()
        values = storage.USERS_PATH.read_text(encoding="utf-8").split("|")
        values[5] = "not-a-number"
        storage.USERS_PATH.write_text("|".join(values), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid numeric field"):
            storage.load_data()
        self.assert_uninitialized()
        storage.USERS_PATH.write_bytes(originals[storage.USERS_PATH])
        self.assertEqual(self.collections, storage.load_data())

    def test_round_trip_preserves_collection_order_and_duplicate_legacy_ids(self):
        originals = self.write_legacy_archives()
        storage.load_data()
        books, users, loans = deepcopy(self.collections)
        books.reverse()
        books.append(deepcopy(books[0]))
        loans.reverse()
        self.assertTrue(storage.save_data(books, users, loans))
        self.assertEqual((books, users, loans), storage.load_data())
        self.assertEqual(originals, {path: path.read_bytes() for path in originals})

    def test_corrupt_database_is_not_replaced_or_reimported(self):
        originals = self.write_legacy_archives()
        storage.DATABASE_PATH.write_bytes(b"not a sqlite database")
        with self.assertRaises(sqlite3.DatabaseError):
            storage.load_data()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertFalse(storage.save_data(*self.collections))
        self.assertEqual(b"not a sqlite database", storage.DATABASE_PATH.read_bytes())
        self.assertEqual(originals, {path: path.read_bytes() for path in originals})

    def test_unsupported_schema_version_is_reported_without_changes(self):
        storage.load_data()
        with contextlib.closing(sqlite3.connect(storage.DATABASE_PATH)) as connection, connection:
            connection.execute("PRAGMA user_version = 2")
        with self.assertRaisesRegex(ValueError, "Unsupported database schema version"):
            storage.load_data()
        with contextlib.closing(sqlite3.connect(storage.DATABASE_PATH)) as connection:
            self.assertEqual(2, connection.execute("PRAGMA user_version").fetchone()[0])

    def test_database_open_error_is_reported_without_saving(self):
        with patch.object(storage.sqlite3, "connect", side_effect=sqlite3.OperationalError("cannot open")):
            with patch.object(entry, "save_data") as save, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(1, entry.main())
        save.assert_not_called()

    def test_cli_explicit_save_and_exit_keep_their_persistence_boundaries(self):
        add_saved = "1\n1\nSaved\nAuthor\nCategory\n2020\n000001\n2\n0\n5\n"
        add_unsaved = "1\n1\nUnsaved\nAuthor\nCategory\n2021\n000002\n3\n"
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "main.py")], input=add_saved + add_unsaved,
            text=True, capture_output=True, timeout=5,
        )
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn("Input closed.", result.stderr)
        self.assertIn("Data saved successfully.", result.stdout)
        books, users, loans = storage.load_data()
        self.assertEqual(["Saved"], [book.title for book in books])
        self.assertEqual(([], []), (users, loans))
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "main.py")],
            input="2\n1\nFirst\nLast\n00123456789\nmail@example.invalid\n2\n0\n0\n",
            text=True, capture_output=True, timeout=5,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stderr)
        books, users, loans = storage.load_data()
        self.assertEqual(["Saved"], [book.title for book in books])
        self.assertEqual(["First"], [user.first_name for user in users])
        self.assertEqual([], loans)
        self.assertFalse(any(path.exists() for _, _, path in storage.TABLES))


if __name__ == "__main__":
    unittest.main()
