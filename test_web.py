import json
import sqlite3
import tempfile
import threading
import unittest
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import persistence
import web
import catalog
from models import Book


class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        directory = Path(self.temp.name) / "data"
        patches = (
            patch.object(persistence, "DATA_DIR", directory),
            patch.object(persistence, "DATABASE_PATH", directory / "library.sqlite3"),
            patch.object(persistence, "TABLES", tuple((name, model, directory / path.name) for name, model, path in persistence.TABLES)),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.app = web.create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def token(self):
        response = self.client.get("/", follow_redirects=True)
        self.assertEqual(200, response.status_code)
        with self.client.session_transaction() as session:
            return session["csrf"]

    def post(self, url, **fields):
        fields["csrf"] = self.token()
        return self.client.post(url, data=fields, follow_redirects=True)

    def make_records(self):
        self.post("/libro/nuovo", title="Libro", author="Autore", category="Saggi", year="2020", isbn="001", total_copies="1")
        self.post("/utente/nuovo", first_name="Ada", last_name="Rossi", phone="", email="", max_loans="1")

    def test_create_return_and_persist(self):
        self.make_records()
        result = self.post("/prestito/nuovo", book_id="1", user_id="1")
        self.assertIn("Prestito registrato".encode(), result.data)
        books, users, loans = persistence.load_data()
        self.assertEqual((0, 1, 1), (books[0].available_copies, users[0].total_loans, loans[0].is_active))
        self.post("/prestito/1/rientro")
        books, _, loans = persistence.load_data()
        self.assertEqual((1, 0), (books[0].available_copies, loans[0].is_active))
        self.assertIn(b"Restituito", self.client.get("/utente/1/storico").data)
        self.post("/prestito/1/rientro")
        self.assertEqual(1, persistence.load_data()[0][0].available_copies)

    def test_eligibility_and_invalid_inputs_preserve_state(self):
        self.make_records()
        before = persistence.load_data()
        response = self.post("/prestito/nuovo", book_id="2", user_id="1")
        self.assertIn(b"non trovato", response.data)
        self.assertEqual(before, persistence.load_data())
        self.post("/libro/nuovo", title="Bad|Title", author="A", category="", year="2020", isbn="", total_copies="2")
        self.assertEqual(before, persistence.load_data())
        self.post("/prestito/nuovo", book_id="1", user_id="1")
        before = persistence.load_data()
        self.post("/prestito/nuovo", book_id="1", user_id="1")
        self.assertEqual(before, persistence.load_data())

    def test_csrf_and_host_protection(self):
        self.make_records()
        before = persistence.load_data()
        for token in ("", "incorrect", "é"):
            result = self.client.post("/libro/1/disattiva", data={"csrf": token})
            self.assertEqual(400, result.status_code)
        self.assertEqual(before, persistence.load_data())
        self.assertEqual(400, self.client.get("/", headers={"Host": "example.com"}).status_code)

    def test_edit_search_deactivate_and_escape(self):
        self.make_records()
        self.post("/libro/1/modifica", title="<script>alert(1)</script>", author="", category="", isbn="")
        page = self.client.get("/catalogo?q=script")
        self.assertIn(b"&lt;script&gt;", page.data)
        self.assertNotIn(b"<script>alert(1)</script>", page.data)
        self.post("/utente/1/modifica", first_name="", last_name="Bianchi", phone="", email="")
        self.assertIn(b"Bianchi", self.client.get("/utenti?q=Bianchi").data)
        self.post("/libro/1/disattiva")
        self.assertEqual(0, persistence.load_data()[0][0].is_active)

    def test_write_failure_rolls_back(self):
        self.make_records()
        before = persistence.load_data()
        original = persistence._write_records
        def fail(connection, collections):
            original(connection, collections)
            raise sqlite3.OperationalError("simulated failure")
        with patch.object(persistence, "_write_records", side_effect=fail):
            result = self.post("/prestito/nuovo", book_id="1", user_id="1")
        self.assertIn(b"Impossibile salvare", result.data)
        self.assertEqual(before, persistence.load_data())

    def test_overdue_filter(self):
        self.make_records()
        self.post("/prestito/nuovo", book_id="1", user_id="1")
        def overdue(books, users, loans):
            loans[0].due_date = "2000-01-01"
        persistence.update_data(overdue)
        page = self.client.get("/prestiti?filtro=scaduti")
        self.assertIn(b"Scaduto", page.data)
        self.assertIn(b"2000-01-01", page.data)

    def test_concurrent_loans_cannot_claim_the_same_copy(self):
        self.make_records()
        barrier = threading.Barrier(2)
        def reserve():
            barrier.wait(timeout=5)
            try:
                persistence.update_data(lambda books, users, loans: web.console.register_loan(books, users, loans, 1, 1))
                return "created"
            except ValueError:
                return "rejected"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: reserve(), range(2)))
        self.assertCountEqual(["created", "rejected"], results)
        books, _, loans = persistence.load_data()
        self.assertEqual((0, 1), (books[0].available_copies, len(loans)))

    def test_all_pages_render_with_empty_and_populated_data(self):
        for path in ("/prestiti", "/catalogo", "/utenti", "/statistiche", "/libro/nuovo", "/utente/nuovo"):
            self.assertEqual(200, self.client.get(path).status_code, path)
        self.make_records()
        for path in ("/catalogo?ordine=year", "/utente/1/storico", "/libro/1/modifica", "/utente/1/modifica", "/statistiche"):
            self.assertEqual(200, self.client.get(path).status_code, path)

    def test_seed_is_repeatable_and_preserves_books_users_and_loans(self):
        self.make_records()
        self.post("/prestito/nuovo", book_id="1", user_id="1")
        before = persistence.load_data()
        count = len(catalog.load_editions())
        self.assertEqual(count, catalog.import_books())
        after = persistence.load_data()
        self.assertEqual(before[0], after[0][:len(before[0])])
        self.assertEqual(before[1:], after[1:])
        self.assertEqual(len(after[0]), len({book.id for book in after[0]}))
        self.assertEqual(0, catalog.import_books())
        self.assertEqual(after, persistence.load_data())

    def test_seed_skips_existing_formatted_isbn_without_reactivating_or_overwriting(self):
        edition = next(iter(catalog.load_editions().values()))
        isbn = edition["isbn"]
        record = Book(id=99, title="Personalizzato", isbn=isbn[:3] + "-" + isbn[3:], total_copies=9)
        persistence.update_data(lambda books, users, loans: books.append(record))
        catalog.import_books()
        books, _, _ = persistence.load_data()
        self.assertEqual(record, books[0])
        self.assertEqual(100, books[1].id)
        with self.assertRaises(ValueError):
            catalog.import_books(0)
        self.assertEqual(books, persistence.load_data()[0])

    def test_catalog_renders_verified_covers_and_an_honest_fallback(self):
        self.make_records()
        catalog.import_books()
        result = self.client.get("/catalogo")
        html = result.get_data(as_text=True)
        count = len(catalog.load_editions())
        self.assertEqual(count, html.count('loading="lazy"'))
        self.assertIn('referrerpolicy="no-referrer"', html)
        self.assertIn("Edizione e copertina: Open Library", html)
        self.assertIn('class="book-cover is-missing"', html)
        self.assertIn("Copertina<br>non disponibile", html)
        self.assertIn("img-src 'self' https://covers.openlibrary.org https://archive.org https://*.archive.org;", result.headers["Content-Security-Policy"])

    def test_isbn_identity_and_cover_provider_are_validated(self):
        self.assertEqual("9780141439518", catalog.normalize_isbn("0-14-143951-3"))
        for value in ("", "001", "9780141439519", "０１４１４３９５１３"):
            self.assertIsNone(catalog.normalize_isbn(value))
        record = deepcopy(next(iter(catalog.load_editions().values())))
        record["cover_url"] = "https://example.com/image.jpg"
        path = Path(self.temp.name) / "manifest.json"
        path.write_text(json.dumps([record]), encoding="utf-8")
        with self.assertRaises(ValueError):
            catalog.load_editions(path)


if __name__ == "__main__":
    unittest.main()
