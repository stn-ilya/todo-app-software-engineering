"""
آزمون‌های فاز دوم: ۲۴ مورد آزمون (TC-01 تا TC-24) + آزمون‌های کیفیت (QT).
شناسه هر مورد آزمون در نام و توضیح تابع آمده است و با گزارش آزمون یکی است.

تکنیک‌ها:
  EP  = Equivalence Partitioning (افراز هم‌ارزی)
  BVA = Boundary Value Analysis (تحلیل مقادیر مرزی)
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import app as todo

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HUGE_ID = 10 ** 20  # بزرگ‌تر از بیشینه عدد صحیح SQLite (2**63 - 1)


class BaseCase(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        todo.app.config["DATABASE"] = self.path
        todo.app.config["TESTING"] = True
        todo.init_db()
        self.client = todo.app.test_client()

    def tearDown(self):
        os.remove(self.path)

    # ---- کمکی‌ها ----
    def rows(self):
        db = sqlite3.connect(self.path)
        data = db.execute(
            "SELECT id, title, description, status, created_at FROM tasks ORDER BY id"
        ).fetchall()
        db.close()
        return data

    def add(self, title="وظیفه", description=""):
        return self.client.post("/", data={"title": title, "description": description})

    def html(self, path="/"):
        return self.client.get(path).get_data(as_text=True)


class CreateTaskTests(BaseCase):
    def test_tc01_add_task_with_title_and_description(self):
        """TC-01 | EP کلاس معتبر | ثبت وظیفه با عنوان و توضیحات"""
        r = self.add("خرید نان", "از نانوایی محله")
        self.assertEqual(r.status_code, 302)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1:4], ("خرید نان", "از نانوایی محله", "todo"))

    def test_tc02_add_task_title_only(self):
        """TC-02 | EP کلاس معتبر (توضیحات اختیاری) | ثبت فقط با عنوان"""
        self.assertEqual(self.add("فقط عنوان", "").status_code, 302)
        self.assertEqual(self.rows()[0][2], "")

    def test_tc03_empty_title_rejected(self):
        """TC-03 | EP کلاس نامعتبر (خالی) | عنوان خالی"""
        r = self.add("", "توضیح")
        self.assertEqual(r.status_code, 200)
        self.assertIn("نمی‌تواند خالی باشد", r.get_data(as_text=True))
        self.assertEqual(self.rows(), [])

    def test_tc04_whitespace_title_rejected(self):
        """TC-04 | EP کلاس نامعتبر (فقط فاصله) | عنوان فقط شامل فاصله و Tab"""
        r = self.add("   \t  ", "")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.rows(), [])

    def test_tc05_invisible_only_title_rejected(self):
        """TC-05 | EP کلاس نامعتبر (نویسه نامرئی) | عنوان فقط شامل نیم‌فاصله و فاصله صفرعرض"""
        r = self.add("\u200c\u200b\u200c", "")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.rows(), [])

    def test_tc06_control_character_title_rejected(self):
        """TC-06 | EP کلاس نامعتبر (نویسه کنترلی) | عنوان دارای نویسه NUL"""
        r = self.add("abc\x00def", "")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.rows(), [])

    def test_tc07_title_length_1_accepted(self):
        """TC-07 | BVA مرز پایین معتبر | عنوان ۱ کاراکتری"""
        self.assertEqual(self.add("ا").status_code, 302)
        self.assertEqual(len(self.rows()), 1)

    def test_tc08_title_length_100_accepted(self):
        """TC-08 | BVA مرز بالای معتبر | عنوان ۱۰۰ کاراکتری"""
        self.assertEqual(self.add("ب" * 100).status_code, 302)
        self.assertEqual(len(self.rows()[0][1]), 100)

    def test_tc09_title_length_101_rejected(self):
        """TC-09 | BVA بالاتر از مرز | عنوان ۱۰۱ کاراکتری"""
        r = self.add("ب" * 101)
        self.assertEqual(r.status_code, 200)
        self.assertIn("بیشتر از 100 کاراکتر", r.get_data(as_text=True))
        self.assertEqual(self.rows(), [])

    def test_tc10_description_length_500_accepted(self):
        """TC-10 | BVA مرز بالای معتبر | توضیحات ۵۰۰ کاراکتری"""
        self.assertEqual(self.add("عنوان", "پ" * 500).status_code, 302)
        self.assertEqual(len(self.rows()[0][2]), 500)

    def test_tc11_description_length_501_rejected(self):
        """TC-11 | BVA بالاتر از مرز | توضیحات ۵۰۱ کاراکتری"""
        r = self.add("عنوان", "پ" * 501)
        self.assertEqual(r.status_code, 200)
        self.assertIn("بیشتر از 500 کاراکتر", r.get_data(as_text=True))
        self.assertEqual(self.rows(), [])

    def test_tc12_script_in_title_is_escaped(self):
        """TC-12 | سناریوی منفی امنیتی | عنوان دارای تگ script"""
        payload = '<script>alert("x")</script>'
        self.assertEqual(self.add(payload).status_code, 302)
        page = self.html("/")
        self.assertNotIn(payload, page)
        self.assertIn("&lt;script&gt;", page)
        edit_page = self.html("/edit/1")
        self.assertNotIn(payload, edit_page)


class ViewTaskTests(BaseCase):
    def test_tc13_empty_list_message(self):
        """TC-13 | EP فهرست خالی | نمایش پیام در نبود وظیفه"""
        self.assertIn("وظیفه‌ای ثبت نشده است", self.html("/"))

    def test_tc14_list_shows_fields_newest_first(self):
        """TC-14 | EP فهرست غیرخالی | ترتیب (جدیدترین بالا) و نمایش فیلدها"""
        # عنوان‌ها یکتا انتخاب شده‌اند تا با متن‌های ثابت صفحه (مثل «اولویت») اشتباه گرفته نشوند
        for t in ("T-ALPHA", "T-BETA", "T-GAMMA"):
            self.add(t, "توضیح " + t)
        page = self.html("/")
        self.assertLess(page.index("T-GAMMA"), page.index("T-BETA"))
        self.assertLess(page.index("T-BETA"), page.index("T-ALPHA"))
        self.assertIn("انجام‌نشده", page)
        self.assertIn("شناسه: 3", page)
        self.assertRegex(page, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")


class EditTaskTests(BaseCase):
    def test_tc15_edit_valid(self):
        """TC-15 | EP کلاس معتبر | ویرایش عنوان و توضیحات"""
        self.add("قدیمی", "توضیح قدیمی")
        r = self.client.post("/edit/1", data={"title": "جدید", "description": "توضیح جدید"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.rows()[0][1:3], ("جدید", "توضیح جدید"))

    def test_tc16_edit_empty_title_keeps_old_data(self):
        """TC-16 | EP کلاس نامعتبر | ویرایش با عنوان خالی"""
        self.add("سالم", "توضیح")
        r = self.client.post("/edit/1", data={"title": "  ", "description": "x"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("نمی‌تواند خالی باشد", r.get_data(as_text=True))
        self.assertEqual(self.rows()[0][1:3], ("سالم", "توضیح"))

    def test_tc17_edit_title_boundary_100_and_101(self):
        """TC-17 | BVA | ویرایش با عنوان ۱۰۰ (معتبر) و ۱۰۱ (نامعتبر) کاراکتری"""
        self.add("اولیه")
        ok = self.client.post("/edit/1", data={"title": "ج" * 100, "description": ""})
        self.assertEqual(ok.status_code, 302)
        bad = self.client.post("/edit/1", data={"title": "ج" * 101, "description": ""})
        self.assertEqual(bad.status_code, 200)
        self.assertEqual(len(self.rows()[0][1]), 100)


class StatusAndDeleteTests(BaseCase):
    def test_tc18_toggle_todo_to_done(self):
        """TC-18 | انتقال وضعیت | انجام‌نشده ← انجام‌شده"""
        self.add("کار")
        self.client.post("/toggle/1")
        self.assertEqual(self.rows()[0][3], "done")
        self.assertIn("انجام‌شده", self.html("/"))

    def test_tc19_toggle_done_to_todo(self):
        """TC-19 | انتقال وضعیت | انجام‌شده ← انجام‌نشده"""
        self.add("کار")
        self.client.post("/toggle/1")
        self.client.post("/toggle/1")
        self.assertEqual(self.rows()[0][3], "todo")

    def test_tc20_delete_existing_task(self):
        """TC-20 | EP شناسه معتبر | حذف وظیفه موجود، وظایف دیگر سالم می‌مانند"""
        self.add("اول")
        self.add("دوم")
        r = self.client.post("/delete/1")
        self.assertEqual(r.status_code, 302)
        self.assertEqual([x[1] for x in self.rows()], ["دوم"])


class InvalidOperationTests(BaseCase):
    def test_tc21_nonexistent_id_returns_404(self):
        """TC-21 | EP شناسه نامعتبر (ناموجود) | ویرایش/وضعیت/حذف شناسه ۹۹۹"""
        self.assertEqual(self.client.get("/edit/999").status_code, 404)
        self.assertEqual(self.client.post("/edit/999", data={"title": "x"}).status_code, 404)
        self.assertEqual(self.client.post("/toggle/999").status_code, 404)
        r = self.client.post("/delete/999")
        self.assertEqual(r.status_code, 404)
        self.assertIn("وظیفه یافت نشد", r.get_data(as_text=True))

    def test_tc22_huge_id_returns_404_not_500(self):
        """TC-22 | BVA شناسه بسیار بزرگ (بیش از 2^63) | باید ۴۰۴ شود، نه خطای سرور"""
        for method, path in (
            ("get", f"/edit/{HUGE_ID}"),
            ("post", f"/edit/{HUGE_ID}"),
            ("post", f"/toggle/{HUGE_ID}"),
            ("post", f"/delete/{HUGE_ID}"),
        ):
            with self.subTest(path=path, method=method):
                r = getattr(self.client, method)(path, data={"title": "x"})
                self.assertEqual(r.status_code, 404)

    def test_tc23_wrong_method_shows_persian_405(self):
        """TC-23 | سناریوی منفی | باز کردن مسیر حذف با GET (روش نامجاز)"""
        self.add("باقی بماند")
        r = self.client.get("/delete/1")
        self.assertEqual(r.status_code, 405)
        self.assertIn("مجاز نیست", r.get_data(as_text=True))
        self.assertEqual(len(self.rows()), 1)


class PersistenceTests(BaseCase):
    def _run_process(self, code):
        full = (
            "import json, app as t\n"
            f"t.app.config['DATABASE'] = {self.path!r}\n"
            "t.init_db()\n"
            "c = t.app.test_client()\n" + code
        )
        # در ویندوز کدگذاری پیش‌فرض خروجی فرایند فرزند UTF-8 نیست؛ آن را صریحاً UTF-8 می‌کنیم
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        out = subprocess.run(
            [sys.executable, "-c", full], cwd=BASE_DIR, env=env,
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        return out.stdout.strip()

    def test_tc24_changes_survive_restart(self):
        """TC-24 | ماندگاری | افزودن، ویرایش، وضعیت و حذف پس از اجرای مجدد (فرایند جدید)"""
        self._run_process(
            "c.post('/', data={'title': 'الف', 'description': ''})\n"
            "c.post('/', data={'title': 'ب', 'description': ''})\n"
            "c.post('/edit/1', data={'title': 'الف‌ویرایش', 'description': 'د'})\n"
            "c.post('/toggle/1')\n"
            "c.post('/delete/2')\n"
        )
        out = self._run_process(
            "with t.app.app_context():\n"
            "    print(json.dumps([dict(r) for r in t.get_tasks()]))\n"
        )
        tasks = json.loads(out)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["title"], "الف‌ویرایش")
        self.assertEqual(tasks[0]["description"], "د")
        self.assertEqual(tasks[0]["status"], "done")


class QualityTests(BaseCase):
    """آزمون‌های ارزیابی کیفیت (فراتر از ۲۴ مورد آزمون اصلی)."""

    def test_qt01_no_server_errors_for_invalid_requests(self):
        """QT-01 | پایایی (تحمل‌پذیری خطا) | هیچ درخواست نامعتبری نباید خطای ۵xx بدهد"""
        self.add("نمونه")
        big = HUGE_ID
        requests = [
            ("get", "/"), ("get", "/edit/1"), ("get", "/edit/0"), ("get", "/edit/999"),
            ("get", f"/edit/{big}"), ("get", "/no-such-page"), ("get", "/static/nofile.css"),
            ("get", "/toggle/1"), ("get", "/delete/1"),
            ("post", "/"), ("post", "/edit/1"), ("post", "/edit/999"), ("post", f"/edit/{big}"),
            ("post", "/toggle/999"), ("post", f"/toggle/{big}"),
            ("post", "/delete/999"), ("post", f"/delete/{big}"),
            ("put", "/"), ("delete", "/"), ("post", "/edit/abc"), ("post", "/edit/-1"),
        ]
        bodies = [
            {}, {"title": "x" * 100000}, {"title": "\u200c"}, {"title": "a\x00b"},
            {"title": "ا" * 101, "description": "ب" * 501}, {"description": "فقط توضیح"},
        ]
        count = 0
        failures = []
        for method, path in requests:
            for body in bodies:
                count += 1
                try:
                    r = getattr(self.client, method)(path, data=body)
                    if r.status_code >= 500:
                        failures.append((method, path, r.status_code))
                except Exception as exc:  # استثنای کنترل‌نشده یعنی خطای ۵۰۰ در سرور واقعی
                    failures.append((method, path, type(exc).__name__))
        self.assertGreater(count, 100)
        self.assertEqual(failures, [], f"{len(failures)} از {count} درخواست خطای سرور دادند")

    def test_qt02_sql_injection_is_harmless(self):
        """QT-02 | امنیت | عنوان دارای کد SQL مخرب فقط به‌صورت متن ذخیره می‌شود"""
        payload = "x'); DROP TABLE tasks;--"
        self.assertEqual(self.add(payload, "' OR '1'='1").status_code, 302)
        self.assertEqual(self.rows()[0][1], payload)
        self.add("بعدی")
        self.assertEqual(len(self.rows()), 2)

    def test_qt04_persian_text_with_zwnj_still_accepted(self):
        """QT-04 | رگرسیون | نیم‌فاصله در عنوان و توضیحات چندخطی همچنان پذیرفته می‌شوند"""
        self.assertEqual(self.add("می\u200cخواهم کتاب بخرم", "خط اول\nخط دوم").status_code, 302)
        self.assertEqual(self.rows()[0][1], "می\u200cخواهم کتاب بخرم")
        self.assertEqual(self.rows()[0][2], "خط اول\nخط دوم")

    def test_qt05_control_character_in_description_rejected(self):
        """QT-05 | اعتبارسنجی | توضیحات دارای نویسه کنترلی NUL رد می‌شود"""
        r = self.add("عنوان", "متن\x00مخرب")
        self.assertEqual(r.status_code, 200)
        self.assertIn("نویسه‌های کنترلی", r.get_data(as_text=True))
        self.assertEqual(self.rows(), [])

    def test_qt03_server_runs_without_debug_mode_by_default(self):
        """QT-03 | امنیت | اجرای پیش‌فرض نباید حالت debug (دیباگر تعاملی) را روشن کند"""
        code = (
            "import flask, runpy\n"
            "flask.Flask.run = lambda self, *a, **kw: print('DEBUG=' + str(kw.get('debug')))\n"
            "runpy.run_path('app.py', run_name='__main__')\n"
        )
        env = {k: v for k, v in os.environ.items() if k != "FLASK_DEBUG"}
        out = subprocess.run(
            [sys.executable, "-c", code], cwd=BASE_DIR, env=env,
            capture_output=True, text=True, timeout=60,
        )
        self.assertIn("DEBUG=False", out.stdout, out.stderr[-500:])


if __name__ == "__main__":
    unittest.main()
