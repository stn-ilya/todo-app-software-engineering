"""
آزمون‌های فاز سوم: درخواست تغییر CR-1 (اولویت وظایف) و مهاجرت دیتابیس.

شناسه‌ها:
  CR-TC-01 و CR-TC-02  دو مورد آزمون الزامی قابلیت جدید
  CR-TC-03 تا CR-TC-08  آزمون‌های تکمیلی اولویت
  MG-01 تا MG-05       آزمون‌های سازگاری با داده‌های نسخه قبلی (مهاجرت)
"""
import os
import sqlite3
import tempfile
import unittest

import app as todo

# طرح جدول نسخه ۱٫۰٫۰ (بدون ستون priority)
OLD_SCHEMA = """
    CREATE TABLE tasks (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT NOT NULL,
        description TEXT,
        status      TEXT NOT NULL DEFAULT 'todo',
        created_at  TEXT NOT NULL
    )
"""
OLD_ROWS = [
    (1, "خرید نان", "از نانوایی محله", "todo", "2026-11-01 09:00:00"),
    (2, "ارسال گزارش", "", "done", "2026-11-02 10:30:00"),
    (3, "می\u200cخواهم کتاب بخرم", "خط اول\nخط دوم", "todo", "2026-11-03 18:45:10"),
]


class BaseCase(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        todo.app.config["DATABASE"] = self.path
        todo.app.config["TESTING"] = True
        self.client = todo.app.test_client()

    def tearDown(self):
        os.remove(self.path)

    def rows(self):
        db = sqlite3.connect(self.path)
        data = db.execute(
            "SELECT id, title, description, status, created_at, priority FROM tasks ORDER BY id"
        ).fetchall()
        db.close()
        return data

    def html(self, path="/"):
        return self.client.get(path).get_data(as_text=True)


class MigrationTests(BaseCase):
    """بررسی سازگاری با داده‌های نسخه قبلی (v1.0.0)."""

    def make_old_db(self):
        db = sqlite3.connect(self.path)
        db.execute(OLD_SCHEMA)
        db.executemany(
            "INSERT INTO tasks (id, title, description, status, created_at) VALUES (?,?,?,?,?)",
            OLD_ROWS,
        )
        db.commit()
        db.close()

    def columns(self):
        db = sqlite3.connect(self.path)
        cols = [r[1] for r in db.execute("PRAGMA table_info(tasks)")]
        db.close()
        return cols

    def test_mg01_old_tasks_preserved_and_default_medium(self):
        """MG-01 | دیتابیس نسخه قبلی | پس از ارتقا وظایف حفظ و اولویتشان Medium است"""
        self.make_old_db()
        self.assertNotIn("priority", self.columns())
        # اولین استفاده از برنامه، مهاجرت را اجرا می‌کند
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertIn("priority", self.columns())
        rows = self.rows()
        self.assertEqual([r[:5] for r in rows], OLD_ROWS)  # هیچ داده‌ای تغییر نکرده
        self.assertEqual({r[5] for r in rows}, {"Medium"})

    def test_mg02_migration_is_idempotent(self):
        """MG-02 | اجرای مکرر مهاجرت | ستون تکراری ساخته نمی‌شود و داده‌ها سالم می‌مانند"""
        self.make_old_db()
        todo.init_db()
        todo.init_db()
        self.client.get("/")
        self.assertEqual(self.columns().count("priority"), 1)
        self.assertEqual([r[:5] for r in self.rows()], OLD_ROWS)

    def test_mg03_new_database_has_priority_column(self):
        """MG-03 | دیتابیس تازه | ستون priority با مقدار پیش‌فرض Medium ساخته می‌شود"""
        todo.init_db()
        self.assertIn("priority", self.columns())
        db = sqlite3.connect(self.path)
        db.execute(
            "INSERT INTO tasks (title, description, status, created_at) VALUES ('x','','todo','t')"
        )
        db.commit()
        db.close()
        self.assertEqual(self.rows()[0][5], "Medium")

    def test_mg04_old_tasks_still_work_after_upgrade(self):
        """MG-04 | پس از ارتقا | وظیفه جدید با شناسه بعدی ثبت و وظیفه قدیمی ویرایش و حذف می‌شود"""
        self.make_old_db()
        self.client.post("/", data={"title": "جدید", "description": ""})
        self.assertEqual(self.rows()[-1][0], 4)
        self.client.post("/toggle/1")
        self.client.post("/edit/2", data={"title": "ارسال گزارش نهایی", "description": ""})
        self.client.post("/delete/3")
        rows = {r[0]: r for r in self.rows()}
        self.assertEqual(rows[1][3], "done")
        self.assertEqual(rows[2][1], "ارسال گزارش نهایی")
        self.assertNotIn(3, rows)
        self.assertEqual(rows[2][5], "Medium")  # ویرایش بدون اولویت، اولویت را تغییر نمی‌دهد

    def test_mg05_empty_old_database_migrates_successfully(self):
        """MG-05 | مهاجرت دیتابیس قدیمی بدون رکورد"""
        db = sqlite3.connect(self.path)
        db.execute(OLD_SCHEMA)
        db.commit()
        db.close()

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("priority", self.columns())
        self.assertEqual(self.rows(), [])

class PriorityTests(BaseCase):
    """آزمون قابلیت جدید: اولویت وظایف."""

    def setUp(self):
        super().setUp()
        todo.init_db()

    def add(self, title="وظیفه", description="", **extra):
        data = {"title": title, "description": description}
        data.update(extra)
        return self.client.post("/", data=data)

    def test_cr_tc01_default_priority_is_medium(self):
        """CR-TC-01 | ثبت وظیفه بدون تغییر اولویت پیش‌فرض | مقدار Medium اختصاص و ذخیره می‌شود"""
        # در فرم ثبت، گزینه Medium به‌صورت پیش‌فرض انتخاب شده است
        self.assertIn('<option value="Medium" selected>', self.html("/"))
        # ثبت با مقدار پیش‌فرض فرم، بدون تغییر آن
        r = self.add("با مقدار پیش‌فرض فرم", priority="Medium")
        self.assertEqual(r.status_code, 302)
        # ثبت بدون ارسال فیلد اولویت (مثلاً درخواست نسخه قبلی)
        self.assertEqual(self.add("بدون فیلد اولویت").status_code, 302)
        # در پایگاه داده ذخیره شده است
        self.assertEqual([r[5] for r in self.rows()], ["Medium", "Medium"])
        # در فهرست نمایش داده می‌شود
        self.assertEqual(self.html("/").count("اولویت: متوسط (Medium)"), 2)

    def test_cr_tc02_edit_priority_medium_to_high(self):
        """CR-TC-02 | ویرایش اولویت از Medium به High | ذخیره در دیتابیس و نمایش در فهرست"""
        self.add("وظیفه نمونه")
        self.assertEqual(self.rows()[0][5], "Medium")
        r = self.client.post(
            "/edit/1", data={"title": "وظیفه نمونه", "description": "", "priority": "High"}
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.rows()[0][5], "High")  # در پایگاه داده
        page = self.html("/")
        self.assertIn('badge priority-high">اولویت: زیاد (High)</span>', page)
        self.assertNotIn("badge priority-medium", page)

    def test_cr_tc03_add_with_each_priority(self):
        """CR-TC-03 | ثبت با اولویت Low و High | هر کدام درست ذخیره و نمایش داده می‌شود"""
        self.add("کم‌اهمیت", priority="Low")
        self.add("مهم", priority="High")
        self.assertEqual([r[5] for r in self.rows()], ["Low", "High"])
        page = self.html("/")
        self.assertIn("اولویت: کم (Low)", page)
        self.assertIn("اولویت: زیاد (High)", page)

    def test_cr_tc04_invalid_priority_rejected_on_add(self):
        """CR-TC-04 | ثبت با اولویت نامعتبر | رد می‌شود و پیام خطا نمایش داده می‌شود"""
        for bad in ("Urgent", "low", "HIGH", "", "1"):
            with self.subTest(priority=bad):
                r = self.add("وظیفه", priority=bad)
                self.assertEqual(r.status_code, 200)
                self.assertIn("اولویت انتخاب‌شده نامعتبر است", r.get_data(as_text=True))
        self.assertEqual(self.rows(), [])

    def test_cr_tc05_invalid_priority_rejected_on_edit(self):
        """CR-TC-05 | ویرایش با اولویت نامعتبر | رد می‌شود و داده قبلی تغییر نمی‌کند"""
        self.add("سالم", "توضیح", priority="Low")
        r = self.client.post(
            "/edit/1", data={"title": "تغییر", "description": "x", "priority": "Urgent"}
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("اولویت انتخاب‌شده نامعتبر است", r.get_data(as_text=True))
        self.assertEqual(self.rows()[0][1:3], ("سالم", "توضیح"))
        self.assertEqual(self.rows()[0][5], "Low")

    def test_cr_tc06_edit_without_priority_keeps_priority(self):
        """CR-TC-06 | ویرایش بدون ارسال اولویت | اولویت فعلی تغییر نمی‌کند"""
        self.add("وظیفه", priority="High")
        self.client.post("/edit/1", data={"title": "عنوان جدید", "description": ""})
        self.assertEqual(self.rows()[0][1], "عنوان جدید")
        self.assertEqual(self.rows()[0][5], "High")

    def test_cr_tc07_edit_form_preselects_current_priority(self):
        """CR-TC-07 | باز کردن فرم ویرایش | اولویت فعلی وظیفه از قبل انتخاب شده است"""
        self.add("وظیفه", priority="Low")
        page = self.html("/edit/1")
        self.assertIn('<option value="Low" selected>', page)
        self.assertNotIn('<option value="Medium" selected>', page)

    def test_cr_tc08_priority_badge_class_per_level(self):
        """CR-TC-08 | نمایش فهرست | هر اولویت نشان و کلاس نمایشی مخصوص خود را دارد"""
        for p in ("Low", "Medium", "High"):
            self.add("وظیفه " + p, priority=p)
        page = self.html("/")
        for cls in ("priority-low", "priority-medium", "priority-high"):
            self.assertIn("badge " + cls, page)

    def test_cr_tc09_toggle_does_not_change_priority(self):
        """CR-TC-09 | تغییر وضعیت | اولویت وظیفه تغییر نمی‌کند"""
        self.add("وظیفه", priority="High")
        self.client.post("/toggle/1")
        self.assertEqual(self.rows()[0][3:6:2], ("done", "High"))


if __name__ == "__main__":
    unittest.main()
