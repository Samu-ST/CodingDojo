"""Local web interface for the library."""

import hmac
import secrets
import sqlite3
from datetime import date

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.exceptions import SecurityError

import console
from catalog import load_editions, normalize_isbn
import persistence
from models import Book, User


def create_app():
    app = Flask(__name__)
    editions = load_editions()
    app.config.update(
        SECRET_KEY=secrets.token_bytes(32),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        MAX_CONTENT_LENGTH=64 * 1024,
        TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]"],
    )

    @app.before_request
    def protect_forms():
        if request.method == "POST":
            token = session.get("csrf")
            submitted = request.form.get("csrf", "")
            if not token or not submitted.isascii() or not hmac.compare_digest(token, submitted):
                abort(400, "Modulo scaduto o non valido. Ricarica la pagina e riprova.")

    @app.context_processor
    def common():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return {"csrf": session["csrf"]}

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' https://covers.openlibrary.org https://archive.org https://*.archive.org; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        response.headers["Cache-Control"] = "no-store"
        return response

    def text(name, required=False):
        value = request.form.get(name, "")
        if any(c in value for c in "|\r\n") or (required and not value.strip()):
            raise ValueError(f"Controlla il campo {name}: non può essere vuoto o contenere separatori.")
        return value

    def number(name, minimum, maximum):
        value = request.form.get(name, "").strip()
        if not value.isascii() or not value.isdecimal() or len(value) > 19:
            raise ValueError(f"Il campo {name} deve essere un numero valido.")
        result = int(value)
        if not minimum <= result <= maximum:
            raise ValueError(f"Il campo {name} deve essere tra {minimum} e {maximum}.")
        return result

    def mutate(operation, success, target):
        try:
            persistence.update_data(operation)
        except ValueError as error:
            translations = {
                "Book or user not found.": "Libro o utente non trovato.",
                "Book and user must be active.": "Libro e utente devono essere attivi.",
                "No available copies.": "Nessuna copia disponibile.",
                "User loan limit reached.": "L'utente ha raggiunto il limite di prestiti attivi.",
                "Invalid book availability; return cancelled.": "Disponibilità incoerente: restituzione annullata.",
            }
            message = str(error)
            if message.startswith("Loan ") and message.endswith(" is already closed."):
                message = "Il prestito è già stato restituito."
            elif message.startswith(("Loan ", "Book ")) and message.endswith(" not found."):
                message = "Prestito o libro non trovato."
            flash(translations.get(message, message), "error")
        except (OSError, sqlite3.Error, OverflowError):
            app.logger.exception("database_update_failed")
            flash("Impossibile salvare. I dati non sono stati modificati; verifica il database e riprova.", "error")
        else:
            flash(success, "success")
        return redirect(target, code=303)

    @app.errorhandler(400)
    def bad_request(error):
        if isinstance(error, SecurityError):
            return "Host non autorizzato.", 400
        return render_template("error.html", message=error.description), 400

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", message="Pagina o record non trovato."), 404

    @app.errorhandler(500)
    def server_error(error):
        return render_template("error.html", message="Impossibile leggere i dati. Controlla il database e riprova."), 500

    @app.get("/")
    def home():
        return redirect(url_for("section", name="prestiti"))

    @app.get("/<name>")
    def section(name):
        if name not in ("prestiti", "catalogo", "utenti", "statistiche"):
            abort(404)
        books, users, loans = persistence.load_data()
        query = request.args.get("q", "").strip().casefold()
        order = request.args.get("ordine", "title")
        if order not in ("title", "author", "year"):
            order = "title"
        visible_books = sorted(
            (b for b in books if b.is_active and any(query in x.casefold() for x in (b.title, b.author, b.category))),
            key=lambda b: getattr(b, order),
        )
        visible_users = [u for u in users if u.is_active and any(query in x.casefold() for x in (u.first_name, u.last_name, u.email))]
        today = date.today().isoformat()
        active = [loan for loan in loans if loan.is_active]
        overdue = [loan for loan in active if console.is_overdue(loan, today)]
        if name == "prestiti" and request.args.get("filtro") == "scaduti":
            active = overdue
        book_by_id = {b.id: b for b in reversed(books)}
        user_by_id = {u.id: u for u in reversed(users)}
        return render_template(
            "section.html", name=name, books=books, users=users, loans=loans,
            visible_books=visible_books, visible_users=visible_users, active=active,
            overdue=overdue, today=today, book_by_id=book_by_id, user_by_id=user_by_id,
            query=request.args.get("q", ""), order=order,
            editions=editions, normalize_isbn=normalize_isbn,
        )

    @app.route("/<kind>/nuovo", methods=["GET", "POST"])
    @app.route("/<kind>/<int:record_id>/modifica", methods=["GET", "POST"])
    def edit(kind, record_id=None):
        if kind not in ("libro", "utente"):
            abort(404)
        target = url_for("section", name="catalogo" if kind == "libro" else "utenti")
        if request.method == "POST":
            def operation(books, users, loans):
                records = books if kind == "libro" else users
                if record_id is not None:
                    record = console.find_by_id(records, record_id)
                    if record is None:
                        raise ValueError("Record non trovato.")
                    names = ("title", "author", "category", "isbn") if kind == "libro" else ("first_name", "last_name", "phone", "email")
                    values = {name: text(name) for name in names}
                    for name, value in values.items():
                        if value.strip():
                            setattr(record, name, value)
                elif kind == "libro":
                    title, author = text("title", True), text("author", True)
                    category, isbn = text("category"), text("isbn")
                    year, copies = number("year", 1, 9999), number("total_copies", 1, 1000000)
                    records.append(Book(id=console.next_record_id(records), title=title, author=author, category=category, isbn=isbn, year=year, total_copies=copies, available_copies=copies, is_active=1))
                else:
                    first, last = text("first_name", True), text("last_name", True)
                    phone, email = text("phone"), text("email")
                    limit = number("max_loans", 1, 20)
                    records.append(User(id=console.next_record_id(records), first_name=first, last_name=last, phone=phone, email=email, max_loans=limit, is_active=1))
            return mutate(operation, "Modifiche salvate.", target)
        books, users, _ = persistence.load_data()
        record = console.find_by_id(books if kind == "libro" else users, record_id) if record_id is not None else None
        if record_id is not None and record is None:
            abort(404)
        return render_template("edit.html", kind=kind, record=record, target=target)

    @app.post("/<kind>/<int:record_id>/disattiva")
    def deactivate(kind, record_id):
        if kind not in ("libro", "utente"):
            abort(404)
        def operation(books, users, loans):
            record = console.find_by_id(books if kind == "libro" else users, record_id)
            if record is None:
                raise ValueError("Record non trovato.")
            record.is_active = 0
        return mutate(operation, "Record disattivato.", url_for("section", name="catalogo" if kind == "libro" else "utenti"))

    @app.get("/utente/<int:record_id>/storico")
    def history(record_id):
        books, users, loans = persistence.load_data()
        user = console.find_by_id(users, record_id)
        if user is None:
            abort(404)
        return render_template("history.html", user=user, loans=[loan for loan in loans if loan.user_id == record_id], books={b.id: b for b in reversed(books)})

    @app.post("/prestito/nuovo")
    def create_loan():
        def operation(books, users, loans):
            console.register_loan(books, users, loans, number("book_id", 1, 9223372036854775807), number("user_id", 1, 9223372036854775807))
        return mutate(operation, "Prestito registrato. La scadenza è tra 14 giorni.", url_for("section", name="prestiti"))

    @app.post("/prestito/<int:loan_id>/rientro")
    def return_loan(loan_id):
        def operation(books, users, loans):
            console.close_loan(books, loans, loan_id)
        return mutate(operation, "Rientro registrato. La copia è di nuovo disponibile.", url_for("section", name="prestiti"))

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
