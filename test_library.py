import contextlib
from copy import deepcopy
from datetime import date
import io
from pathlib import Path
import shutil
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

    def test_failed_second_replace_restores_all_original_archives(self):
        with tempfile.TemporaryDirectory() as root, contextlib.chdir(root):
            Path("data").mkdir()
            paths = [Path("data") / name for name in ("books.txt", "users.txt", "loans.txt")]
            for path in paths:
                path.write_bytes(b"original\n")
            original_replace = storage.os.replace
            calls = 0

            def replace(source, target):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise PermissionError("simulated failure")
                return original_replace(source, target)

            with patch.object(storage.os, "replace", side_effect=replace), contextlib.redirect_stderr(io.StringIO()):
                self.assertFalse(storage.save_data(self.books, self.users, self.loans))
            self.assertEqual([b"original\n"] * 3, [path.read_bytes() for path in paths])
            self.assertEqual([], list(Path("data").glob(".library-save-*")))

    def test_invalid_output_record_does_not_truncate_existing_archives(self):
        with tempfile.TemporaryDirectory() as root, contextlib.chdir(root):
            Path("data").mkdir()
            path = Path("data/books.txt")
            path.write_bytes(b"original\n")
            self.books[0].title = "bad|title"
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertFalse(storage.save_data(self.books, self.users, self.loans))
            self.assertEqual(b"original\n", path.read_bytes())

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
                [sys.executable, str(ROOT / "main.py")], input="1\n0\n2\n0\n3\n0\n5\n0\n",
                text=True, capture_output=True, cwd=directory, timeout=5,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("", result.stderr)
            self.assertIn("Data saved", result.stdout)
            for name in names:
                self.assertEqual(original[name].splitlines(), (data / name).read_bytes().splitlines())
        self.assertEqual(original, {name: (ROOT / "data" / name).read_bytes() for name in names})


if __name__ == "__main__":
    unittest.main()
