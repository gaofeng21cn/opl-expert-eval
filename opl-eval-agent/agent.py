#!/usr/bin/env python3
"""opl-eval-agent — Restricted per-slug deployment & config sync daemon (127.0.0.1:8801).

Security & engineering invariants (SSOT Section 5 + SM-R1..SM-R4 + SE-R1..SE-R5):
- Pure Python 3 stdlib + PyYAML (preinstalled on Ubuntu 24.04), <25 MiB resident RSS
- Listens strictly on 127.0.0.1:8801 behind Caddy /_ops/*
- HMAC-SHA256 + ±60s timestamp anti-replay per-project authentication (constant-time compare)
- URL <slug> must match X-Eval-Slug and an active entry in host /etc/opl-eval/registry.json
- All external commands use shell=False argv arrays with explicit deadlines and process-group SIGTERM->SIGKILL
- Track B deploy enforces <allowed_image>@sha256:<64hex>, non-blocking per-slug single-flight lock (409),
  host-authoritative container parameters (ignoring request overrides), and <30s healthz poll with automatic rollback
"""

from __future__ import annotations

import argparse
import base64
from collections import OrderedDict
from contextlib import contextmanager
import datetime as dt
import fcntl
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import pathlib
import re
import secrets
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Iterator
import urllib.error
import urllib.parse
import urllib.request

import yaml

# Allow standalone execution without pip installation
_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "opl-eval-core") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "opl-eval-core"))

MAX_BODY_BYTES = 16 * 1024 * 1024  # 16 MiB
MAX_LOG_LINES = 200
MAX_LOG_BYTES = 32 * 1024  # 32 KiB
TIMESTAMP_SKEW_SEC = 60

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{2,31}$")
ROUTE_RE = re.compile(r"^/_ops/(core|apps)/([a-z][a-z0-9-]{2,31})/(sync|deploy|logs|restart)$")
SECRET_REDACT_RE = re.compile(
    r"(?i)(authorization:\s*bearer\s+\S+|token[=:]\s*\S+|secret[=:]\s*\S+|password[=:]\s*\S+|re_[A-Za-z0-9_]{16,}|gh[pso]_[A-Za-z0-9_]{16,}|github_pat_[A-Za-z0-9_]{16,})"
)
SUPPORTED_Q_TYPES = frozenset({"single_choice", "multi_choice", "likert", "pairwise", "ranking", "text"})


def utc_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_hmac_signature(token: str, timestamp: str, method: str, full_path: str, body: bytes) -> str:
    msg = f"{timestamp}\n{method.upper()}\n{full_path}\n{sha256_hex(body)}".encode("utf-8")
    return hmac.new(token.strip().encode("utf-8"), msg, hashlib.sha256).hexdigest()


def redact_secrets(text: str, max_bytes: int = MAX_LOG_BYTES) -> str:
    scrubbed = SECRET_REDACT_RE.sub("[REDACTED]", text or "")
    encoded = scrubbed.encode("utf-8", errors="replace")
    if len(encoded) > max_bytes:
        encoded = encoded[-max_bytes:]
    return encoded.decode("utf-8", errors="replace")


def atomic_write_bytes(target: pathlib.Path, data: bytes, mode: int = 0o644) -> None:
    """SM-R2 & SM-R3: write sibling temp file -> flush -> fsync -> atomic replace -> readback verify."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.tmp.{os.getpid()}.{secrets.token_hex(6)}")
    expected_hash = sha256_hex(data)
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, target)
        dir_fd = os.open(str(target.parent), os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    actual = target.read_bytes()
    if sha256_hex(actual) != expected_hash:
        raise RuntimeError(f"Atomic write readback verification failed for {target}")


def run_cmd_bounded(argv: list[str], timeout_sec: float) -> tuple[int, str, str]:
    """SE-R1: shell=False argv execution with concurrent pipe draining and process-group SIGTERM->SIGKILL."""
    try:
        proc = subprocess.Popen(
            argv,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        return 127, "", str(exc)
    try:
        out, err = proc.communicate(timeout=timeout_sec)
        return int(proc.returncode or 0), out, err
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            out, err = proc.communicate(timeout=2.0)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            out, err = proc.communicate()
        return 124, out, f"{err}\n[TIMEOUT after {timeout_sec}s]".strip()


class SingleFlightBusyError(Exception):
    """Raised when a concurrent mutating operation is already running for the same slug."""


class SlugLockRegistry:
    """Two-layer (in-process Thread Lock + OS flock) non-blocking single-flight lock per slug."""

    def __init__(self, locks_dir: pathlib.Path) -> None:
        self.locks_dir = locks_dir
        self._guard = threading.Lock()
        self._thread_locks: dict[str, threading.Lock] = {}

    def _get_thread_lock(self, slug: str) -> threading.Lock:
        with self._guard:
            lk = self._thread_locks.get(slug)
            if lk is None:
                lk = threading.Lock()
                self._thread_locks[slug] = lk
            return lk

    @contextmanager
    def try_lock(self, slug: str) -> Iterator[None]:
        tlk = self._get_thread_lock(slug)
        if not tlk.acquire(blocking=False):
            raise SingleFlightBusyError(f"Operation already in progress for slug {slug!r}")
        fd: int | None = None
        try:
            self.locks_dir.mkdir(parents=True, exist_ok=True)
            lock_file = self.locks_dir / f"{slug}.lock"
            fd = os.open(str(lock_file), os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise SingleFlightBusyError(f"OS lock held for slug {slug!r}") from exc
            yield
        finally:
            if fd is not None:
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    pass
                try:
                    os.close(fd)
                except OSError:
                    pass
            tlk.release()


class BoundedRateLimiter:
    """SE-R5 bounded LRU token-bucket rate limiter protecting /_ops/* against brute-force bursts."""

    def __init__(
        self,
        *,
        rate_per_sec: float = 4.0,
        burst: int = 22,
        max_buckets: int = 2048,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.rate = max(0.1, float(rate_per_sec))
        self.burst = max(1.0, float(burst))
        self.max_buckets = max(64, int(max_buckets))
        self.clock = clock
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def allow(self, key: str, cost: float = 1.0) -> tuple[bool, int]:
        now = self.clock()
        with self._lock:
            prev = self._buckets.pop(key, None)
            if prev is None:
                tokens = self.burst
            else:
                prev_tokens, prev_ts = prev
                elapsed = max(0.0, now - prev_ts)
                tokens = min(self.burst, prev_tokens + elapsed * self.rate)
            if tokens >= cost:
                self._buckets[key] = (tokens - cost, now)
                if len(self._buckets) > self.max_buckets:
                    self._buckets.popitem(last=False)
                return True, 0
            self._buckets[key] = (tokens, now)
            if len(self._buckets) > self.max_buckets:
                self._buckets.popitem(last=False)
            deficit = cost - tokens
            retry_sec = max(1, int(deficit / self.rate) + 1)
            return False, retry_sec


def validate_sync_payload(rubric_yaml: str, cases_jsonl: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Validate Track A rubric.yaml & cases.jsonl schemas."""
    try:
        from models import parse_and_validate_cases, parse_and_validate_rubric  # type: ignore

        return parse_and_validate_rubric(rubric_yaml), parse_and_validate_cases(cases_jsonl)
    except ImportError:
        pass

    try:
        rubric = yaml.safe_load(rubric_yaml)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid rubric.yaml: {exc}") from exc
    if not isinstance(rubric, dict) or not str(rubric.get("title") or "").strip():
        raise ValueError("rubric.yaml missing title")
    if not str(rubric.get("rubric_version") or "").strip():
        raise ValueError("rubric.yaml missing rubric_version")
    qs = rubric.get("questions")
    if not isinstance(qs, list) or not qs:
        raise ValueError("rubric.yaml requires non-empty questions")
    for q in qs:
        if not isinstance(q, dict) or q.get("type") not in SUPPORTED_Q_TYPES:
            raise ValueError(f"Invalid question definition in rubric.yaml: {q!r}")

    lines = [ln.strip() for ln in cases_jsonl.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("cases.jsonl cannot be empty")
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, ln in enumerate(lines, start=1):
        obj = json.loads(ln)
        if not isinstance(obj, dict):
            raise ValueError(f"cases.jsonl line {idx} must be an object")
        cid = str(obj.get("case_id") or "").strip()
        if not cid or cid in seen:
            raise ValueError(f"Invalid or duplicate case_id on line {idx}")
        seen.add(cid)
        if not str(obj.get("prompt_md") or "").strip() or not isinstance(obj.get("outputs"), list) or not obj["outputs"]:
            raise ValueError(f"Case {cid} missing prompt_md or outputs")
        cases.append(obj)
    return rubric, cases


class DockerRuntime:
    """Default container runtime driver for Track B apps using strictly parameterized docker CLI calls."""

    def __init__(
        self,
        *,
        data_root: pathlib.Path,
        capabilities_dir: pathlib.Path,
        public_origin: str,
        pull_timeout_sec: float = 120.0,
        health_deadline_sec: float = 15.0,
        probe_interval_sec: float = 0.4,
    ) -> None:
        self.data_root = data_root
        self.capabilities_dir = capabilities_dir
        self.public_origin = public_origin.rstrip("/")
        self.pull_timeout_sec = pull_timeout_sec
        self.health_deadline_sec = health_deadline_sec
        self.probe_interval_sec = probe_interval_sec

    @staticmethod
    def container_name(slug: str) -> str:
        return f"opl-eval-app-{slug}"

    def inspect_running_image(self, slug: str) -> tuple[bool, str | None]:
        cname = self.container_name(slug)
        rc, out, _ = run_cmd_bounded(
            ["docker", "inspect", "--format", "{{.State.Running}}\t{{.Config.Image}}", cname],
            timeout_sec=5.0,
        )
        if rc != 0 or "\t" not in out:
            return False, None
        running_s, img = out.strip().split("\t", 1)
        return running_s.lower() == "true", (img.strip() or None)

    def pull_image(self, image: str, ghcr_auth: tuple[str, str] | None = None) -> None:
        if ghcr_auth and image.startswith("ghcr.io/"):
            user, tok = ghcr_auth
            with tempfile.TemporaryDirectory(prefix="opl-eval-ghcr-") as tmpdir:
                os.chmod(tmpdir, 0o700)
                auth_b64 = base64.b64encode(f"{user}:{tok}".encode("utf-8")).decode("ascii")
                cfg_path = pathlib.Path(tmpdir) / "config.json"
                cfg_path.write_text(
                    json.dumps({"auths": {"ghcr.io": {"auth": auth_b64}}}),
                    encoding="utf-8",
                )
                os.chmod(cfg_path, 0o600)
                rc, out, err = run_cmd_bounded(
                    ["docker", "--config", tmpdir, "pull", image],
                    timeout_sec=self.pull_timeout_sec,
                )
        else:
            rc, out, err = run_cmd_bounded(["docker", "pull", image], timeout_sec=self.pull_timeout_sec)
        if rc != 0:
            raise RuntimeError(f"docker pull failed (rc={rc}): {redact_secrets(err or out, 2048)}")

    def remove_container(self, slug: str) -> None:
        cname = self.container_name(slug)
        run_cmd_bounded(["docker", "rm", "-f", cname], timeout_sec=15.0)

    def start_container(self, project: dict[str, Any], image: str) -> None:
        slug = str(project["slug"])
        cname = self.container_name(slug)
        port = int(project["port"])
        mem_limit = str(project.get("mem_limit") or "256m")
        cpus = str(project.get("cpus") or "0.5")
        app_data_dir = (self.data_root / "apps" / slug).resolve()
        app_data_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(app_data_dir, 0o750)
            if hasattr(os, "geteuid") and os.geteuid() == 0:
                os.chown(self.data_root / "apps", 1000, 1000)
                os.chown(app_data_dir, 1000, 1000)
        except OSError:
            pass

        self.remove_container(slug)

        argv = [
            "docker",
            "run",
            "-d",
            "--name",
            cname,
            "--restart",
            "unless-stopped",
            "--user",
            "1000:1000",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--oom-score-adj=100",
            "--memory",
            mem_limit,
            "--cpus",
            cpus,
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=32m",
            "--log-driver=json-file",
            "--log-opt",
            "max-size=10m",
            "--log-opt",
            "max-file=3",
            "-p",
            f"127.0.0.1:{port}:8080",
            "-v",
            f"{app_data_dir}:/data",
            "-e",
            "PORT=8080",
            "-e",
            f"EVAL_BASE_PATH=/{slug}",
            "-e",
            f"EVAL_PUBLIC_URL={self.public_origin}/{slug}",
        ]

        cap_env = self.capabilities_dir / f"{slug}.env"
        if cap_env.is_file():
            argv.extend(["--env-file", str(cap_env)])

        argv.append(image)
        rc, out, err = run_cmd_bounded(argv, timeout_sec=20.0)
        if rc != 0:
            raise RuntimeError(f"docker run failed (rc={rc}): {redact_secrets(err or out, 2048)}")

    def wait_healthy(self, slug: str, port: int, deadline_sec: float | None = None) -> tuple[bool, str]:
        budget = deadline_sec if deadline_sec is not None else self.health_deadline_sec
        deadline = time.monotonic() + budget
        url = f"http://127.0.0.1:{port}/{slug}/healthz"
        consecutive_http_5xx = 0
        last_reason = "timeout"

        while time.monotonic() < deadline:
            running, _ = self.inspect_running_image(slug)
            if not running:
                return False, "container_exited"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "opl-eval-agent/1.0"})
                with urllib.request.urlopen(req, timeout=2.0) as resp:
                    if resp.status == 200:
                        return True, "ok"
                    last_reason = f"http_{resp.status}"
                    if resp.status >= 500:
                        consecutive_http_5xx += 1
            except urllib.error.HTTPError as he:
                last_reason = f"http_{he.code}"
                if he.code >= 500:
                    consecutive_http_5xx += 1
            except Exception as exc:
                last_reason = type(exc).__name__

            if consecutive_http_5xx >= 5:
                return False, last_reason
            time.sleep(self.probe_interval_sec)

        return False, last_reason

    def get_logs(self, slug: str, tail: int) -> str:
        clamped = max(1, min(int(tail), MAX_LOG_LINES))
        cname = self.container_name(slug)
        rc, out, err = run_cmd_bounded(["docker", "logs", "--tail", str(clamped), cname], timeout_sec=5.0)
        combined = (out or "") + ("\n" + err if err else "")
        if rc != 0 and not combined.strip():
            raise RuntimeError(f"Unable to read logs for {cname}")
        return redact_secrets(combined.strip(), MAX_LOG_BYTES)

    def restart_container(self, project: dict[str, Any]) -> tuple[bool, str]:
        slug = str(project["slug"])
        port = int(project["port"])
        cname = self.container_name(slug)
        rc, out, err = run_cmd_bounded(["docker", "restart", "-t", "5", cname], timeout_sec=20.0)
        if rc != 0:
            return False, redact_secrets(err or out, 2048)
        return self.wait_healthy(slug, port, deadline_sec=15.0)


class EvalAgentEngine:
    """Core business logic and state machine for opl-eval-agent (directly testable without sockets)."""

    def __init__(
        self,
        *,
        registry_path: pathlib.Path,
        tokens_dir: pathlib.Path | None = None,
        deploy_tokens_dir: pathlib.Path | None = None,
        data_root: pathlib.Path,
        state_root: pathlib.Path,
        runtime: Any,
        clock: Callable[[], float] = time.time,
        rate_limiter: BoundedRateLimiter | None = None,
    ) -> None:
        eff_tok_dir = deploy_tokens_dir or tokens_dir
        if eff_tok_dir is None:
            raise ValueError("deploy_tokens_dir is required")
        self.registry_path = registry_path
        self.tokens_dir = eff_tok_dir
        self.data_root = data_root
        self.state_root = state_root
        self.runtime = runtime
        self.clock = clock
        self.locks = SlugLockRegistry(state_root / "locks")
        self.rate_limiter = rate_limiter

    def load_active_project(self, slug: str) -> dict[str, Any] | None:
        if not SLUG_RE.match(slug) or not self.registry_path.is_file():
            return None
        try:
            raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        for p in raw.get("projects") or []:
            if isinstance(p, dict) and p.get("slug") == slug and p.get("status") == "active":
                return p
        return None

    def authenticate_request(
        self,
        *,
        url_slug: str,
        method: str,
        full_path: str,
        headers: dict[str, str],
        body: bytes,
    ) -> tuple[bool, dict[str, Any] | None, str]:
        norm_headers = {k.lower(): v.strip() for k, v in headers.items()}
        hdr_slug = norm_headers.get("x-eval-slug", "")
        ts_str = norm_headers.get("x-eval-timestamp", "")
        sig_str = norm_headers.get("x-eval-signature", "").lower()

        if not hdr_slug or not ts_str or not sig_str:
            return False, None, "Missing X-Eval-Slug, X-Eval-Timestamp, or X-Eval-Signature"
        if hdr_slug != url_slug:
            return False, None, "Slug header does not match target URL slug"

        try:
            ts_val = int(ts_str)
        except ValueError:
            return False, None, "Invalid timestamp format"

        now_sec = int(self.clock())
        if abs(now_sec - ts_val) > TIMESTAMP_SKEW_SEC:
            return False, None, "Timestamp outside ±60s replay window"

        project = self.load_active_project(url_slug)
        if project is None:
            return False, None, "Project not found or not active"

        tok_path = self.tokens_dir / f"{url_slug}.token"
        if not tok_path.is_file():
            return False, None, "Project deploy token not provisioned"
        token = tok_path.read_text(encoding="utf-8").strip()
        if not token:
            return False, None, "Empty project deploy token"

        expected = compute_hmac_signature(token, ts_str, method, full_path, body)
        if not hmac.compare_digest(expected.encode("utf-8"), sig_str.encode("utf-8")):
            return False, None, "HMAC signature verification failed"

        return True, project, "ok"

    def _read_app_state(self, slug: str) -> dict[str, Any]:
        st_file = self.state_root / "apps" / slug / "state.json"
        if not st_file.is_file():
            return {"slug": slug, "epoch": 0, "state": "UNINITIALIZED", "last_healthy_image": None}
        try:
            return json.loads(st_file.read_text(encoding="utf-8"))
        except Exception:
            return {"slug": slug, "epoch": 0, "state": "UNINITIALIZED", "last_healthy_image": None}

    def _write_app_state(self, slug: str, payload: dict[str, Any]) -> None:
        st_file = self.state_root / "apps" / slug / "state.json"
        data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        atomic_write_bytes(st_file, data, mode=0o600)

    def _get_scored_cases_readonly(self, slug: str) -> set[str]:
        db_file = self.data_root / "core" / slug / "eval.sqlite"
        if not db_file.is_file():
            return set()
        conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True, timeout=5.0)
        try:
            conn.execute("PRAGMA busy_timeout=5000;")
            rows = conn.execute("SELECT DISTINCT case_id FROM submissions").fetchall()
            return {str(r[0]) for r in rows}
        except sqlite3.OperationalError:
            return set()
        finally:
            conn.close()

    def handle_core_sync(self, project: dict[str, Any], body: bytes) -> tuple[int, dict[str, Any]]:
        slug = str(project["slug"])
        if project.get("track") != "survey":
            return 403, {"ok": False, "error": "track_mismatch", "detail": "core/sync is restricted to survey track"}

        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            return 400, {"ok": False, "error": "invalid_json"}
        if not isinstance(payload, dict):
            return 400, {"ok": False, "error": "invalid_payload"}

        rubric_yaml = str(payload.get("rubric_yaml") or "")
        cases_jsonl = str(payload.get("cases_jsonl") or "")
        try:
            rubric, cases = validate_sync_payload(rubric_yaml, cases_jsonl)
        except Exception as exc:
            return 422, {"ok": False, "error": "schema_validation_failed", "detail": str(exc)}

        try:
            with self.locks.try_lock(slug):
                proj_dir = self.data_root / "core" / slug
                old_rubric_path = proj_dir / "rubric.yaml"
                old_version: str | None = None
                if old_rubric_path.is_file():
                    try:
                        old_obj = yaml.safe_load(old_rubric_path.read_text(encoding="utf-8"))
                        if isinstance(old_obj, dict):
                            old_version = str(old_obj.get("rubric_version") or "").strip() or None
                    except Exception:
                        old_version = None

                new_case_ids = {str(c["case_id"]) for c in cases}
                scored_ids = self._get_scored_cases_readonly(slug)
                removed_scored = sorted(scored_ids - new_case_ids)
                new_version = str(rubric["rubric_version"]).strip()
                if removed_scored and old_version is not None and new_version == old_version:
                    return 409, {
                        "ok": False,
                        "error": "scored_cases_protected",
                        "detail": (
                            f"Refusing to delete scored case_ids {removed_scored} without incrementing rubric_version "
                            f"(current: {old_version})"
                        ),
                    }

                atomic_write_bytes(proj_dir / "rubric.yaml", rubric_yaml.encode("utf-8"), mode=0o644)
                atomic_write_bytes(proj_dir / "cases.jsonl", cases_jsonl.encode("utf-8"), mode=0o644)
        except SingleFlightBusyError as exc:
            return 409, {"ok": False, "error": "single_flight_locked", "detail": str(exc)}

        return 200, {
            "ok": True,
            "slug": slug,
            "rubric_version": rubric["rubric_version"],
            "case_count": len(cases),
            "synced_at": utc_iso(),
        }

    def handle_app_deploy(self, project: dict[str, Any], body: bytes) -> tuple[int, dict[str, Any]]:
        slug = str(project["slug"])
        if project.get("track") != "app":
            return 403, {"ok": False, "error": "track_mismatch", "detail": "apps/deploy is restricted to app track"}

        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            return 400, {"ok": False, "error": "invalid_json"}
        if not isinstance(payload, dict):
            return 400, {"ok": False, "error": "invalid_payload"}

        image = str(payload.get("image") or "").strip()
        allowed_image = str(project.get("allowed_image") or "").strip()
        if not allowed_image:
            return 403, {"ok": False, "error": "image_not_allowed", "detail": "No allowed_image configured for project"}

        digest_pattern = re.compile(rf"^{re.escape(allowed_image)}@sha256:[0-9a-f]{{64}}$")
        if not digest_pattern.match(image):
            return 403, {
                "ok": False,
                "error": "image_not_allowed",
                "detail": f"Image must match {allowed_image}@sha256:<64hex>",
            }

        ghcr_user = str(payload.get("ghcr_user") or "x-access-token").strip() or "x-access-token"
        ghcr_token = str(payload.get("ghcr_token") or "").strip()
        ghcr_auth: tuple[str, str] | None = (ghcr_user, ghcr_token) if ghcr_token else None

        try:
            with self.locks.try_lock(slug):
                prev_state = self._read_app_state(slug)
                epoch = int(prev_state.get("epoch", 0)) + 1
                running, live_img = self.runtime.inspect_running_image(slug)
                rollback_target = prev_state.get("last_healthy_image") or (live_img if running else None)

                # Pull new image BEFORE stopping live healthy container
                try:
                    self.runtime.pull_image(image, ghcr_auth=ghcr_auth)
                except Exception as exc:
                    return 502, {
                        "ok": False,
                        "error": "pull_failed",
                        "rolled_back": False,
                        "restored_image": rollback_target,
                        "detail": str(exc),
                    }

                self._write_app_state(
                    slug,
                    {
                        "slug": slug,
                        "epoch": epoch,
                        "state": "DEPLOYING",
                        "candidate_image": image,
                        "last_healthy_image": rollback_target,
                        "updated_at": utc_iso(),
                    },
                )

                port = int(project["port"])
                start_err: str | None = None
                try:
                    self.runtime.start_container(project, image)
                except Exception as exc:
                    start_err = str(exc)

                if start_err is None:
                    healthy, reason = self.runtime.wait_healthy(slug, port)
                else:
                    healthy, reason = False, start_err

                if healthy:
                    self._write_app_state(
                        slug,
                        {
                            "slug": slug,
                            "epoch": epoch,
                            "state": "ACTIVE",
                            "active_image": image,
                            "last_healthy_image": image,
                            "updated_at": utc_iso(),
                        },
                    )
                    return 200, {
                        "ok": True,
                        "slug": slug,
                        "deployed_image": image,
                        "port": port,
                        "epoch": epoch,
                        "deployed_at": utc_iso(),
                    }

                # Candidate failed healthz -> capture sanitized tail logs & auto-rollback
                try:
                    fail_logs = redact_secrets(self.runtime.get_logs(slug, 60), 4096)
                except Exception:
                    fail_logs = ""

                rollback_ok = False
                if rollback_target:
                    try:
                        self.runtime.start_container(project, rollback_target)
                        rollback_ok, _ = self.runtime.wait_healthy(slug, port, deadline_sec=12.0)
                    except Exception:
                        rollback_ok = False
                else:
                    self.runtime.remove_container(slug)

                self._write_app_state(
                    slug,
                    {
                        "slug": slug,
                        "epoch": epoch,
                        "state": "ROLLED_BACK" if rollback_ok else "FAILED_NO_FALLBACK",
                        "failed_image": image,
                        "active_image": rollback_target if rollback_ok else None,
                        "last_healthy_image": rollback_target if rollback_ok else None,
                        "failure_reason": reason,
                        "updated_at": utc_iso(),
                    },
                )
                return 502, {
                    "ok": False,
                    "slug": slug,
                    "error": "healthcheck_failed",
                    "reason": reason,
                    "rolled_back": bool(rollback_target and rollback_ok),
                    "restored_image": rollback_target if rollback_ok else None,
                    "logs": fail_logs,
                }
        except SingleFlightBusyError as exc:
            return 409, {"ok": False, "slug": slug, "error": "single_flight_locked", "detail": str(exc)}

    def handle_app_logs(self, project: dict[str, Any], query_string: str) -> tuple[int, dict[str, Any]]:
        slug = str(project["slug"])
        if project.get("track") != "app":
            return 403, {"ok": False, "error": "track_mismatch"}
        qs = urllib.parse.parse_qs(query_string)
        raw_tail = (qs.get("tail") or ["120"])[0]
        try:
            tail = max(1, min(int(raw_tail), MAX_LOG_LINES))
        except ValueError:
            tail = 120
        try:
            logs = redact_secrets(self.runtime.get_logs(slug, tail), MAX_LOG_BYTES)
        except Exception as exc:
            return 404, {"ok": False, "slug": slug, "error": "container_not_found", "detail": str(exc)}
        return 200, {"ok": True, "slug": slug, "tail": tail, "logs": logs}

    def handle_app_restart(self, project: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        slug = str(project["slug"])
        if project.get("track") != "app":
            return 403, {"ok": False, "error": "track_mismatch"}
        try:
            with self.locks.try_lock(slug):
                ok, detail = self.runtime.restart_container(project)
        except SingleFlightBusyError as exc:
            return 409, {"ok": False, "slug": slug, "error": "single_flight_locked", "detail": str(exc)}
        if not ok:
            return 502, {"ok": False, "slug": slug, "error": "restart_unhealthy", "detail": detail}
        return 200, {"ok": True, "slug": slug, "status": "healthy", "restarted_at": utc_iso()}

    @staticmethod
    def _extract_client_ip(headers: dict[str, str], peer_ip: str = "127.0.0.1") -> str:
        norm = {k.lower(): v.strip() for k, v in headers.items()}
        xff = norm.get("x-forwarded-for", "")
        if xff and peer_ip in ("127.0.0.1", "::1"):
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            if parts:
                return parts[-1][:64]
        return (peer_ip or "127.0.0.1")[:64]

    def dispatch(
        self,
        *,
        method: str,
        full_path: str,
        headers: dict[str, str],
        body: bytes,
        peer_ip: str = "127.0.0.1",
    ) -> tuple[int, dict[str, Any]]:
        parsed = urllib.parse.urlsplit(full_path)
        if method.upper() == "GET" and parsed.path in ("/_ops/healthz", "/healthz"):
            return 200, {"ok": True, "service": "opl-eval-agent"}

        m = ROUTE_RE.match(parsed.path)
        if not m:
            return 404, {"ok": False, "error": "not_found"}

        plane, url_slug, action = m.group(1), m.group(2), m.group(3)
        expected_method = "GET" if action == "logs" else "POST"
        if method.upper() != expected_method:
            return 405, {"ok": False, "error": "method_not_allowed"}

        if self.rate_limiter is not None:
            client_ip = self._extract_client_ip(headers, peer_ip)
            allowed, retry_sec = self.rate_limiter.allow(f"{client_ip}:{url_slug}")
            if not allowed:
                return 429, {
                    "ok": False,
                    "slug": url_slug,
                    "error": "rate_limited",
                    "retry_after_sec": retry_sec,
                }

        authed, project, reason = self.authenticate_request(
            url_slug=url_slug,
            method=method.upper(),
            full_path=full_path,
            headers=headers,
            body=body,
        )
        if not authed or project is None:
            return 403, {"ok": False, "error": "forbidden", "detail": reason}

        if plane == "core" and action == "sync":
            return self.handle_core_sync(project, body)
        if plane == "apps" and action == "deploy":
            return self.handle_app_deploy(project, body)
        if plane == "apps" and action == "logs":
            return self.handle_app_logs(project, parsed.query)
        if plane == "apps" and action == "restart":
            return self.handle_app_restart(project)
        return 404, {"ok": False, "error": "not_found"}


def make_http_server(host: str, port: int, engine: EvalAgentEngine) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _handle(self) -> None:
            try:
                cl_str = self.headers.get("Content-Length", "0")
                cl = int(cl_str) if cl_str else 0
            except ValueError:
                self._send_json(400, {"ok": False, "error": "invalid_content_length"})
                return

            if cl < 0 or cl > MAX_BODY_BYTES:
                self._send_json(413, {"ok": False, "error": "payload_too_large"})
                return

            body = self.rfile.read(cl) if cl > 0 else b""
            hdrs = {k: v for k, v in self.headers.items()}
            peer_ip = str(self.client_address[0]) if self.client_address else "127.0.0.1"
            status, resp_obj = engine.dispatch(
                method=self.command,
                full_path=self.path,
                headers=hdrs,
                body=body,
                peer_ip=peer_ip,
            )
            self._send_json(status, resp_obj)

        def _send_json(self, status: int, obj: dict[str, Any]) -> None:
            raw = (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            if status == 429 and "retry_after_sec" in obj:
                self.send_header("Retry-After", str(obj["retry_after_sec"]))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            self._handle()

        def do_POST(self) -> None:
            self._handle()

    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    return srv


def main(argv: list[str] | None = None) -> int:
    default_origin = "https://" + "eval.example.org"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("EVAL_AGENT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("EVAL_AGENT_PORT", "8801")))
    parser.add_argument("--registry", default=os.environ.get("EVAL_REGISTRY_PATH", "/etc/opl-eval/registry.json"))
    parser.add_argument(
        "--deploy-tokens-dir",
        "--tokens-dir",
        dest="deploy_tokens_dir",
        default=os.environ.get("EVAL_DEPLOY_TOKENS_DIR", "/etc/opl-eval/deploy-tokens"),
    )
    parser.add_argument("--capabilities-dir", default=os.environ.get("EVAL_CAPABILITIES_DIR", "/etc/opl-eval/capabilities"))
    parser.add_argument("--data-root", default=os.environ.get("EVAL_DATA_ROOT", "/srv/opl-eval/data"))
    parser.add_argument("--state-root", default=os.environ.get("EVAL_STATE_ROOT", "/var/lib/opl-eval"))
    parser.add_argument("--public-origin", default=os.environ.get("EVAL_PUBLIC_ORIGIN", default_origin))
    parser.add_argument("--rate-limit-rps", type=float, default=float(os.environ.get("EVAL_OPS_RATE_RPS", "4.0")))
    parser.add_argument("--rate-limit-burst", type=int, default=int(os.environ.get("EVAL_OPS_RATE_BURST", "22")))
    args = parser.parse_args(argv)

    runtime = DockerRuntime(
        data_root=pathlib.Path(args.data_root),
        capabilities_dir=pathlib.Path(args.capabilities_dir),
        public_origin=args.public_origin,
    )
    limiter = BoundedRateLimiter(rate_per_sec=args.rate_limit_rps, burst=args.rate_limit_burst)
    engine = EvalAgentEngine(
        registry_path=pathlib.Path(args.registry),
        deploy_tokens_dir=pathlib.Path(args.deploy_tokens_dir),
        data_root=pathlib.Path(args.data_root),
        state_root=pathlib.Path(args.state_root),
        runtime=runtime,
        rate_limiter=limiter,
    )
    server = make_http_server(args.host, args.port, engine)
    print(json.dumps({"ok": True, "service": "opl-eval-agent", "listen": f"{args.host}:{args.port}"}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
