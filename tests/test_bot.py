"""Unit and startup tests for the University Lecture Notes Telegram Bot."""

import http.client
import os
import tempfile
import unittest
from unittest.mock import patch

from config import load_config
from database import Database
from handlers.keyboards import (
    admin_panel_keyboard,
    courses_keyboard,
    main_menu_keyboard,
    materials_keyboard,
    stages_keyboard,
    subjects_keyboard,
)
from main import build_application, start_health_server


class TestDatabaseAndConfig(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test.db")
        self.db = Database(self.db_path)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_hierarchy_crud_and_search(self) -> None:
        stage_id = self.db.add_stage("المرحلة الأولى")
        course_id = self.db.add_course(stage_id, "الكورس الأول")
        subject_id = self.db.add_subject(course_id, "هياكل البيانات")
        mat_id = self.db.add_material(
            subject_id=subject_id,
            title="المحاضرة الأولى - المصفوفات",
            file_id="BQACAgIAAxkBAAI",
            file_name="arrays.pdf",
            file_size=102400,
        )

        self.db.upsert_user(111, "student1", "طالب أول")
        self.db.increment_downloads(mat_id)

        stats = self.db.get_stats()
        self.assertEqual(stats["users_count"], 1)
        self.assertEqual(stats["stages_count"], 1)
        self.assertEqual(stats["courses_count"], 1)
        self.assertEqual(stats["subjects_count"], 1)
        self.assertEqual(stats["materials_count"], 1)
        self.assertEqual(stats["total_downloads"], 1)

        res = self.db.search_materials_and_subjects("المصفوفات")
        self.assertEqual(len(res["materials"]), 1)
        self.assertEqual(res["materials"][0]["file_id"], "BQACAgIAAxkBAAI")

        res_sub = self.db.search_materials_and_subjects("هياكل")
        self.assertEqual(len(res_sub["subjects"]), 1)

        # Cascade delete stage removes everything underneath
        self.assertTrue(self.db.delete_stage(stage_id))
        self.assertEqual(self.db.get_stats()["materials_count"], 0)

    def test_keyboards_have_back_and_home(self) -> None:
        kb_main = main_menu_keyboard(is_admin=True)
        self.assertTrue(any("admin:panel" in btn.callback_data for row in kb_main.inline_keyboard for btn in row))

        kb_stages = stages_keyboard([{"id": 1, "name": "الأولى"}])
        self.assertTrue(any(btn.callback_data == "nav:home" for row in kb_stages.inline_keyboard for btn in row))

        kb_courses = courses_keyboard([{"id": 2, "name": "الأول"}])
        callbacks = [btn.callback_data for row in kb_courses.inline_keyboard for btn in row]
        self.assertIn("nav:stages", callbacks)
        self.assertIn("nav:home", callbacks)

        kb_subjects = subjects_keyboard([{"id": 3, "name": "برمجة"}], stage_id=1)
        callbacks = [btn.callback_data for row in kb_subjects.inline_keyboard for btn in row]
        self.assertIn("stage:1", callbacks)
        self.assertIn("nav:home", callbacks)

        kb_materials = materials_keyboard([{"id": 4, "title": "ملزمة 1"}], course_id=2)
        callbacks = [btn.callback_data for row in kb_materials.inline_keyboard for btn in row]
        self.assertIn("course:2", callbacks)
        self.assertIn("nav:home", callbacks)

        kb_admin = admin_panel_keyboard()
        self.assertGreaterEqual(len(kb_admin.inline_keyboard), 4)

    def test_application_builds_with_env(self) -> None:
        env = {
            "BOT_TOKEN": "123456:TEST_TOKEN_FOR_BUILD",
            "ADMIN_ID": "987654321",
            "DB_PATH": self.db_path,
            "FORCE_SUB_ENABLED": "false",
        }
        with patch.dict(os.environ, env, clear=False):
            cfg = load_config()
            self.assertEqual(cfg.admin_ids, {987654321})
            app = build_application()
            self.assertIn("db", app.bot_data)
            self.assertIn("config", app.bot_data)

    def test_health_server_returns_ok(self) -> None:
        server = start_health_server(port=0)
        try:
            port = server.server_address[1]
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            conn.request("GET", "/")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.read().decode("utf-8"), "OK")
            conn.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
