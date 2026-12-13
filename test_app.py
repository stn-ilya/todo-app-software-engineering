import os
import sqlite3
import tempfile
import unittest

import app as todo


class TodoTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        todo.app.config["DATABASE"] = self.path
        todo.app.config["TESTING"] = True
        todo.init_db()
        self.client = todo.app.test_client()

    def tearDown(self):
        os.remove(self.path)

    # ---- کمکی ----
    def rows(self):
        db = sqlite3.connect(self.path)
        data = db.execute("SELECT id, title, description, status FROM tasks").fetchall()
        db.close()
        return data

    def add(self, title="وظیفه", description=""):
        self.client.post("/", data={"title": title, "description": description})

    # ---- اسپرینت اول ----
    def test_empty_list_message(self):
        self.assertIn("وظیفه‌ای ثبت نشده است", self.client.get("/").get_data(as_text=True))

    def test_add_and_view(self):
        self.add("خرید نان", "از نانوایی")
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn("خرید نان", html)
        self.assertIn("انجام‌نشده", html)

    def test_empty_title_rejected(self):
        r = self.client.post("/", data={"title": "   ", "description": ""})
        self.assertIn("نمی‌تواند خالی باشد", r.get_data(as_text=True))
        self.assertEqual(self.rows(), [])

    def test_long_title_rejected(self):
        r = self.client.post("/", data={"title": "ا" * 101, "description": ""})
        self.assertIn("بیشتر از 100 کاراکتر", r.get_data(as_text=True))

    def test_persistence(self):
        self.add("ماندگار")
        self.assertIn("ماندگار", todo.app.test_client().get("/").get_data(as_text=True))

    # ---- ویرایش ----
    def test_edit_task(self):
        self.add("قدیمی", "توضیح قدیمی")
        self.client.post("/edit/1", data={"title": "جدید", "description": "توضیح جدید"})
        self.assertEqual(self.rows()[0][1:3], ("جدید", "توضیح جدید"))

    def test_edit_page_shows_current_values(self):
        self.add("عنوان فعلی")
        self.assertIn("عنوان فعلی", self.client.get("/edit/1").get_data(as_text=True))

    def test_edit_empty_title_rejected(self):
        self.add("سالم")
        r = self.client.post("/edit/1", data={"title": "  ", "description": ""})
        self.assertIn("نمی‌تواند خالی باشد", r.get_data(as_text=True))
        self.assertEqual(self.rows()[0][1], "سالم")

    def test_edit_long_title_rejected(self):
        self.add("سالم")
        r = self.client.post("/edit/1", data={"title": "ب" * 101, "description": ""})
        self.assertIn("بیشتر از 100 کاراکتر", r.get_data(as_text=True))
        self.assertEqual(self.rows()[0][1], "سالم")

    # ---- تغییر وضعیت ----
    def test_toggle_both_ways(self):
        self.add()
        self.client.post("/toggle/1")
        self.assertEqual(self.rows()[0][3], "done")
        self.assertIn("انجام‌شده", self.client.get("/").get_data(as_text=True))
        self.client.post("/toggle/1")
        self.assertEqual(self.rows()[0][3], "todo")

    # ---- حذف ----
    def test_delete_task(self):
        self.add("اول")
        self.add("دوم")
        self.client.post("/delete/1")
        self.assertEqual([r[1] for r in self.rows()], ["دوم"])

    # ---- شرایط نامعتبر ----
    def test_nonexistent_task_returns_404(self):
        self.assertEqual(self.client.get("/edit/999").status_code, 404)
        self.assertEqual(self.client.post("/edit/999", data={"title": "x"}).status_code, 404)
        self.assertEqual(self.client.post("/toggle/999").status_code, 404)
        self.assertEqual(self.client.post("/delete/999").status_code, 404)

    def test_404_page_message(self):
        r = self.client.post("/delete/999")
        self.assertIn("وظیفه یافت نشد", r.get_data(as_text=True))

    # ---- ماندگاری تغییرات ----
    def test_changes_persist(self):
        self.add("الف")
        self.add("ب")
        self.client.post("/edit/1", data={"title": "الف‌ویرایش", "description": ""})
        self.client.post("/toggle/1")
        self.client.post("/delete/2")
        html = todo.app.test_client().get("/").get_data(as_text=True)
        self.assertIn("الف‌ویرایش", html)
        self.assertIn("انجام‌شده", html)
        self.assertEqual(len(self.rows()), 1)


if __name__ == "__main__":
    unittest.main()
