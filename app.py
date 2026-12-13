import os
import sqlite3
import unicodedata
from datetime import datetime

from flask import Flask, abort, g, redirect, render_template, request, url_for

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "tasks.db")

MAX_TITLE_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 500
SQLITE_MAX_INT = 2 ** 63 - 1  # بزرگ‌ترین عدد صحیحی که SQLite می‌پذیرد

app = Flask(__name__)


SCHEMA = """
    CREATE TABLE IF NOT EXISTS tasks (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT NOT NULL,
        description TEXT,
        status      TEXT NOT NULL DEFAULT 'todo',
        created_at  TEXT NOT NULL
    )
"""


def get_db():
    """اتصال دیتابیس را برای همین درخواست می‌دهد و در صورت نبودن جدول، آن را می‌سازد.
    دیتابیس فقط هنگام اولین استفاده واقعی ساخته می‌شود، نه هنگام import کردن ماژول."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config.get("DATABASE", DATABASE))
        g.db.row_factory = sqlite3.Row
        g.db.execute(SCHEMA)
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """ساخت صریح جدول (برای آزمون‌ها و راه‌اندازی دستی)."""
    db = sqlite3.connect(app.config.get("DATABASE", DATABASE))
    db.execute(SCHEMA)
    db.commit()
    db.close()


def add_task(title, description):
    db = get_db()
    db.execute(
        "INSERT INTO tasks (title, description, status, created_at) VALUES (?, ?, 'todo', ?)",
        (title, description, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    db.commit()


def get_tasks():
    return get_db().execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()


def get_task(task_id):
    """وظیفه را برمی‌گرداند؛ اگر وجود نداشت، خطای ۴۰۴ می‌دهد."""
    if task_id > SQLITE_MAX_INT:  # شناسه‌ای که اصلاً در دیتابیس جا نمی‌شود
        abort(404)
    task = get_db().execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if task is None:
        abort(404)
    return task


def update_task(task_id, title, description):
    db = get_db()
    db.execute(
        "UPDATE tasks SET title = ?, description = ? WHERE id = ?",
        (title, description, task_id),
    )
    db.commit()


def toggle_task(task_id):
    task = get_task(task_id)
    new_status = "done" if task["status"] == "todo" else "todo"
    db = get_db()
    db.execute("UPDATE tasks SET status = ? WHERE id = ?", (new_status, task_id))
    db.commit()


def delete_task(task_id):
    get_task(task_id)  # اگر وجود نداشت، ۴۰۴
    db = get_db()
    db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    db.commit()


def has_visible_text(text):
    """آیا متن دست‌کم یک نویسه قابل مشاهده دارد؟
    فاصله‌ها و نویسه‌های نامرئی (مثل نیم‌فاصله و فاصله صفرعرض) به‌تنهایی کافی نیستند."""
    return any(
        not ch.isspace() and unicodedata.category(ch) not in ("Cc", "Cf")
        for ch in text
    )


def has_control_chars(text, allowed=""):
    """آیا متن نویسه کنترلی (مثل NUL) دارد؟ نویسه‌های مجاز در allowed استثنا هستند."""
    return any(unicodedata.category(ch) == "Cc" and ch not in allowed for ch in text)


def validate_task(title, description):
    """عنوان و توضیحات را بررسی می‌کند و فهرست خطاها را برمی‌گرداند."""
    errors = []
    if not title:
        errors.append("عنوان وظیفه نمی‌تواند خالی باشد.")
    else:
        if not has_visible_text(title):
            errors.append("عنوان باید حداقل یک نویسه قابل مشاهده داشته باشد.")
        if has_control_chars(title):
            errors.append("عنوان نباید شامل نویسه‌های کنترلی (مانند خط جدید) باشد.")
        if len(title) > MAX_TITLE_LENGTH:
            errors.append(f"عنوان نباید بیشتر از {MAX_TITLE_LENGTH} کاراکتر باشد.")
    if len(description) > MAX_DESCRIPTION_LENGTH:
        errors.append(f"توضیحات نباید بیشتر از {MAX_DESCRIPTION_LENGTH} کاراکتر باشد.")
    if has_control_chars(description, allowed="\n\r\t"):
        errors.append("توضیحات نباید شامل نویسه‌های کنترلی نامعتبر باشد.")
    return errors


@app.route("/", methods=["GET", "POST"])
def index():
    errors = []
    title, description = "", ""

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        errors = validate_task(title, description)
        if not errors:
            add_task(title, description)
            return redirect(url_for("index"))

    return render_template(
        "index.html",
        tasks=get_tasks(),
        errors=errors,
        title=title,
        description=description,
        max_title=MAX_TITLE_LENGTH,
        max_description=MAX_DESCRIPTION_LENGTH,
    )


@app.route("/edit/<int:task_id>", methods=["GET", "POST"])
def edit(task_id):
    task = get_task(task_id)
    errors = []
    title, description = task["title"], task["description"] or ""

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        errors = validate_task(title, description)
        if not errors:
            update_task(task_id, title, description)
            return redirect(url_for("index"))

    return render_template(
        "edit.html",
        task=task,
        errors=errors,
        title=title,
        description=description,
        max_title=MAX_TITLE_LENGTH,
    )


@app.route("/toggle/<int:task_id>", methods=["POST"])
def toggle(task_id):
    toggle_task(task_id)
    return redirect(url_for("index"))


@app.route("/delete/<int:task_id>", methods=["POST"])
def delete(task_id):
    delete_task(task_id)
    return redirect(url_for("index"))


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return render_template("405.html"), 405


if __name__ == "__main__":
    # حالت debug فقط با تنظیم صریح FLASK_DEBUG=1 روشن می‌شود (امنیت)
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
