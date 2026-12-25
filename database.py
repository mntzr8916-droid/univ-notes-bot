"""SQLite database layer for the University Lecture Notes Telegram Bot."""

from contextlib import contextmanager
import sqlite3
from typing import Any, Iterator


class Database:
    """Thread-safe SQLite wrapper using short-lived connections with foreign keys enabled."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self.init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        """Create tables if they do not exist and migrate legacy schemas safely."""
        self._migrate_stages_department_id()
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS departments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    sort_order INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS stages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    department_id INTEGER NOT NULL REFERENCES departments(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    sort_order INTEGER DEFAULT 0,
                    UNIQUE(department_id, name)
                );

                CREATE TABLE IF NOT EXISTS courses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    stage_id INTEGER NOT NULL REFERENCES stages(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    sort_order INTEGER DEFAULT 0,
                    UNIQUE(stage_id, name)
                );

                CREATE TABLE IF NOT EXISTS subjects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    UNIQUE(course_id, name)
                );

                CREATE TABLE IF NOT EXISTS materials (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    file_id TEXT NOT NULL,
                    file_name TEXT,
                    file_size INTEGER DEFAULT 0,
                    downloads INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )

    def _migrate_stages_department_id(self) -> None:
        """Migrate legacy stages table (without department_id) while keeping all data."""
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            # Must be set before any transaction begins so DROP TABLE never cascades.
            conn.execute("PRAGMA foreign_keys = OFF;")
            has_stages = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='stages'"
            ).fetchone()
            if not has_stages:
                return

            cols = [
                row["name"]
                for row in conn.execute("PRAGMA table_info(stages)").fetchall()
            ]
            if "department_id" in cols:
                return

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS departments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    sort_order INTEGER DEFAULT 0
                );
                """
            )
            existing_count = conn.execute("SELECT COUNT(*) FROM stages").fetchone()[0]
            default_dept_id: int | None = None
            if existing_count > 0:
                row = conn.execute(
                    "SELECT id FROM departments WHERE name = ?", ("القسم العام",)
                ).fetchone()
                if row:
                    default_dept_id = int(row["id"])
                else:
                    cur = conn.execute(
                        "INSERT INTO departments (name, sort_order) VALUES (?, 0)",
                        ("القسم العام",),
                    )
                    default_dept_id = int(cur.lastrowid)

            conn.execute("DROP TABLE IF EXISTS stages_new;")
            conn.execute(
                """
                CREATE TABLE stages_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    department_id INTEGER NOT NULL REFERENCES departments(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    sort_order INTEGER DEFAULT 0,
                    UNIQUE(department_id, name)
                );
                """
            )
            if existing_count > 0 and default_dept_id is not None:
                conn.execute(
                    """
                    INSERT INTO stages_new (id, department_id, name, sort_order)
                    SELECT id, ?, name, sort_order FROM stages
                    """,
                    (default_dept_id,),
                )
            conn.execute("DROP TABLE stages;")
            conn.execute("ALTER TABLE stages_new RENAME TO stages;")
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ── Users & Stats ──────────────────────────────────────────────────────

    def upsert_user(
        self, user_id: int, username: str | None, full_name: str | None
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, username, full_name)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    full_name = excluded.full_name
                """,
                (user_id, username, full_name),
            )

    def get_all_user_ids(self) -> list[int]:
        with self._connect() as conn:
            rows = conn.execute("SELECT user_id FROM users").fetchall()
            return [int(row["user_id"]) for row in rows]

    def get_users_paginated(
        self, limit: int = 20, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            rows = conn.execute(
                """
                SELECT user_id, username, full_name, joined_at
                FROM users
                ORDER BY joined_at DESC, user_id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            return ([dict(row) for row in rows], int(total))

    def get_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            users_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            departments_count = conn.execute("SELECT COUNT(*) FROM departments").fetchone()[0]
            stages_count = conn.execute("SELECT COUNT(*) FROM stages").fetchone()[0]
            courses_count = conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
            subjects_count = conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0]
            materials_count = conn.execute("SELECT COUNT(*) FROM materials").fetchone()[0]
            total_downloads = conn.execute(
                "SELECT COALESCE(SUM(downloads), 0) FROM materials"
            ).fetchone()[0]
            return {
                "users_count": int(users_count),
                "departments_count": int(departments_count),
                "stages_count": int(stages_count),
                "courses_count": int(courses_count),
                "subjects_count": int(subjects_count),
                "materials_count": int(materials_count),
                "total_downloads": int(total_downloads),
            }

    # ── Departments (الأقسام) ──────────────────────────────────────────────

    def get_departments(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, sort_order FROM departments ORDER BY sort_order, id"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_department(self, department_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, sort_order FROM departments WHERE id = ?",
                (department_id,),
            ).fetchone()
            return dict(row) if row else None

    def add_department(self, name: str, sort_order: int = 0) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO departments (name, sort_order) VALUES (?, ?)",
                (name.strip(), sort_order),
            )
            return int(cur.lastrowid)

    def delete_department(self, department_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM departments WHERE id = ?", (department_id,)
            )
            return cur.rowcount > 0

    def rename_department(self, department_id: int, new_name: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE departments SET name = ? WHERE id = ?",
                (new_name.strip(), department_id),
            )
            return cur.rowcount > 0

    # ── Stages (المراحل الدراسية) ───────────────────────────────────────────

    def get_stages(self, department_id: int | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if department_id is not None:
                rows = conn.execute(
                    """
                    SELECT id, department_id, name, sort_order
                    FROM stages
                    WHERE department_id = ?
                    ORDER BY sort_order, id
                    """,
                    (department_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT st.id, st.department_id, st.name, st.sort_order,
                           d.name AS department_name
                    FROM stages st
                    JOIN departments d ON d.id = st.department_id
                    ORDER BY d.sort_order, d.id, st.sort_order, st.id
                    """
                ).fetchall()
            return [dict(r) for r in rows]

    def get_stage(self, stage_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT st.id, st.department_id, st.name, st.sort_order,
                       d.name AS department_name
                FROM stages st
                JOIN departments d ON d.id = st.department_id
                WHERE st.id = ?
                """,
                (stage_id,),
            ).fetchone()
            return dict(row) if row else None

    def add_stage(self, department_id: int, name: str, sort_order: int = 0) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO stages (department_id, name, sort_order) VALUES (?, ?, ?)",
                (department_id, name.strip(), sort_order),
            )
            return int(cur.lastrowid)

    def delete_stage(self, stage_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM stages WHERE id = ?", (stage_id,))
            return cur.rowcount > 0

    # ── Courses (الكورسات) ─────────────────────────────────────────────────

    def get_courses(self, stage_id: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, stage_id, name, sort_order
                FROM courses
                WHERE stage_id = ?
                ORDER BY sort_order, id
                """,
                (stage_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_course(self, course_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT c.id, c.stage_id, c.name, c.sort_order,
                       s.name AS stage_name, s.department_id,
                       d.name AS department_name
                FROM courses c
                JOIN stages s ON s.id = c.stage_id
                JOIN departments d ON d.id = s.department_id
                WHERE c.id = ?
                """,
                (course_id,),
            ).fetchone()
            return dict(row) if row else None

    def add_course(self, stage_id: int, name: str, sort_order: int = 0) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO courses (stage_id, name, sort_order) VALUES (?, ?, ?)",
                (stage_id, name.strip(), sort_order),
            )
            return int(cur.lastrowid)

    def delete_course(self, course_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM courses WHERE id = ?", (course_id,))
            return cur.rowcount > 0

    # ── Subjects (المواد) ──────────────────────────────────────────────────

    def get_subjects(self, course_id: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, course_id, name
                FROM subjects
                WHERE course_id = ?
                ORDER BY id
                """,
                (course_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_subject(self, subject_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT sub.id, sub.course_id, sub.name,
                       c.name AS course_name, c.stage_id,
                       st.name AS stage_name, st.department_id,
                       d.name AS department_name
                FROM subjects sub
                JOIN courses c ON c.id = sub.course_id
                JOIN stages st ON st.id = c.stage_id
                JOIN departments d ON d.id = st.department_id
                WHERE sub.id = ?
                """,
                (subject_id,),
            ).fetchone()
            return dict(row) if row else None

    def add_subject(self, course_id: int, name: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO subjects (course_id, name) VALUES (?, ?)",
                (course_id, name.strip()),
            )
            return int(cur.lastrowid)

    def delete_subject(self, subject_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
            return cur.rowcount > 0

    # ── Materials (الملازم) ────────────────────────────────────────────────

    def get_materials(self, subject_id: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, subject_id, title, file_id, file_name, file_size, downloads, created_at
                FROM materials
                WHERE subject_id = ?
                ORDER BY id
                """,
                (subject_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_material(self, material_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT m.*, sub.name AS subject_name, sub.course_id,
                       c.name AS course_name, c.stage_id,
                       st.name AS stage_name, st.department_id,
                       d.name AS department_name
                FROM materials m
                JOIN subjects sub ON sub.id = m.subject_id
                JOIN courses c ON c.id = sub.course_id
                JOIN stages st ON st.id = c.stage_id
                JOIN departments d ON d.id = st.department_id
                WHERE m.id = ?
                """,
                (material_id,),
            ).fetchone()
            return dict(row) if row else None

    def add_material(
        self,
        subject_id: int,
        title: str,
        file_id: str,
        file_name: str | None = None,
        file_size: int = 0,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO materials (subject_id, title, file_id, file_name, file_size)
                VALUES (?, ?, ?, ?, ?)
                """,
                (subject_id, title.strip(), file_id, file_name, file_size),
            )
            return int(cur.lastrowid)

    def delete_material(self, material_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM materials WHERE id = ?", (material_id,))
            return cur.rowcount > 0

    def increment_downloads(self, material_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE materials SET downloads = downloads + 1 WHERE id = ?",
                (material_id,),
            )

    # ── Quick Search (البحث السريع) ────────────────────────────────────────

    def search_materials_and_subjects(
        self, query: str, limit: int = 15
    ) -> dict[str, list[dict[str, Any]]]:
        """Search both materials (by title/subject) and subjects (by name)."""
        pattern = f"%{query.strip()}%"
        with self._connect() as conn:
            material_rows = conn.execute(
                """
                SELECT m.id, m.title, m.file_id, m.downloads,
                       sub.id AS subject_id, sub.name AS subject_name,
                       c.name AS course_name, st.name AS stage_name,
                       d.name AS department_name
                FROM materials m
                JOIN subjects sub ON sub.id = m.subject_id
                JOIN courses c ON c.id = sub.course_id
                JOIN stages st ON st.id = c.stage_id
                JOIN departments d ON d.id = st.department_id
                WHERE m.title LIKE ? OR sub.name LIKE ?
                ORDER BY m.downloads DESC, m.id DESC
                LIMIT ?
                """,
                (pattern, pattern, limit),
            ).fetchall()

            subject_rows = conn.execute(
                """
                SELECT sub.id, sub.name,
                       c.name AS course_name, st.name AS stage_name,
                       d.name AS department_name
                FROM subjects sub
                JOIN courses c ON c.id = sub.course_id
                JOIN stages st ON st.id = c.stage_id
                JOIN departments d ON d.id = st.department_id
                WHERE sub.name LIKE ?
                ORDER BY sub.id
                LIMIT ?
                """,
                (pattern, limit),
            ).fetchall()

            return {
                "materials": [dict(r) for r in material_rows],
                "subjects": [dict(r) for r in subject_rows],
            }
