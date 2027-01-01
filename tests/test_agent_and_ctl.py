"""Unit, integration & SM-R4 adversarial regression tests for opl-eval-agent and opl-eval-ctl:
- HMAC-SHA256 + ±60s anti-replay, tampered signature, cross-slug token, non-allowlisted GHCR image -> all 403
- Per-slug single-flight lock -> concurrent deploy rejected with 409 without corrupting running state
- Bad healthz (500) image -> automatic rollback to previous healthy digest within deadline
- Host-authoritative deploy parameters (ignores request body port/volume/env overrides)
- Bounded /_ops/* token-bucket rate limiter -> returns 429 on brute-force burst
- Physically separated deploy-tokens / admin-tokens, 0o750 Track B data directory (never 0o777), and sites.d validation
- Core sync protects scored case_ids from silent deletion unless rubric_version is bumped
- opl-eval-ctl archive ("hot-backup + quick_check + encrypted archive verified BEFORE stop/offline")
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import sqlite3
import stat
import subprocess
import threading
import time
from typing import Any

import pytest

from opl_eval_agent.agent import BoundedRateLimiter, EvalAgentEngine, compute_hmac_signature

_CTL_PATH = pathlib.Path(__file__).resolve().parent.parent / "opl-eval-ctl"
_CTL_LOADER = importlib.machinery.SourceFileLoader("opl_eval_ctl_mod", str(_CTL_PATH))
_CTL_SPEC = importlib.util.spec_from_loader("opl_eval_ctl_mod", _CTL_LOADER)
assert _CTL_SPEC is not None
ctl_mod = importlib.util.module_from_spec(_CTL_SPEC)
_CTL_LOADER.exec_module(ctl_mod)


class FakeDockerRuntime:
    """Deterministic fake container runtime simulating healthy/unhealthy digests and concurrency barriers."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.active_image: dict[str, str | None] = {}
        self.started_specs: list[dict[str, Any]] = []
        self.bad_images: set[str] = set()
        self.slow_deploy_event: threading.Event | None = None
        self.inside_deploy_event: threading.Event | None = None
        self.stopped_slugs: list[str] = []

    def inspect_running_image(self, slug: str) -> tuple[bool, str | None]:
        with self.lock:
            img = self.active_image.get(slug)
            return (img is not None), img

    def pull_image(self, image: str, ghcr_auth: tuple[str, str] | None = None) -> None:
        if self.inside_deploy_event is not None:
            self.inside_deploy_event.set()
        if self.slow_deploy_event is not None:
            self.slow_deploy_event.wait(timeout=3.0)

    def remove_container(self, slug: str) -> None:
        with self.lock:
            self.active_image[slug] = None
            self.stopped_slugs.append(slug)

    def start_container(self, project: dict[str, Any], image: str) -> None:
        slug = str(project["slug"])
        with self.lock:
            self.active_image[slug] = image
            self.started_specs.append({"project": dict(project), "image": image})

    def wait_healthy(self, slug: str, port: int, deadline_sec: float | None = None) -> tuple[bool, str]:
        with self.lock:
            img = self.active_image.get(slug)
        if img in self.bad_images:
            return False, "http_500"
        return True, "ok"

    def get_logs(self, slug: str, tail: int) -> str:
        return f"[{slug}] tail={tail} authorization: Bearer super-secret-jwt\nhealthz returned 500"

    def restart_container(self, project: dict[str, Any]) -> tuple[bool, str]:
        return True, "ok"


def _signed_headers(token: str, slug: str, method: str, path: str, body: bytes, ts: int | None = None) -> dict[str, str]:
    eff_ts = str(int(time.time()) if ts is None else ts)
    sig = compute_hmac_signature(token, eff_ts, method, path, body)
    return {
        "X-Eval-Slug": slug,
        "X-Eval-Timestamp": eff_ts,
        "X-Eval-Signature": sig,
    }


@pytest.fixture()
def agent_fixture(tmp_path: pathlib.Path) -> tuple[EvalAgentEngine, FakeDockerRuntime, dict[str, Any]]:
    etc_dir = tmp_path / "etc"
    deploy_tok_dir = etc_dir / "deploy-tokens"
    admin_tok_dir = etc_dir / "admin-tokens"
    routes_dir = etc_dir / "routes.d"
    data_root = tmp_path / "data"
    state_root = tmp_path / "state"

    src_reg = tmp_path / "src-registry.json"
    src_reg.write_text(
        json.dumps(
            {
                "schema": "opl_eval_registry.v1",
                "projects": [
                    {
                        "slug": "demo-survey",
                        "title": "Demo Survey",
                        "track": "survey",
                        "owner_github": "owner-a",
                        "owner_email": "owner-a@example.org",
                        "repo": "example-org/eval-demo-survey",
                        "public_listing": True,
                        "deidentified_confirmed": True,
                        "status": "active",
                        "created_on": "2026-12-24",
                        "expires_on": "2027-03-24",
                    },
                    {
                        "slug": "demo-app",
                        "title": "Demo App",
                        "track": "app",
                        "owner_github": "owner-b",
                        "owner_email": "owner-b@example.org",
                        "repo": "example-org/eval-demo-app",
                        "allowed_image": "ghcr.io/example-org/eval-demo-app",
                        "port": 18101,
                        "mem_limit": "256m",
                        "cpus": "0.5",
                        "public_listing": False,
                        "deidentified_confirmed": True,
                        "status": "active",
                        "created_on": "2026-12-24",
                        "expires_on": "2027-03-24",
                    },
                    {
                        "slug": "other-app",
                        "title": "Other App",
                        "track": "app",
                        "owner_github": "owner-c",
                        "owner_email": "owner-c@example.org",
                        "repo": "example-org/eval-other-app",
                        "allowed_image": "ghcr.io/example-org/eval-other-app",
                        "port": 18102,
                        "mem_limit": "256m",
                        "cpus": "0.5",
                        "public_listing": False,
                        "deidentified_confirmed": True,
                        "status": "active",
                        "created_on": "2026-12-24",
                        "expires_on": "2027-03-24",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    target_reg = etc_dir / "registry.json"
    ctl_mod.reconcile(
        source_registry=src_reg,
        target_registry=target_reg,
        routes_dir=routes_dir,
        data_root=data_root,
        caddyfile_path=etc_dir / "Caddyfile",
        skip_caddy_cli=True,
    )

    # P2 check: Track B app directory must be 0o750 (never world-writable 0o777)
    app_dir_mode = stat.S_IMODE(os.stat(data_root / "apps" / "demo-app").st_mode)
    assert app_dir_mode == 0o750

    tok_survey = ctl_mod.rotate_token(
        target_registry=target_reg,
        deploy_tokens_dir=deploy_tok_dir,
        admin_tokens_dir=admin_tok_dir,
        slug="demo-survey",
    )
    tok_survey_adm = ctl_mod.rotate_token(
        target_registry=target_reg,
        deploy_tokens_dir=deploy_tok_dir,
        admin_tokens_dir=admin_tok_dir,
        slug="demo-survey",
        is_admin=True,
    )
    assert (deploy_tok_dir / "demo-survey.token").is_file()
    assert not (admin_tok_dir / "demo-survey.token").exists()
    assert (admin_tok_dir / "demo-survey.admin.token").is_file()
    assert not (deploy_tok_dir / "demo-survey.admin.token").exists()
    assert tok_survey != tok_survey_adm

    tok_app = ctl_mod.rotate_token(
        target_registry=target_reg,
        deploy_tokens_dir=deploy_tok_dir,
        admin_tokens_dir=admin_tok_dir,
        slug="demo-app",
    )
    tok_other = ctl_mod.rotate_token(
        target_registry=target_reg,
        deploy_tokens_dir=deploy_tok_dir,
        admin_tokens_dir=admin_tok_dir,
        slug="other-app",
    )

    rt = FakeDockerRuntime()
    engine = EvalAgentEngine(
        registry_path=target_reg,
        deploy_tokens_dir=deploy_tok_dir,
        data_root=data_root,
        state_root=state_root,
        runtime=rt,
    )
    return engine, rt, {
        "tok_survey": tok_survey,
        "tok_app": tok_app,
        "tok_other": tok_other,
        "target_reg": target_reg,
        "deploy_tok_dir": deploy_tok_dir,
        "routes_dir": routes_dir,
        "data_root": data_root,
        "state_root": state_root,
        "tmp_path": tmp_path,
    }


def test_least_privilege_token_and_replay_all_return_403(
    agent_fixture: tuple[EvalAgentEngine, FakeDockerRuntime, dict[str, Any]],
) -> None:
    engine, _, ctx = agent_fixture
    tok_app = ctx["tok_app"]
    good_digest = "ghcr.io/example-org/eval-demo-app@sha256:" + ("a" * 64)
    body = json.dumps({"image": good_digest}).encode("utf-8")

    for method, path, payload in [
        ("POST", "/_ops/apps/other-app/deploy", body),
        ("GET", "/_ops/apps/other-app/logs?tail=50", b""),
        ("POST", "/_ops/apps/other-app/restart", b""),
    ]:
        for hdr_slug in ("demo-app", "other-app"):
            hdrs = _signed_headers(tok_app, hdr_slug, method, path, payload)
            code, _ = engine.dispatch(method=method, full_path=path, headers=hdrs, body=payload)
            assert code == 403

    for bad_img in [
        "ghcr.io/other-org/eval-demo-app@sha256:" + ("b" * 64),
        "ghcr.io/example-org/eval-other-app@sha256:" + ("b" * 64),
        "ghcr.io/example-org/eval-demo-app:latest",
    ]:
        b_bad = json.dumps({"image": bad_img}).encode("utf-8")
        hdrs = _signed_headers(tok_app, "demo-app", "POST", "/_ops/apps/demo-app/deploy", b_bad)
        code, _ = engine.dispatch(method="POST", full_path="/_ops/apps/demo-app/deploy", headers=hdrs, body=b_bad)
        assert code == 403

    old_ts = int(time.time()) - 120
    hdrs_old = _signed_headers(tok_app, "demo-app", "POST", "/_ops/apps/demo-app/deploy", body, ts=old_ts)
    code_old, _ = engine.dispatch(method="POST", full_path="/_ops/apps/demo-app/deploy", headers=hdrs_old, body=body)
    assert code_old == 403

    hdrs_tampered = _signed_headers(tok_app, "demo-app", "POST", "/_ops/apps/demo-app/deploy", body)
    hdrs_tampered["X-Eval-Signature"] = "0" * 64
    code_tamp, _ = engine.dispatch(
        method="POST", full_path="/_ops/apps/demo-app/deploy", headers=hdrs_tampered, body=body
    )
    assert code_tamp == 403


def test_ops_rate_limiter_triggers_429_on_burst(
    agent_fixture: tuple[EvalAgentEngine, FakeDockerRuntime, dict[str, Any]],
) -> None:
    _, rt, ctx = agent_fixture
    limiter = BoundedRateLimiter(rate_per_sec=1.0, burst=3)
    limited_engine = EvalAgentEngine(
        registry_path=ctx["target_reg"],
        deploy_tokens_dir=ctx["deploy_tok_dir"],
        data_root=ctx["data_root"],
        state_root=ctx["state_root"],
        runtime=rt,
        rate_limiter=limiter,
    )
    codes = []
    for _ in range(5):
        c, obj = limited_engine.dispatch(
            method="GET",
            full_path="/_ops/apps/demo-app/logs?tail=10",
            headers={"X-Forwarded-For": "203.0.113.9"},
            body=b"",
            peer_ip="127.0.0.1",
        )
        codes.append(c)
        if c == 429:
            assert obj["error"] == "rate_limited"
            assert obj["retry_after_sec"] >= 1
    assert codes == [403, 403, 403, 429, 429]


def test_modular_sites_d_caddy_validate_staging(tmp_path: pathlib.Path) -> None:
    caddy_dir = tmp_path / "caddy"
    sites_dir = caddy_dir / "sites.d"
    sites_dir.mkdir(parents=True)
    routes_dir = tmp_path / "opl-eval" / "routes.d"
    caddyfile = caddy_dir / "Caddyfile"
    caddyfile.write_text(f"import {sites_dir}/*.caddy\n", encoding="utf-8")
    (sites_dir / "eval.caddy").write_text(f"eval.example.org {{\n\timport {routes_dir}/*.caddy\n}}\n", encoding="utf-8")
    (sites_dir / "llm.caddy").write_text("llm.example.org {\n\trespond 200\n}\n", encoding="utf-8")

    fake_caddy = tmp_path / "fake-caddy.py"
    fake_caddy.write_text(
        "#!/usr/bin/env python3\n"
        "import pathlib, re, sys\n"
        "cfg = pathlib.Path(sys.argv[-1]).read_text()\n"
        "m = re.search(r'import\\s+([^\\s]+)\\*\\.caddy', cfg)\n"
        "assert m, cfg\n"
        "sdir = pathlib.Path(m.group(1))\n"
        "ev = (sdir / 'eval.caddy').read_text()\n"
        "assert '.routes.d.staging.' in ev, ev\n"
        "assert (sdir / 'llm.caddy').is_file()\n"
        "sys.exit(0)\n",
        encoding="utf-8",
    )
    os.chmod(fake_caddy, 0o755)

    src_reg = tmp_path / "reg.json"
    src_reg.write_text(
        json.dumps(
            {
                "schema": "opl_eval_registry.v1",
                "projects": [
                    {
                        "slug": "demo-survey",
                        "title": "Demo",
                        "track": "survey",
                        "owner_github": "owner",
                        "owner_email": "owner@example.org",
                        "repo": "example-org/eval-demo",
                        "public_listing": True,
                        "deidentified_confirmed": True,
                        "status": "active",
                        "created_on": "2026-12-24",
                        "expires_on": "2027-03-24",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    res = ctl_mod.reconcile(
        source_registry=src_reg,
        target_registry=tmp_path / "opl-eval" / "registry.json",
        routes_dir=routes_dir,
        data_root=tmp_path / "data",
        caddyfile_path=caddyfile,
        sites_dir=sites_dir,
        caddy_bin=str(fake_caddy),
        reload_cmd=[],
        skip_caddy_cli=False,
    )
    assert res["ok"] is True


def test_single_flight_409_and_bad_digest_auto_rollback_and_ignore_overrides(
    agent_fixture: tuple[EvalAgentEngine, FakeDockerRuntime, dict[str, Any]],
) -> None:
    engine, rt, ctx = agent_fixture
    tok_app = ctx["tok_app"]
    v1_good = "ghcr.io/example-org/eval-demo-app@sha256:" + ("1" * 64)
    v2_bad = "ghcr.io/example-org/eval-demo-app@sha256:" + ("2" * 64)
    v3_good = "ghcr.io/example-org/eval-demo-app@sha256:" + ("3" * 64)
    rt.bad_images.add(v2_bad)

    b_v1 = json.dumps({"image": v1_good, "port": 80, "mem_limit": "16g", "volumes": ["/:host"]}).encode("utf-8")
    hdrs_v1 = _signed_headers(tok_app, "demo-app", "POST", "/_ops/apps/demo-app/deploy", b_v1)
    code1, res1 = engine.dispatch(method="POST", full_path="/_ops/apps/demo-app/deploy", headers=hdrs_v1, body=b_v1)
    assert code1 == 200
    assert res1["deployed_image"] == v1_good
    assert rt.started_specs[-1]["project"]["port"] == 18101
    assert rt.started_specs[-1]["project"]["mem_limit"] == "256m"

    b_v2 = json.dumps({"image": v2_bad}).encode("utf-8")
    hdrs_v2 = _signed_headers(tok_app, "demo-app", "POST", "/_ops/apps/demo-app/deploy", b_v2)
    code2, res2 = engine.dispatch(method="POST", full_path="/_ops/apps/demo-app/deploy", headers=hdrs_v2, body=b_v2)
    assert code2 == 502
    assert res2["rolled_back"] is True
    assert res2["restored_image"] == v1_good
    assert rt.active_image["demo-app"] == v1_good
    assert "super-secret-jwt" not in res2["logs"]
    assert "[REDACTED]" in res2["logs"]

    rt.slow_deploy_event = threading.Event()
    rt.inside_deploy_event = threading.Event()
    b_v3 = json.dumps({"image": v3_good}).encode("utf-8")

    def call_deploy() -> tuple[int, dict[str, Any]]:
        h = _signed_headers(tok_app, "demo-app", "POST", "/_ops/apps/demo-app/deploy", b_v3)
        return engine.dispatch(method="POST", full_path="/_ops/apps/demo-app/deploy", headers=h, body=b_v3)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(call_deploy)
        assert rt.inside_deploy_event.wait(timeout=2.0)
        f2 = pool.submit(call_deploy)
        c2, _ = f2.result(timeout=2.0)
        rt.slow_deploy_event.set()
        c1, _ = f1.result(timeout=2.0)

    assert sorted([c1, c2]) == [200, 409]
    assert rt.active_image["demo-app"] == v3_good


def test_rollback_failure_preserves_last_healthy_image(
    agent_fixture: tuple[EvalAgentEngine, FakeDockerRuntime, dict[str, Any]],
) -> None:
    engine, rt, ctx = agent_fixture
    tok_app = ctx["tok_app"]
    v1_good = "ghcr.io/example-org/eval-demo-app@sha256:" + ("1" * 64)
    v2_bad = "ghcr.io/example-org/eval-demo-app@sha256:" + ("2" * 64)

    b_v1 = json.dumps({"image": v1_good}).encode("utf-8")
    hdrs_v1 = _signed_headers(tok_app, "demo-app", "POST", "/_ops/apps/demo-app/deploy", b_v1)
    code1, _ = engine.dispatch(method="POST", full_path="/_ops/apps/demo-app/deploy", headers=hdrs_v1, body=b_v1)
    assert code1 == 200

    # Simulate candidate healthcheck failure AND rollback transient failure
    rt.bad_images.add(v2_bad)
    rt.bad_images.add(v1_good)
    b_v2 = json.dumps({"image": v2_bad}).encode("utf-8")
    hdrs_v2 = _signed_headers(tok_app, "demo-app", "POST", "/_ops/apps/demo-app/deploy", b_v2)
    code2, res2 = engine.dispatch(method="POST", full_path="/_ops/apps/demo-app/deploy", headers=hdrs_v2, body=b_v2)
    assert code2 == 502
    assert res2["rolled_back"] is False
    assert res2["restored_image"] is None

    state_file = ctx["state_root"] / "apps" / "demo-app" / "state.json"
    st = json.loads(state_file.read_text(encoding="utf-8"))
    assert st["state"] == "FAILED_NO_FALLBACK"
    assert st["active_image"] is None
    assert st["last_healthy_image"] == v1_good


def test_core_sync_protects_scored_cases_and_archive_verifies_before_stop(
    agent_fixture: tuple[EvalAgentEngine, FakeDockerRuntime, dict[str, Any]],
) -> None:
    engine, rt, ctx = agent_fixture
    tok_survey = ctx["tok_survey"]
    rubric_v1 = (
        "title: Survey\nrubric_version: v1.0\nquestions:\n"
        "  - id: q1\n    type: text\n    prompt: Comment\n    required: true\n"
    )
    cases_2 = (
        json.dumps({"case_id": "C1", "prompt_md": "P1", "outputs": [{"arm_id": "a1", "content_md": "M1"}]})
        + "\n"
        + json.dumps({"case_id": "C2", "prompt_md": "P2", "outputs": [{"arm_id": "a1", "content_md": "M2"}]})
    )
    b_sync = json.dumps({"rubric_yaml": rubric_v1, "cases_jsonl": cases_2}).encode("utf-8")
    h_sync = _signed_headers(tok_survey, "demo-survey", "POST", "/_ops/core/demo-survey/sync", b_sync)
    code, _ = engine.dispatch(method="POST", full_path="/_ops/core/demo-survey/sync", headers=h_sync, body=b_sync)
    assert code == 200

    db_file = ctx["data_root"] / "core" / "demo-survey" / "eval.sqlite"
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "CREATE TABLE submissions (id INTEGER PRIMARY KEY, case_id TEXT, rater_anon_id TEXT, rubric_version TEXT, arm_order_json TEXT, responses_json TEXT, duration_ms INTEGER, submitted_at TEXT)"
    )
    conn.execute(
        "INSERT INTO submissions VALUES (1, 'C2', 'R01', 'v1.0', '[\"a1\"]', '{\"q1\":\"ok\"}', 1200, '2026-12-24T00:00:00Z')"
    )
    conn.commit()
    conn.close()

    cases_only_c1 = json.dumps({"case_id": "C1", "prompt_md": "P1", "outputs": [{"arm_id": "a1", "content_md": "M1"}]})
    b_drop = json.dumps({"rubric_yaml": rubric_v1, "cases_jsonl": cases_only_c1}).encode("utf-8")
    h_drop = _signed_headers(tok_survey, "demo-survey", "POST", "/_ops/core/demo-survey/sync", b_drop)
    code_drop, _ = engine.dispatch(
        method="POST", full_path="/_ops/core/demo-survey/sync", headers=h_drop, body=b_drop
    )
    assert code_drop == 409

    app_db = ctx["data_root"] / "apps" / "demo-app" / "app.sqlite"
    ac = sqlite3.connect(str(app_db))
    ac.executescript("CREATE TABLE notes(id INT PRIMARY KEY, txt TEXT); INSERT INTO notes VALUES (1, 'clinical');")
    ac.commit()
    ac.close()

    with pytest.raises(RuntimeError):
        ctl_mod.archive_project(
            slug="demo-app",
            target_registry=ctx["target_reg"],
            routes_dir=ctx["routes_dir"],
            data_root=ctx["data_root"],
            caddyfile_path=ctx["tmp_path"] / "etc" / "Caddyfile",
            backup_key_path=ctx["tmp_path"] / "nonexistent.key",
            archive_dest=str(ctx["tmp_path"] / "archives"),
            stop_container_fn=rt.remove_container,
            skip_caddy_cli=True,
        )
    assert "demo-app" not in rt.stopped_slugs
    reg_after_fail = json.loads(ctx["target_reg"].read_text(encoding="utf-8"))
    assert next(p for p in reg_after_fail["projects"] if p["slug"] == "demo-app")["status"] == "active"

    key_file = ctx["tmp_path"] / "backup.key"
    key_file.write_text("unit-test-aes-256-secret-passphrase\n", encoding="utf-8")
    res_arc = ctl_mod.archive_project(
        slug="demo-app",
        target_registry=ctx["target_reg"],
        routes_dir=ctx["routes_dir"],
        data_root=ctx["data_root"],
        caddyfile_path=ctx["tmp_path"] / "etc" / "Caddyfile",
        backup_key_path=key_file,
        archive_dest=str(ctx["tmp_path"] / "archives"),
        stop_container_fn=rt.remove_container,
        skip_caddy_cli=True,
    )
    assert res_arc["ok"] is True
    assert res_arc["quick_check"] == "ok"
    assert "demo-app" in rt.stopped_slugs
    assert "410" in (ctx["routes_dir"] / "demo-app.caddy").read_text(encoding="utf-8")

    enc_uri = pathlib.Path(res_arc["archive"]["uri"])
    dec_tar = ctx["tmp_path"] / "restored.tar.gz"
    subprocess.run(
        [
            "openssl",
            "enc",
            "-d",
            "-aes-256-cbc",
            "-pbkdf2",
            "-iter",
            "200000",
            "-md",
            "sha256",
            "-pass",
            f"file:{key_file}",
            "-in",
            str(enc_uri),
            "-out",
            str(dec_tar),
        ],
        check=True,
        timeout=15,
    )
    assert dec_tar.stat().st_size > 0
