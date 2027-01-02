"""Per-project SQLite WAL storage engine enforcing SE-R3 & SM-R1..SM-R3 invariants.

Invariants:
- Every project owns a physically isolated SQLite file: <data_root>/core/<slug>/eval.sqlite
- Every connection enables: journal_mode=WAL, synchronous=NORMAL, busy_timeout=5000, foreign_keys=ON
- Schema DDL runs once per database initialization, never on read paths
- Thread-local connection reuse per project DB path
- Zero external network or subprocess I/O inside BEGIN IMMEDIATE write transactions
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import os
import pathlib
import secrets
import sqlite3
import threading
import time
from typing import Any

from opl_eval_core.models import (
    L2_SCHEMA_VERSION,
    ValidationError,
    compute_case_order,
    compute_subset_assignments,
    validate_slug,
)

SESSION_TTL_MS = 14 * 24 * 3600 * 1000  # 14 days for clinical longitudinal grading
ADMIN_SESSION_TTL_MS = 12 * 3600 * 1000  # 12 hours for project admin sessions

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS project_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS raters (
    rater_anon_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL DEFAULT '',
    affiliation TEXT NOT NULL DEFAULT '',
    rater_group TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    token_sha256 TEXT NOT NULL UNIQUE,
    short_code TEXT NOT NULL UNIQUE,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_raters_email ON raters(email);

CREATE TABLE IF NOT EXISTS sessions (
    session_sha256 TEXT PRIMARY KEY,
    rater_anon_id TEXT NOT NULL REFERENCES raters(rater_anon_id) ON DELETE CASCADE,
    created_at_ms INTEGER NOT NULL,
    expires_at_ms INTEGER NOT NULL,
    last_seen_at_ms INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_rater ON sessions(rater_anon_id);

CREATE TABLE IF NOT EXISTS admin_sessions (
    session_sha256 TEXT PRIMARY KEY,
    created_at_ms INTEGER NOT NULL,
    expires_at_ms INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS case_opens (
    rater_anon_id TEXT NOT NULL REFERENCES raters(rater_anon_id) ON DELETE CASCADE,
    case_id TEXT NOT NULL,
    first_opened_ms INTEGER NOT NULL,
    last_opened_ms INTEGER NOT NULL,
    accumulated_ms INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (rater_anon_id, case_id)
);

CREATE TABLE IF NOT EXISTS submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rater_anon_id TEXT NOT NULL REFERENCES raters(rater_anon_id) ON DELETE CASCADE,
    case_id TEXT NOT NULL,
    rubric_version TEXT NOT NULL,
    arm_order_json TEXT NOT NULL,
    responses_json TEXT NOT NULL,
    duration_ms INTEGER NOT NULL CHECK(duration_ms > 0),
    submitted_at TEXT NOT NULL,
    submission_epoch INTEGER NOT NULL DEFAULT 1,
    UNIQUE(rater_anon_id, case_id)
);
CREATE INDEX IF NOT EXISTS idx_submissions_case ON submissions(case_id);
CREATE INDEX IF NOT EXISTS idx_submissions_rater ON submissions(rater_anon_id);

CREATE TABLE IF NOT EXISTS rater_assignments (
    rater_anon_id TEXT NOT NULL REFERENCES raters(rater_anon_id) ON DELETE CASCADE,
    case_id TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (rater_anon_id, case_id)
);
CREATE INDEX IF NOT EXISTS idx_rater_assignments_case ON rater_assignments(case_id);
"""


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _utc_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now_ms() -> int:
    return int(time.time() * 1000)


def _configure_connection(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")


class ProjectDB:
    """Thread-safe connection-reusing SQLite WAL store for a single project slug."""

    def __init__(self, slug: str, db_path: pathlib.Path) -> None:
        self.slug = validate_slug(slug)
        self.db_path = db_path
        self._local = threading.local()
        self._all_conns_lock = threading.Lock()
        self._all_conns: list[sqlite3.Connection] = []
        self._init_once()

    def _init_once(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=5.0, isolation_level=None, check_same_thread=False)
        try:
            _configure_connection(conn)
            conn.executescript(SCHEMA_SQL)
            _configure_connection(conn)
            conn.execute("BEGIN IMMEDIATE;")
            try:
                row = conn.execute("SELECT value FROM project_meta WHERE key = 'project_salt'").fetchone()
                if row is None:
                    conn.execute(
                        "INSERT INTO project_meta(key, value) VALUES ('project_salt', ?), ('created_at', ?)",
                        (secrets.token_hex(32), _utc_iso()),
                    )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
        finally:
            conn.close()

    def _conn(self) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.db_path), timeout=5.0, isolation_level=None, check_same_thread=False)
            _configure_connection(conn)
            self._local.conn = conn
            with self._all_conns_lock:
                self._all_conns.append(conn)
        return conn

    def close_all(self) -> None:
        with self._all_conns_lock:
            conns = list(self._all_conns)
            self._all_conns.clear()
        for c in conns:
            try:
                c.close()
            except Exception:
                pass

    def get_project_salt(self) -> str:
        row = self._conn().execute("SELECT value FROM project_meta WHERE key = 'project_salt'").fetchone()
        if row is None:
            raise RuntimeError(f"Missing project_salt in {self.db_path}")
        return str(row["value"])

    def verify_pragmas(self) -> dict[str, Any]:
        conn = self._conn()
        jm = str(conn.execute("PRAGMA journal_mode;").fetchone()[0]).lower()
        sync = int(conn.execute("PRAGMA synchronous;").fetchone()[0])
        bt = int(conn.execute("PRAGMA busy_timeout;").fetchone()[0])
        fk = int(conn.execute("PRAGMA foreign_keys;").fetchone()[0])
        return {
            "journal_mode": jm,
            "synchronous": sync,
            "busy_timeout": bt,
            "foreign_keys": fk,
        }

    def import_raters_csv(self, csv_text: str, rotate_existing_tokens: bool = False) -> list[dict[str, str]]:
        """Import raters.csv (rater_anon_id,display_name,affiliation,group,email) and issue Magic Link tokens."""
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        if not reader.fieldnames or "rater_anon_id" not in reader.fieldnames:
            raise ValidationError("raters.csv must include header with 'rater_anon_id'")

        prepared: list[dict[str, str]] = []
        seen_ids: set[str] = set()
        for idx, row in enumerate(reader, start=1):
            anon_id = str(row.get("rater_anon_id") or "").strip()
            if not anon_id or len(anon_id) > 64:
                raise ValidationError(f"raters.csv row {idx} invalid rater_anon_id {anon_id!r}")
            if anon_id in seen_ids:
                raise ValidationError(f"raters.csv duplicate rater_anon_id {anon_id!r}")
            seen_ids.add(anon_id)
            raw_token = secrets.token_urlsafe(24)
            short_code = f"{anon_id}-{secrets.token_hex(3).upper()}"
            raw_assigned = str(row.get("assigned_cases") or "").strip()
            assigned_list = [tok.strip() for tok in raw_assigned.replace(";", "|").split("|") if tok.strip()] if raw_assigned else []
            prepared.append(
                {
                    "rater_anon_id": anon_id,
                    "display_name": str(row.get("display_name") or "").strip(),
                    "affiliation": str(row.get("affiliation") or "").strip(),
                    "rater_group": str(row.get("group") or "").strip(),
                    "email": str(row.get("email") or "").strip().lower(),
                    "raw_token": raw_token,
                    "token_sha256": _sha256_hex(raw_token),
                    "short_code": short_code,
                    "assigned_cases": assigned_list,
                    "created_at": _utc_iso(),
                }
            )
        if not prepared:
            raise ValidationError("raters.csv contains 0 rater rows")

        issued: list[dict[str, str]] = []
        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE;")
        try:
            for item in prepared:
                existing = conn.execute(
                    "SELECT rater_anon_id, short_code FROM raters WHERE rater_anon_id = ?",
                    (item["rater_anon_id"],),
                ).fetchone()
                if existing is None:
                    conn.execute(
                        """
                        INSERT INTO raters(
                            rater_anon_id, display_name, affiliation, rater_group, email,
                            token_sha256, short_code, active, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                        """,
                        (
                            item["rater_anon_id"],
                            item["display_name"],
                            item["affiliation"],
                            item["rater_group"],
                            item["email"],
                            item["token_sha256"],
                            item["short_code"],
                            item["created_at"],
                        ),
                    )
                    issued.append(
                        {
                            "rater_anon_id": item["rater_anon_id"],
                            "group": item["rater_group"],
                            "magic_token": item["raw_token"],
                            "short_code": item["short_code"],
                        }
                    )
                elif rotate_existing_tokens:
                    conn.execute(
                        """
                        UPDATE raters
                           SET display_name = ?, affiliation = ?, rater_group = ?, email = ?,
                               token_sha256 = ?, short_code = ?, active = 1
                         WHERE rater_anon_id = ?
                        """,
                        (
                            item["display_name"],
                            item["affiliation"],
                            item["rater_group"],
                            item["email"],
                            item["token_sha256"],
                            item["short_code"],
                            item["rater_anon_id"],
                        ),
                    )
                    conn.execute(
                        "DELETE FROM sessions WHERE rater_anon_id = ?",
                        (item["rater_anon_id"],),
                    )
                    issued.append(
                        {
                            "rater_anon_id": item["rater_anon_id"],
                            "group": item["rater_group"],
                            "magic_token": item["raw_token"],
                            "short_code": item["short_code"],
                        }
                    )
                else:
                    conn.execute(
                        """
                        UPDATE raters
                           SET display_name = ?, affiliation = ?, rater_group = ?, email = ?, active = 1
                         WHERE rater_anon_id = ?
                        """,
                        (
                            item["display_name"],
                            item["affiliation"],
                            item["rater_group"],
                            item["email"],
                            item["rater_anon_id"],
                        ),
                    )
                    issued.append(
                        {
                            "rater_anon_id": item["rater_anon_id"],
                            "group": item["rater_group"],
                            "magic_token": "(unchanged; pass rotate=true to rotate)",
                            "short_code": str(existing["short_code"]),
                        }
                    )
                if item["assigned_cases"]:
                    # Preserve already submitted case links while replacing unsubmitted explicit assignments
                    existing_sub_rows = conn.execute(
                        "SELECT case_id FROM submissions WHERE rater_anon_id = ?",
                        (item["rater_anon_id"],),
                    ).fetchall()
                    merged_cases = list(dict.fromkeys([*item["assigned_cases"], *(str(r["case_id"]) for r in existing_sub_rows)]))
                    conn.execute("DELETE FROM rater_assignments WHERE rater_anon_id = ?", (item["rater_anon_id"],))
                    for pos, cid in enumerate(merged_cases):
                        conn.execute(
                            "INSERT OR IGNORE INTO rater_assignments(rater_anon_id, case_id, position) VALUES (?, ?, ?)",
                            (item["rater_anon_id"], cid, pos),
                        )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        return issued

    def authenticate_magic_token(self, raw_token: str) -> tuple[str, str] | None:
        """Verify opaque magic token and create a new isolated session. Returns (session_token, rater_anon_id)."""
        if not raw_token or len(raw_token) > 256:
            return None
        tok_hash = _sha256_hex(raw_token.strip())
        now = _now_ms()
        raw_sid = secrets.token_urlsafe(32)
        sid_hash = _sha256_hex(raw_sid)

        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute(
                "SELECT rater_anon_id FROM raters WHERE token_sha256 = ? AND active = 1",
                (tok_hash,),
            ).fetchone()
            if row is None:
                conn.execute("ROLLBACK;")
                return None
            anon_id = str(row["rater_anon_id"])
            conn.execute(
                """
                INSERT INTO sessions(session_sha256, rater_anon_id, created_at_ms, expires_at_ms, last_seen_at_ms)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sid_hash, anon_id, now, now + SESSION_TTL_MS, now),
            )
            conn.execute("COMMIT;")
            return raw_sid, anon_id
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    def authenticate_short_code(self, short_code: str) -> tuple[str, str] | None:
        code = short_code.strip()
        if not code or len(code) > 128:
            return None
        now = _now_ms()
        raw_sid = secrets.token_urlsafe(32)
        sid_hash = _sha256_hex(raw_sid)

        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute(
                "SELECT rater_anon_id FROM raters WHERE short_code = ? AND active = 1",
                (code,),
            ).fetchone()
            if row is None:
                conn.execute("ROLLBACK;")
                return None
            anon_id = str(row["rater_anon_id"])
            conn.execute(
                """
                INSERT INTO sessions(session_sha256, rater_anon_id, created_at_ms, expires_at_ms, last_seen_at_ms)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sid_hash, anon_id, now, now + SESSION_TTL_MS, now),
            )
            conn.execute("COMMIT;")
            return raw_sid, anon_id
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    def verify_session(self, raw_session_token: str | None) -> dict[str, str] | None:
        if not raw_session_token or len(raw_session_token) > 256:
            return None
        sid_hash = _sha256_hex(raw_session_token)
        now = _now_ms()
        row = self._conn().execute(
            """
            SELECT s.rater_anon_id, r.rater_group
              FROM sessions s
              JOIN raters r ON r.rater_anon_id = s.rater_anon_id
             WHERE s.session_sha256 = ?
               AND s.expires_at_ms > ?
               AND r.active = 1
            """,
            (sid_hash, now),
        ).fetchone()
        if row is None:
            return None
        return {
            "rater_anon_id": str(row["rater_anon_id"]),
            "group": str(row["rater_group"]),
        }

    def destroy_session(self, raw_session_token: str | None) -> None:
        if not raw_session_token:
            return
        sid_hash = _sha256_hex(raw_session_token)
        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute("DELETE FROM sessions WHERE session_sha256 = ?", (sid_hash,))
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    def create_admin_session(self, ttl_ms: int = ADMIN_SESSION_TTL_MS) -> str:
        """Issue an opaque random admin session token, storing only SHA-256 hash + 12h expiry in SQLite."""
        now = _now_ms()
        raw_sid = secrets.token_urlsafe(32)
        sid_hash = _sha256_hex(raw_sid)
        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute("DELETE FROM admin_sessions WHERE expires_at_ms <= ?", (now,))
            conn.execute(
                "INSERT INTO admin_sessions(session_sha256, created_at_ms, expires_at_ms) VALUES (?, ?, ?)",
                (sid_hash, now, now + ttl_ms),
            )
            conn.execute("COMMIT;")
            return raw_sid
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    def verify_admin_session(self, raw_session_token: str | None) -> bool:
        if not raw_session_token or len(raw_session_token) > 256:
            return False
        sid_hash = _sha256_hex(raw_session_token)
        now = _now_ms()
        row = self._conn().execute(
            "SELECT 1 FROM admin_sessions WHERE session_sha256 = ? AND expires_at_ms > ?",
            (sid_hash, now),
        ).fetchone()
        return row is not None

    def destroy_admin_session(self, raw_session_token: str | None) -> None:
        if not raw_session_token or len(raw_session_token) > 256:
            return
        sid_hash = _sha256_hex(raw_session_token)
        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute("DELETE FROM admin_sessions WHERE session_sha256 = ?", (sid_hash,))
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    def record_case_open(self, rater_anon_id: str, case_id: str) -> int:
        now = _now_ms()
        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute(
                "SELECT first_opened_ms FROM case_opens WHERE rater_anon_id = ? AND case_id = ?",
                (rater_anon_id, case_id),
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO case_opens(rater_anon_id, case_id, first_opened_ms, last_opened_ms, accumulated_ms)
                    VALUES (?, ?, ?, ?, 0)
                    """,
                    (rater_anon_id, case_id, now, now),
                )
                first_ms = now
            else:
                first_ms = int(row["first_opened_ms"])
                conn.execute(
                    "UPDATE case_opens SET last_opened_ms = ? WHERE rater_anon_id = ? AND case_id = ?",
                    (now, rater_anon_id, case_id),
                )
            conn.execute("COMMIT;")
            return first_ms
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    def upsert_submission(
        self,
        *,
        rater_anon_id: str,
        case_id: str,
        rubric_version: str,
        arm_order: list[str],
        canonical_responses: dict[str, Any],
        client_duration_ms: int | None,
    ) -> dict[str, Any]:
        now_ms = _now_ms()
        submitted_at = _utc_iso()
        arm_order_json = json.dumps(arm_order, ensure_ascii=False, separators=(",", ":"))
        responses_json = json.dumps(canonical_responses, ensure_ascii=False, separators=(",", ":"))

        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE;")
        try:
            open_row = conn.execute(
                "SELECT first_opened_ms FROM case_opens WHERE rater_anon_id = ? AND case_id = ?",
                (rater_anon_id, case_id),
            ).fetchone()
            prev_sub = conn.execute(
                "SELECT duration_ms, submission_epoch FROM submissions WHERE rater_anon_id = ? AND case_id = ?",
                (rater_anon_id, case_id),
            ).fetchone()

            server_elapsed = max(1, now_ms - int(open_row["first_opened_ms"])) if open_row else 0
            raw_client = int(client_duration_ms) if isinstance(client_duration_ms, (int, float)) else 0
            if raw_client > 0 and server_elapsed > 0:
                # Guard against spoofed huge client durations while honoring genuine active dwell time
                step_ms = max(1, min(raw_client, server_elapsed + 5000))
            elif raw_client > 0:
                step_ms = max(1, min(raw_client, 3_600_000))
            elif server_elapsed > 0:
                step_ms = max(1, min(server_elapsed, 3_600_000))
            else:
                step_ms = 1

            if prev_sub is None:
                eff_duration = step_ms
                next_epoch = 1
                conn.execute(
                    """
                    INSERT INTO submissions(
                        rater_anon_id, case_id, rubric_version, arm_order_json,
                        responses_json, duration_ms, submitted_at, submission_epoch
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        rater_anon_id,
                        case_id,
                        rubric_version,
                        arm_order_json,
                        responses_json,
                        eff_duration,
                        submitted_at,
                    ),
                )
            else:
                eff_duration = max(int(prev_sub["duration_ms"]), step_ms)
                next_epoch = int(prev_sub["submission_epoch"]) + 1
                conn.execute(
                    """
                    UPDATE submissions
                       SET rubric_version = ?,
                           arm_order_json = ?,
                           responses_json = ?,
                           duration_ms = ?,
                           submitted_at = ?,
                           submission_epoch = ?
                     WHERE rater_anon_id = ? AND case_id = ?
                    """,
                    (
                        rubric_version,
                        arm_order_json,
                        responses_json,
                        eff_duration,
                        submitted_at,
                        next_epoch,
                        rater_anon_id,
                        case_id,
                    ),
                )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise

        return {
            "case_id": case_id,
            "rater_anon_id": rater_anon_id,
            "duration_ms": eff_duration,
            "submitted_at": submitted_at,
            "submission_epoch": next_epoch,
        }

    def get_rater_submissions(self, rater_anon_id: str) -> dict[str, dict[str, Any]]:
        rows = self._conn().execute(
            """
            SELECT case_id, rubric_version, arm_order_json, responses_json, duration_ms, submitted_at, submission_epoch
              FROM submissions
             WHERE rater_anon_id = ?
             ORDER BY id ASC
            """,
            (rater_anon_id,),
        ).fetchall()
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            out[str(r["case_id"])] = {
                "case_id": str(r["case_id"]),
                "rubric_version": str(r["rubric_version"]),
                "arm_order": json.loads(str(r["arm_order_json"])),
                "responses": json.loads(str(r["responses_json"])),
                "duration_ms": int(r["duration_ms"]),
                "submitted_at": str(r["submitted_at"]),
                "submission_epoch": int(r["submission_epoch"]),
            }
        return out

    def get_active_raters(self) -> list[dict[str, str]]:
        rows = self._conn().execute(
            """
            SELECT rater_anon_id, rater_group
              FROM raters
             WHERE active = 1
             ORDER BY rater_anon_id ASC
            """
        ).fetchall()
        return [{"rater_anon_id": str(r["rater_anon_id"]), "group": str(r["rater_group"])} for r in rows]

    def ensure_subset_assignments(
        self,
        all_case_ids: list[str],
        assignment_cfg: dict[str, Any],
    ) -> dict[str, list[str]]:
        """Persist balanced, non-drifting k-raters-per-case subset assignments in SQLite.

        Existing rows in rater_assignments are never wiped; only uncovered cases (below target k)
        or newly added sentinel cases are topped up incrementally.
        """
        raters_per_case = int(assignment_cfg.get("raters_per_case") or 0)
        if raters_per_case < 1 or not all_case_ids:
            return {}
        stratify = bool(assignment_cfg.get("stratify_by_group", False))
        sentinel_ids = list(assignment_cfg.get("sentinel_case_ids") or [])
        sentinel_set = set(sentinel_ids)
        case_set = set(all_case_ids)

        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE;")
        try:
            salt_row = conn.execute("SELECT value FROM project_meta WHERE key = 'project_salt'").fetchone()
            if salt_row is None:
                raise RuntimeError(f"Missing project_salt in {self.db_path}")
            salt = str(salt_row["value"])

            rater_rows = conn.execute(
                "SELECT rater_anon_id, rater_group FROM raters WHERE active = 1 ORDER BY rater_anon_id ASC"
            ).fetchall()
            raters = [{"rater_anon_id": str(r["rater_anon_id"]), "group": str(r["rater_group"])} for r in rater_rows]
            if not raters:
                conn.execute("COMMIT;")
                return {}
            rater_ids = [r["rater_anon_id"] for r in raters]
            rater_group = {r["rater_anon_id"]: r["group"] for r in raters}

            existing_rows = conn.execute(
                "SELECT rater_anon_id, case_id, position FROM rater_assignments ORDER BY rater_anon_id ASC, position ASC, case_id ASC"
            ).fetchall()
            by_rater: dict[str, list[str]] = {rid: [] for rid in rater_ids}
            by_case: dict[str, set[str]] = {cid: set() for cid in all_case_ids}
            for er in existing_rows:
                rid = str(er["rater_anon_id"])
                cid = str(er["case_id"])
                if rid in by_rater and cid in case_set:
                    if cid not in by_rater[rid]:
                        by_rater[rid].append(cid)
                    by_case[cid].add(rid)

            if not existing_rows:
                initial = compute_subset_assignments(
                    salt,
                    all_case_ids,
                    raters,
                    raters_per_case=raters_per_case,
                    stratify_by_group=stratify,
                    sentinel_case_ids=sentinel_ids,
                )
                for rid, cids in initial.items():
                    for pos, cid in enumerate(cids):
                        conn.execute(
                            "INSERT OR IGNORE INTO rater_assignments(rater_anon_id, case_id, position) VALUES (?, ?, ?)",
                            (rid, cid, pos),
                        )
                conn.execute("COMMIT;")
                return initial

            # Incremental monotonic top-up for new sentinels or newly added cases
            load = {rid: len(by_rater[rid]) for rid in rater_ids}
            target_k = min(raters_per_case, len(rater_ids))
            next_pos = {rid: len(by_rater[rid]) for rid in rater_ids}
            to_insert: list[tuple[str, str, int]] = []
            salt_bytes = salt.encode("utf-8")

            import hmac as _hmac

            for cid in all_case_ids:
                current = by_case[cid]
                if cid in sentinel_set:
                    for rid in rater_ids:
                        if rid not in current:
                            to_insert.append((rid, cid, next_pos[rid]))
                            next_pos[rid] += 1
                            by_rater[rid].append(cid)
                            current.add(rid)
                            load[rid] += 1
                    continue
                if len(current) >= target_k:
                    continue
                need = target_k - len(current)
                cands = [rid for rid in rater_ids if rid not in current]
                if stratify:
                    existing_groups = {rater_group[r] for r in current if rater_group[r]}
                    cands.sort(
                        key=lambda rid: (
                            1 if (rater_group[rid] and rater_group[rid] in existing_groups) else 0,
                            load[rid],
                            _hmac.new(salt_bytes, f"assign:{cid}:{rid}".encode("utf-8"), hashlib.sha256).digest(),
                            rid,
                        )
                    )
                else:
                    cands.sort(
                        key=lambda rid: (
                            load[rid],
                            _hmac.new(salt_bytes, f"assign:{cid}:{rid}".encode("utf-8"), hashlib.sha256).digest(),
                            rid,
                        )
                    )
                for rid in cands[:need]:
                    to_insert.append((rid, cid, next_pos[rid]))
                    next_pos[rid] += 1
                    by_rater[rid].append(cid)
                    current.add(rid)
                    load[rid] += 1

            for row in to_insert:
                conn.execute(
                    "INSERT OR IGNORE INTO rater_assignments(rater_anon_id, case_id, position) VALUES (?, ?, ?)",
                    row,
                )
            conn.execute("COMMIT;")
            return by_rater
        except Exception:
            conn.execute("ROLLBACK;")
            raise

    def get_rater_assigned_case_ids(
        self,
        rater_anon_id: str,
        all_case_ids: list[str],
        assignment_cfg: dict[str, Any] | None = None,
    ) -> list[str]:
        cfg = assignment_cfg or {}
        mode = str(cfg.get("mode") or "all")
        case_set = set(all_case_ids)
        salt = self.get_project_salt()

        if mode == "subset":
            self.ensure_subset_assignments(all_case_ids, cfg)

        rows = self._conn().execute(
            """
            SELECT case_id
              FROM rater_assignments
             WHERE rater_anon_id = ?
             ORDER BY position ASC, case_id ASC
            """,
            (rater_anon_id,),
        ).fetchall()
        explicit = [str(r["case_id"]) for r in rows if str(r["case_id"]) in case_set]

        if explicit or mode == "subset":
            sub_rows = self._conn().execute(
                "SELECT case_id FROM submissions WHERE rater_anon_id = ?",
                (rater_anon_id,),
            ).fetchall()
            merged = list(dict.fromkeys([*explicit, *(str(r["case_id"]) for r in sub_rows if str(r["case_id"]) in case_set)]))
            base_list = merged
        else:
            base_list = list(all_case_ids)

        return compute_case_order(
            salt,
            rater_anon_id,
            base_list,
            randomize=bool(cfg.get("randomize_case_order", False)),
        )

    def get_scored_case_ids(self) -> set[str]:
        rows = self._conn().execute("SELECT DISTINCT case_id FROM submissions").fetchall()
        return {str(r["case_id"]) for r in rows}

    def get_admin_progress(
        self,
        all_case_ids: list[str],
        assignment_cfg: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        cfg = assignment_cfg or {}
        if cfg.get("mode") == "subset":
            self.ensure_subset_assignments(all_case_ids, cfg)

        raters = self._conn().execute(
            """
            SELECT rater_anon_id, display_name, affiliation, rater_group, email, short_code, active, created_at
              FROM raters
             ORDER BY rater_anon_id ASC
            """
        ).fetchall()
        sub_rows = self._conn().execute(
            "SELECT rater_anon_id, case_id, duration_ms, submitted_at FROM submissions"
        ).fetchall()
        assign_rows = self._conn().execute(
            "SELECT rater_anon_id, case_id FROM rater_assignments ORDER BY position ASC, case_id ASC"
        ).fetchall()
        by_rater: dict[str, dict[str, dict[str, Any]]] = {}
        for sr in sub_rows:
            by_rater.setdefault(str(sr["rater_anon_id"]), {})[str(sr["case_id"])] = {
                "duration_ms": int(sr["duration_ms"]),
                "submitted_at": str(sr["submitted_at"]),
            }

        case_set = set(all_case_ids)
        assign_by_rater: dict[str, list[str]] = {}
        for ar in assign_rows:
            cid = str(ar["case_id"])
            if cid in case_set:
                assign_by_rater.setdefault(str(ar["rater_anon_id"]), []).append(cid)

        report: list[dict[str, Any]] = []
        for r in raters:
            rid = str(r["rater_anon_id"])
            done_map = by_rater.get(rid, {})
            if rid in assign_by_rater or cfg.get("mode") == "subset":
                target_ids = list(
                    dict.fromkeys([*assign_by_rater.get(rid, []), *(cid for cid in all_case_ids if cid in done_map)])
                )
            else:
                target_ids = all_case_ids
            done_in_active = [cid for cid in target_ids if cid in done_map]
            missing = [cid for cid in target_ids if cid not in done_map]
            total_dur = sum(done_map[cid]["duration_ms"] for cid in done_in_active)
            last_sub = max((done_map[cid]["submitted_at"] for cid in done_map), default=None)
            report.append(
                {
                    "rater_anon_id": rid,
                    "display_name": str(r["display_name"]),
                    "affiliation": str(r["affiliation"]),
                    "group": str(r["rater_group"]),
                    "email": str(r["email"]),
                    "short_code": str(r["short_code"]),
                    "active": bool(r["active"]),
                    "completed_count": len(done_in_active),
                    "total_cases": len(target_ids),
                    "missing_case_ids": missing,
                    "total_duration_ms": total_dur,
                    "last_submitted_at": last_sub,
                }
            )
        return report

    def export_l2_records(self) -> list[dict[str, Any]]:
        rows = self._conn().execute(
            """
            SELECT case_id, rater_anon_id, rubric_version, arm_order_json, responses_json, duration_ms, submitted_at
              FROM submissions
             ORDER BY case_id ASC, rater_anon_id ASC
            """
        ).fetchall()
        records: list[dict[str, Any]] = []
        for r in rows:
            records.append(
                {
                    "schema_version": L2_SCHEMA_VERSION,
                    "project_slug": self.slug,
                    "rubric_version": str(r["rubric_version"]),
                    "case_id": str(r["case_id"]),
                    "rater_anon_id": str(r["rater_anon_id"]),
                    "arm_order": json.loads(str(r["arm_order_json"])),
                    "responses": json.loads(str(r["responses_json"])),
                    "duration_ms": int(r["duration_ms"]),
                    "submitted_at": str(r["submitted_at"]),
                }
            )
        return records


class ProjectDBPool:
    """Bounded registry of ProjectDB instances keyed by slug."""

    def __init__(self, data_root: pathlib.Path) -> None:
        self.data_root = data_root
        self._lock = threading.Lock()
        self._dbs: dict[str, tuple[pathlib.Path, ProjectDB]] = {}

    def get(self, slug: str) -> ProjectDB:
        validate_slug(slug)
        db_path = (self.data_root / "core" / slug / "eval.sqlite").resolve()
        with self._lock:
            cached = self._dbs.get(slug)
            if cached is not None and cached[0] == db_path and db_path.exists():
                return cached[1]
            if cached is not None:
                cached[1].close_all()
            pdb = ProjectDB(slug, db_path)
            self._dbs[slug] = (db_path, pdb)
            return pdb

    def close_all(self) -> None:
        with self._lock:
            items = list(self._dbs.values())
            self._dbs.clear()
        for _, pdb in items:
            pdb.close_all()
