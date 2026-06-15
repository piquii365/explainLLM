"""
ExplainLLM  –  Prototype Storage Layer
=======================================
Thin wrapper around SQLite that mirrors every entity in schema.sql.
Import this module anywhere in the prototype that needs to read or
write persistent data.

Usage
-----
    from db import DB
    db = DB()                   # opens / creates explainllm.db
    ds_id = db.add_dataset("defects4j", "Java", version="2.0")
    prog_id = db.add_program(ds_id, "Chart-1", "Java", buggy_code="...", fixed_code="...")
    rec_id  = db.add_evaluation(prog_id, "debugging", prediction=1, ground_truth=1,
                                precision_score=0.87, recall_score=0.83, f1_score=0.85,
                                runtime_sec=12.4)
    db.close()
"""

import hashlib
import hmac
import json
import sqlite3
import os
import re
from datetime import datetime
from pathlib import Path


_SCHEMA_PATH = Path(__file__).parent / "schema.sql"
_DEFAULT_DB  = Path(__file__).parent / "explainllm.db"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class DB:
    """Singleton-style wrapper for the ExplainLLM SQLite database."""

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def __init__(self, db_path: str | Path = _DEFAULT_DB):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row          # dict-like rows
        self._apply_schema()
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")

    def _apply_schema(self):
        schema = _SCHEMA_PATH.read_text(encoding="utf-8")
        self.conn.executescript(schema)
        self._ensure_auth_schema()
        self.conn.commit()

    def _table_columns(self, table_name: str) -> set[str]:
        rows = self.conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return {row[1] for row in rows}

    def _add_column_if_missing(self, table_name: str, column_def: str, column_name: str):
        if column_name not in self._table_columns(table_name):
            self.conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_def}")

    def _ensure_auth_schema(self):
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS AppUser (
                user_id        INTEGER PRIMARY KEY AUTOINCREMENT,
                email          TEXT    NOT NULL UNIQUE,
                display_name   TEXT,
                password_salt  TEXT    NOT NULL,
                password_hash  TEXT    NOT NULL,
                is_active      INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
                created_at     DATETIME DEFAULT (datetime('now')),
                last_login_at  DATETIME
            )
            """
        )

        scoped_tables = [
            "Dataset",
            "Program",
            "Requirement",
            "EvaluationRecord",
            "ExplanationTrace",
            "RequirementTrace",
            "ComplianceReport",
            "Participant",
            "StudyTask",
            "UserStudyRecord",
            "InterviewRecord",
            "BaselineComparison",
        ]
        for table_name in scoped_tables:
            self._add_column_if_missing(table_name, "user_id INTEGER REFERENCES AppUser(user_id)", "user_id")

        for table_name in ["Dataset", "Program", "Requirement", "EvaluationRecord", "ExplanationTrace", "RequirementTrace", "ComplianceReport", "Participant", "StudyTask", "UserStudyRecord", "InterviewRecord", "BaselineComparison"]:
            self.conn.execute(
                f"CREATE INDEX IF NOT EXISTS idx_{table_name.lower()}_user ON {table_name}(user_id)"
            )

    def _hash_password(self, password: str, salt: str | None = None) -> tuple[str, str]:
        salt_bytes = os.urandom(16) if salt is None else bytes.fromhex(salt)
        digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt_bytes, 120000)
        return salt_bytes.hex(), digest.hex()

    def _validate_email(self, email: str) -> str:
        normalized = email.strip().lower()
        if not normalized or not _EMAIL_RE.match(normalized):
            raise ValueError('Provide a valid email address.')
        return normalized

    def _validate_password(self, password: str) -> None:
        if len(password) < 10:
            raise ValueError('Password must be at least 10 characters long.')
        if not any(c.islower() for c in password):
            raise ValueError('Password must contain a lowercase letter.')
        if not any(c.isupper() for c in password):
            raise ValueError('Password must contain an uppercase letter.')
        if not any(c.isdigit() for c in password):
            raise ValueError('Password must contain a digit.')
        if not any(not c.isalnum() for c in password):
            raise ValueError('Password must contain a symbol.')

    def _resolve_user_id(self, user_id: int | None) -> int:
        if user_id is not None:
            return user_id
        return self.get_or_create_system_user()['user_id']

    def get_user_by_email(self, email: str) -> dict | None:
        return self._fetchone("SELECT * FROM AppUser WHERE email=?", (email.strip().lower(),))

    def get_user_by_id(self, user_id: int) -> dict | None:
        return self._fetchone("SELECT * FROM AppUser WHERE user_id=?", (user_id,))

    def create_user(self, email: str, password: str, display_name: str | None = None) -> dict:
        email = self._validate_email(email)
        self._validate_password(password)
        if self.get_user_by_email(email):
            raise ValueError('A user with that email already exists.')
        salt, password_hash = self._hash_password(password)
        user_id = self._insert(
            'AppUser',
            email=email,
            display_name=display_name,
            password_salt=salt,
            password_hash=password_hash,
            is_active=1,
        )
        return self.get_user_by_id(user_id)

    def authenticate_user(self, email: str, password: str) -> dict | None:
        user = self.get_user_by_email(email)
        if not user or not user.get('is_active'):
            return None
        _, computed_hash = self._hash_password(password, salt=user['password_salt'])
        if not hmac.compare_digest(computed_hash, user['password_hash']):
            return None
        self.conn.execute(
            "UPDATE AppUser SET last_login_at=datetime('now') WHERE user_id=?",
            (user['user_id'],),
        )
        self.conn.commit()
        return self.get_user_by_id(user['user_id'])

    def get_or_create_system_user(self) -> dict:
        user = self.get_user_by_email('system@explainllm.local')
        if user:
            return user
        return self.create_user('system@explainllm.local', 'System#Password1', display_name='System')

    def close(self):
        self.conn.close()

    # convenience context-manager
    def __enter__(self):  return self
    def __exit__(self, *_): self.close()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _insert(self, table: str, **kwargs) -> int:
        cols = ", ".join(kwargs.keys())
        placeholders = ", ".join("?" * len(kwargs))
        sql = f"INSERT INTO {table} ({cols}) VALUES ({placeholders})"
        cur = self.conn.execute(sql, list(kwargs.values()))
        self.conn.commit()
        if cur.lastrowid is None:
            raise RuntimeError(f"Insert into {table} did not return a row id")
        return int(cur.lastrowid)

    def _fetchall(self, sql: str, params=()) -> list[dict]:
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def _fetchone(self, sql: str, params=()) -> dict | None:
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------------
    # 1. Dataset
    # ------------------------------------------------------------------
    def add_dataset(self, name: str, language: str, version: str | None = None,
                    source_url: str | None = None, user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        scoped_name = f"u{user_id}:{name}"
        return self._insert("Dataset", user_id=user_id, name=scoped_name, language=language,
                            version=version, source_url=source_url)

    def get_dataset(self, name: str, user_id: int | None = None) -> dict | None:
        user_id = self._resolve_user_id(user_id)
        scoped_name = f"u{user_id}:{name}"
        return self._fetchone("SELECT * FROM Dataset WHERE name=? AND user_id=?", (scoped_name, user_id))

    def get_or_create_dataset(self, name: str, language: str, user_id: int | None = None, **kw) -> int:
        row = self.get_dataset(name, user_id=user_id)
        return row["dataset_id"] if row else self.add_dataset(name, language, user_id=user_id, **kw)

    def get_or_create_program(self, dataset_id: int, external_id: str, language: str,
                              user_id: int | None = None,
                              description: str | None = None, buggy_code: str | None = None,
                              fixed_code: str | None = None) -> int:
        row = self.get_program(dataset_id, external_id, user_id=user_id)
        if row:
            return row["program_id"]
        return self.add_program(
            dataset_id=dataset_id,
            external_id=external_id,
            language=language,
            user_id=user_id,
            description=description,
            buggy_code=buggy_code,
            fixed_code=fixed_code,
        )

    def ensure_project_record(self, project_path: str | Path, external_id: str,
                              language: str = "Python", source_code: str | None = None,
                              user_id: int | None = None) -> tuple[int, int]:
        user_id = self._resolve_user_id(user_id)
        project_path = Path(project_path).expanduser().resolve()
        dataset_name = f"workspace-{hashlib.sha1(str(project_path).encode('utf-8')).hexdigest()[:12]}"
        dataset_id = self.get_or_create_dataset(
            dataset_name,
            "Mixed",
            user_id=user_id,
            version="local",
            source_url=str(project_path),
        )
        program_id = self.get_or_create_program(
            dataset_id,
            external_id=external_id,
            language=language,
            user_id=user_id,
            description=str(project_path),
            buggy_code=source_code,
        )
        return dataset_id, program_id

    # ------------------------------------------------------------------
    # 2. Program
    # ------------------------------------------------------------------
    def add_program(self, dataset_id: int, external_id: str, language: str,
                    description: str | None = None, buggy_code: str | None = None,
                    fixed_code: str | None = None, user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        scoped_external_id = f"u{user_id}:{external_id}"
        return self._insert("Program", user_id=user_id, dataset_id=dataset_id,
                            external_id=scoped_external_id, language=language,
                            description=description, buggy_code=buggy_code,
                            fixed_code=fixed_code)

    def get_program(self, dataset_id: int, external_id: str, user_id: int | None = None) -> dict | None:
        user_id = self._resolve_user_id(user_id)
        scoped_external_id = f"u{user_id}:{external_id}"
        return self._fetchone(
            "SELECT * FROM Program WHERE dataset_id=? AND external_id=? AND user_id=?",
            (dataset_id, scoped_external_id, user_id))

    def list_programs(self, dataset_id: int, user_id: int | None = None) -> list[dict]:
        user_id = self._resolve_user_id(user_id)
        return self._fetchall("SELECT * FROM Program WHERE dataset_id=? AND user_id=?",
                              (dataset_id, user_id))

    # ------------------------------------------------------------------
    # 3. Requirement
    # ------------------------------------------------------------------
    def add_requirement(self, program_id: int, req_text: str,
                        req_type: str = "functional", user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert("Requirement", user_id=user_id, program_id=program_id,
                            req_text=req_text, req_type=req_type)

    def get_or_create_requirement(self, program_id: int, req_text: str,
                                   req_type: str = "functional", user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        row = self._fetchone(
            "SELECT * FROM Requirement WHERE program_id=? AND req_text=? AND req_type=? AND user_id=?",
            (program_id, req_text, req_type, user_id),
        )
        if row:
            return row["req_id"]
        return self.add_requirement(program_id, req_text, req_type=req_type, user_id=user_id)

    def get_requirements(self, program_id: int) -> list[dict]:
        return self._fetchall(
            "SELECT * FROM Requirement WHERE program_id=?", (program_id,))

    # ------------------------------------------------------------------
    # 4. EvaluationRecord
    # ------------------------------------------------------------------
    def add_evaluation(self, program_id: int, module: str,
                       prediction: int, ground_truth: int,
                       precision_score: float | None = None,
                       recall_score: float | None = None,
                       f1_score: float | None = None,
                       runtime_sec: float | None = None,
                       user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert(
            "EvaluationRecord",
            user_id=user_id,
            program_id=program_id, module=module,
            prediction=prediction, ground_truth=ground_truth,
            precision_score=precision_score, recall_score=recall_score,
            f1_score=f1_score, runtime_sec=runtime_sec)

    def get_evaluation(self, record_id: int) -> dict | None:
        return self._fetchone(
            "SELECT * FROM EvaluationRecord WHERE record_id=?", (record_id,))

    def list_evaluations(self, program_id: int | None = None,
                         module: str | None = None) -> list[dict]:
        conds, params = [], []
        if program_id: conds.append("program_id=?");  params.append(program_id)
        if module:     conds.append("module=?");       params.append(module)
        where = ("WHERE " + " AND ".join(conds)) if conds else ""
        return self._fetchall(f"SELECT * FROM EvaluationRecord {where}", params)

    # ------------------------------------------------------------------
    # 5. ExplanationTrace
    # ------------------------------------------------------------------
    def add_trace(self, module: str,
                  record_id: int | None = None,
                  hypothesis_chain: list | None = None,
                  confidence_score: float | None = None,
                  patch_diff: str | None = None,
                  eqs_rating: float | None = None,
                  html_report_path: str | None = None,
                  user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert(
            "ExplanationTrace",
            user_id=user_id,
            record_id=record_id,
            module=module,
            hypothesis_chain=json.dumps(hypothesis_chain) if hypothesis_chain else None,
            confidence_score=confidence_score,
            patch_diff=patch_diff,
            eqs_rating=eqs_rating,
            html_report_path=html_report_path)

    def get_trace(self, trace_id: int) -> dict | None:
        row = self._fetchone(
            "SELECT * FROM ExplanationTrace WHERE trace_id=?", (trace_id,))
        if row and row.get("hypothesis_chain"):
            row["hypothesis_chain"] = json.loads(row["hypothesis_chain"])
        return row

    # ------------------------------------------------------------------
    # 6. RequirementTrace
    # ------------------------------------------------------------------
    def add_req_trace(self, trace_id: int, req_id: int,
                      conformance_score: float | None = None,
                      semantic_match: int | None = None,
                      rationale: str | None = None,
                      user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert(
            "RequirementTrace",
            user_id=user_id,
            trace_id=trace_id, req_id=req_id,
            conformance_score=conformance_score,
            semantic_match=semantic_match,
            rationale=rationale)

    def get_req_traces(self, trace_id: int) -> list[dict]:
        return self._fetchall(
            "SELECT * FROM RequirementTrace WHERE trace_id=?", (trace_id,))

    # ------------------------------------------------------------------
    # 7. ComplianceReport
    # ------------------------------------------------------------------
    def add_compliance_report(self, program_id: int,
                               constraints: list | None = None,
                               violations: list | None = None,
                               compliance_score: float | None = None,
                               rationale: str | None = None,
                               html_report_path: str | None = None,
                               user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert(
            "ComplianceReport",
            user_id=user_id,
            program_id=program_id,
            constraints_json=json.dumps(constraints) if constraints else None,
            violations_json=json.dumps(violations) if violations else None,
            compliance_score=compliance_score,
            rationale=rationale,
            html_report_path=html_report_path)

    def get_compliance_report(self, report_id: int) -> dict | None:
        row = self._fetchone(
            "SELECT * FROM ComplianceReport WHERE report_id=?", (report_id,))
        if row:
            if row.get("constraints_json"):
                row["constraints"] = json.loads(row["constraints_json"])
            if row.get("violations_json"):
                row["violations"]  = json.loads(row["violations_json"])
        return row

    # ------------------------------------------------------------------
    # 8. Participant
    # ------------------------------------------------------------------
    def add_participant(self, participant_code: str,
                        years_experience: int | None = None,
                        primary_language: str | None = None,
                        tool_familiarity: str = "none",
                        user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert(
            "Participant",
            user_id=user_id,
            participant_code=participant_code,
            years_experience=years_experience,
            primary_language=primary_language,
            tool_familiarity=tool_familiarity)

    def get_participant(self, code: str, user_id: int | None = None) -> dict | None:
        user_id = self._resolve_user_id(user_id)
        return self._fetchone(
            "SELECT * FROM Participant WHERE participant_code=? AND user_id=?", (code, user_id))

    def get_or_create_participant(self, participant_code: str,
                                  years_experience: int | None = None,
                                  primary_language: str | None = None,
                                  tool_familiarity: str = 'basic',
                                  user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        row = self.get_participant(participant_code, user_id=user_id)
        if row:
            return row['participant_id']
        return self.add_participant(
            participant_code=participant_code,
            years_experience=years_experience,
            primary_language=primary_language,
            tool_familiarity=tool_familiarity,
            user_id=user_id,
        )

    def list_participants(self, user_id: int | None = None) -> list[dict]:
        user_id = self._resolve_user_id(user_id)
        return self._fetchall("SELECT * FROM Participant WHERE user_id=? ORDER BY participant_code", (user_id,))

    # ------------------------------------------------------------------
    # 9. StudyTask
    # ------------------------------------------------------------------
    def add_task(self, task_code: str, description: str,
                 difficulty: str = "medium",
                 user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert("StudyTask", user_id=user_id, task_code=task_code,
                            description=description, difficulty=difficulty)

    def get_task(self, task_code: str, user_id: int | None = None) -> dict | None:
        user_id = self._resolve_user_id(user_id)
        return self._fetchone(
            "SELECT * FROM StudyTask WHERE task_code=? AND user_id=?", (task_code, user_id))

    def get_or_create_task(self, task_code: str, description: str,
                           difficulty: str = 'medium',
                           user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        row = self.get_task(task_code, user_id=user_id)
        if row:
            return row['task_id']
        return self.add_task(task_code, description, difficulty=difficulty, user_id=user_id)

    def seed_tasks(self):
        """Insert the three standard user-study tasks if not already present."""
        tasks = [
            ("T1_easy",    "Identify a simple off-by-one error in a Python loop.", "easy"),
            ("T2_medium",  "Validate a function against three natural-language requirements.", "medium"),
            ("T3_complex", "Debug a multi-method Java class with two interacting faults.", "complex"),
        ]
        for code, desc, diff in tasks:
            if not self.get_task(code, user_id=None):
                self.add_task(code, desc, diff, user_id=None)

    # ------------------------------------------------------------------
    # 10. UserStudyRecord
    # ------------------------------------------------------------------
    def add_study_record(self, participant_id: int, task_id: int,
                         condition: str,
                         time_on_task: float | None = None,
                         correctness: int | None = None,
                         sus_score: float | None = None,
                         eqs_score: float | None = None,
                         eqq_clarity: int | None = None,
                         eqq_accuracy: int | None = None,
                         eqq_completeness: int | None = None,
                         eqq_usefulness: int | None = None,
                         user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert(
            "UserStudyRecord",
            user_id=user_id,
            participant_id=participant_id, task_id=task_id,
            condition=condition, time_on_task=time_on_task,
            correctness=correctness, sus_score=sus_score,
            eqs_score=eqs_score, eqq_clarity=eqq_clarity,
            eqq_accuracy=eqq_accuracy, eqq_completeness=eqq_completeness,
            eqq_usefulness=eqq_usefulness)

    def upsert_study_record(self, participant_id: int, task_id: int,
                            condition: str,
                            time_on_task: float | None = None,
                            correctness: int | None = None,
                            sus_score: float | None = None,
                            eqs_score: float | None = None,
                            eqq_clarity: int | None = None,
                            eqq_accuracy: int | None = None,
                            eqq_completeness: int | None = None,
                            eqq_usefulness: int | None = None,
                            user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        existing = self._fetchone(
            """
            SELECT study_id FROM UserStudyRecord
            WHERE participant_id=? AND task_id=? AND condition=? AND user_id=?
            """,
            (participant_id, task_id, condition, user_id),
        )
        if existing:
            self.conn.execute(
                """
                UPDATE UserStudyRecord
                SET time_on_task=?, correctness=?, sus_score=?, eqs_score=?,
                    eqq_clarity=?, eqq_accuracy=?, eqq_completeness=?, eqq_usefulness=?,
                    recorded_at=datetime('now')
                WHERE study_id=?
                """,
                (
                    time_on_task,
                    correctness,
                    sus_score,
                    eqs_score,
                    eqq_clarity,
                    eqq_accuracy,
                    eqq_completeness,
                    eqq_usefulness,
                    existing['study_id'],
                ),
            )
            self.conn.commit()
            return int(existing['study_id'])

        return self.add_study_record(
            participant_id=participant_id,
            task_id=task_id,
            condition=condition,
            time_on_task=time_on_task,
            correctness=correctness,
            sus_score=sus_score,
            eqs_score=eqs_score,
            eqq_clarity=eqq_clarity,
            eqq_accuracy=eqq_accuracy,
            eqq_completeness=eqq_completeness,
            eqq_usefulness=eqq_usefulness,
            user_id=user_id,
        )

    def record_run_feedback(self,
                            run_token: str,
                            condition: str = 'explainllm',
                            participant_code: str | None = None,
                            years_experience: int | None = None,
                            primary_language: str | None = 'Python',
                            time_on_task: float | None = None,
                            correctness: int | None = None,
                            sus_score: float | None = None,
                            eqq_clarity: int | None = None,
                            eqq_accuracy: int | None = None,
                            eqq_completeness: int | None = None,
                            eqq_usefulness: int | None = None,
                            user_id: int | None = None) -> dict:
        user_id = self._resolve_user_id(user_id)
        safe_token = re.sub(r'[^A-Za-z0-9_.-]+', '_', run_token)[:80] or datetime.utcnow().strftime('%Y%m%d%H%M%S')
        participant_code = participant_code or f'U{user_id:03d}'
        participant_id = self.get_or_create_participant(
            participant_code=participant_code,
            years_experience=years_experience,
            primary_language=primary_language,
            tool_familiarity='basic',
            user_id=user_id,
        )
        task_id = self.get_or_create_task(
            task_code=f'RUN_{safe_token}',
            description=f'Post-run feedback for run {safe_token}',
            difficulty='medium',
            user_id=user_id,
        )
        eqs_score = None
        if all(v is not None for v in [eqq_clarity, eqq_accuracy, eqq_completeness, eqq_usefulness]):
            eqs_score = round((eqq_clarity + eqq_accuracy + eqq_completeness + eqq_usefulness) / 4.0, 2)

        study_id = self.upsert_study_record(
            participant_id=participant_id,
            task_id=task_id,
            condition=condition,
            time_on_task=time_on_task,
            correctness=correctness,
            sus_score=sus_score,
            eqs_score=eqs_score,
            eqq_clarity=eqq_clarity,
            eqq_accuracy=eqq_accuracy,
            eqq_completeness=eqq_completeness,
            eqq_usefulness=eqq_usefulness,
            user_id=user_id,
        )
        return {
            'study_id': study_id,
            'participant_id': participant_id,
            'task_id': task_id,
            'eqs_score': eqs_score,
        }

    def get_study_records(self, participant_id: int | None = None) -> list[dict]:
        if participant_id:
            return self._fetchall(
                "SELECT * FROM UserStudyRecord WHERE participant_id=?",
                (participant_id,))
        return self._fetchall("SELECT * FROM UserStudyRecord")

    # ------------------------------------------------------------------
    # 11. InterviewRecord
    # ------------------------------------------------------------------
    def add_interview(self, participant_id: int, question_num: int,
                      theme: str | None = None, summary: str | None = None,
                      cohen_kappa: float | None = None,
                      user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert(
            "InterviewRecord",
            user_id=user_id,
            participant_id=participant_id, question_num=question_num,
            theme=theme, summary=summary, cohen_kappa=cohen_kappa)

    def get_interview(self, participant_id: int) -> list[dict]:
        return self._fetchall(
            "SELECT * FROM InterviewRecord WHERE participant_id=? ORDER BY question_num",
            (participant_id,))

    # ------------------------------------------------------------------
    # 12. BaselineComparison
    # ------------------------------------------------------------------
    def add_baseline_cmp(self, program_id: int, baseline_tool: str,
                         baseline_f1: float, framework_f1: float,
                         notes: str | None = None,
                         user_id: int | None = None) -> int:
        user_id = self._resolve_user_id(user_id)
        return self._insert(
            "BaselineComparison",
            user_id=user_id,
            program_id=program_id, baseline_tool=baseline_tool,
            baseline_f1=baseline_f1, framework_f1=framework_f1,
            notes=notes)

    # ------------------------------------------------------------------
    # Reporting views
    # ------------------------------------------------------------------
    def module_performance(self) -> list[dict]:
        return self._fetchall("SELECT * FROM v_module_performance")

    def usability_summary(self) -> list[dict]:
        return self._fetchall("SELECT * FROM v_usability_summary")

    def req_conformance(self) -> list[dict]:
        return self._fetchall("SELECT * FROM v_req_conformance")

    def _validation_reasoning_summary(self, validation_report: dict) -> str | None:
        summary = validation_report.get("reasoning_summary")
        if isinstance(summary, str) and summary.strip():
            return summary.strip()

        reasoning_trace = validation_report.get("reasoning_trace")
        if isinstance(reasoning_trace, str) and reasoning_trace.strip():
            return reasoning_trace.strip()

        if isinstance(reasoning_trace, list) and reasoning_trace:
            parts: list[str] = []
            for step in reasoning_trace:
                if not isinstance(step, dict):
                    continue
                step_name = str(step.get("step", "Step")).strip()
                analysis = str(step.get("analysis", "")).strip()
                impact = str(step.get("impact_on_score", "")).strip()
                chunk = step_name
                if analysis:
                    chunk += f": {analysis}"
                if impact:
                    chunk += f" ({impact})"
                parts.append(chunk)
            if parts:
                return " ".join(parts)

        return None

    def save_validation_run(self, project_path: str | Path, requirement: str,
                            source_code: str, record_id: str,
                            validation_report: dict,
                            html_report_path: str | Path | None = None,
                            user_id: int | None = None) -> dict:
        user_id = self._resolve_user_id(user_id)
        dataset_id, program_id = self.ensure_project_record(
            project_path=project_path,
            external_id=record_id,
            language="Python",
            source_code=source_code,
            user_id=user_id,
        )
        req_id = self.get_or_create_requirement(program_id, requirement, req_type="functional", user_id=user_id)
        evaluation_id = self.add_evaluation(
            program_id=program_id,
            module='validation',
            prediction=1 if float(validation_report.get('conformance_score', 0.0) or 0.0) >= 0.5 else 0,
            ground_truth=1,
            precision_score=validation_report.get('conformance_score'),
            recall_score=validation_report.get('embedding_similarity'),
            f1_score=validation_report.get('conformance_score'),
            user_id=user_id,
        )
        reasoning_summary = self._validation_reasoning_summary(validation_report)
        trace_id = self.add_trace(
            module="validation",
            record_id=evaluation_id,
            hypothesis_chain=validation_report.get("reasoning_trace", []) or [{
                "record_id": record_id,
                "embedding_similarity": validation_report.get("embedding_similarity"),
                "artifacts_found": validation_report.get("artifacts_found", []),
                "verdict": validation_report.get("verdict"),
                "evidence": validation_report.get("evidence", []),
                "missing_behaviours": validation_report.get("missing_behaviours", []),
                "reasoning_summary": reasoning_summary,
            }],
            confidence_score=validation_report.get("conformance_score"),
            html_report_path=str(html_report_path) if html_report_path else None,
            user_id=user_id,
        )
        self.add_req_trace(
            trace_id,
            req_id,
            conformance_score=validation_report.get("conformance_score"),
            semantic_match=1 if validation_report.get("verdict") == "SATISFIED" else 0,
            rationale=reasoning_summary,
            user_id=user_id,
        )
        self.add_compliance_report(
            program_id=program_id,
            constraints=[{"requirement": requirement}],
            violations=validation_report.get("missing_behaviours", []),
            compliance_score=validation_report.get("conformance_score"),
            rationale=reasoning_summary,
            html_report_path=str(html_report_path) if html_report_path else None,
            user_id=user_id,
        )
        return {
            "dataset_id": dataset_id,
            "program_id": program_id,
            "evaluation_id": evaluation_id,
            "req_id": req_id,
            "trace_id": trace_id,
        }

    def save_debug_run(self, project_path: str | Path, source_code: str,
                       record_id: str, debug_report: dict,
                       html_report_path: str | Path | None = None,
                       user_id: int | None = None) -> dict:
        user_id = self._resolve_user_id(user_id)
        dataset_id, program_id = self.ensure_project_record(
            project_path=project_path,
            external_id=record_id,
            language="Python",
            source_code=source_code,
            user_id=user_id,
        )
        evaluation_id = self.add_evaluation(
            program_id=program_id,
            module='debugging',
            prediction=1 if debug_report.get('patch_verified') else 0,
            ground_truth=1,
            precision_score=debug_report.get('confidence'),
            recall_score=debug_report.get('confidence'),
            f1_score=debug_report.get('confidence'),
            user_id=user_id,
        )
        trace_id = self.add_trace(
            module="debugging",
            record_id=evaluation_id,
            hypothesis_chain=debug_report.get("reasoning_trace", []),
            confidence_score=debug_report.get("confidence"),
            patch_diff=debug_report.get("patch"),
            html_report_path=str(html_report_path) if html_report_path else None,
            user_id=user_id,
        )
        return {
            "dataset_id": dataset_id,
            "program_id": program_id,
            "evaluation_id": evaluation_id,
            "trace_id": trace_id,
        }

    def save_compliance_run(self, project_path: str | Path, source_code: str,
                            record_id: str, compliance_report: dict,
                            html_report_path: str | Path | None = None,
                            user_id: int | None = None) -> dict:
        user_id = self._resolve_user_id(user_id)
        dataset_id, program_id = self.ensure_project_record(
            project_path=project_path,
            external_id=record_id,
            language='Python',
            source_code=source_code,
            user_id=user_id,
        )
        score = float(compliance_report.get('compliance_score', 0.0) or 0.0)
        evaluation_id = self.add_evaluation(
            program_id=program_id,
            module='compliance',
            prediction=1 if score >= 0.8 else 0,
            ground_truth=1,
            precision_score=score,
            recall_score=score,
            f1_score=score,
            user_id=user_id,
        )
        trace_id = self.add_trace(
            module='compliance',
            record_id=evaluation_id,
            hypothesis_chain=compliance_report.get('reasoning_trace', []),
            confidence_score=score,
            html_report_path=str(html_report_path) if html_report_path else None,
            user_id=user_id,
        )
        report_id = self.add_compliance_report(
            program_id=program_id,
            constraints=compliance_report.get('constraints', []),
            violations=compliance_report.get('violations', []),
            compliance_score=score,
            rationale=compliance_report.get('rationale'),
            html_report_path=str(html_report_path) if html_report_path else None,
            user_id=user_id,
        )
        return {
            'dataset_id': dataset_id,
            'program_id': program_id,
            'evaluation_id': evaluation_id,
            'trace_id': trace_id,
            'report_id': report_id,
        }
