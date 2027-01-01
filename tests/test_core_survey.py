"""Unit & integration tests for opl-eval-core (Track A):
- Root portal public_listing=true isolation
- Cookie Path=/<slug>, eval_<slug>_sid, HttpOnly, Secure, SameSite=Lax, and cross-project 401 rejection
- Magic Link 303 cleansing + Referrer-Policy: no-referrer
- Physical admin-tokens isolation (never falls back to <slug>.token) + hashed SQLite admin_sessions + logout revocation
- All 6 question types + deterministic HMAC blind arm ordering + breakpoint resume + duration_ms > 0
- 10 concurrent rater SQLite WAL submissions (zero 'database is locked') + restart persistence + L2 schema validation
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import pathlib
import time

from fastapi.testclient import TestClient
import pytest

from opl_eval_core.app import create_app
from opl_eval_core.models import compute_arm_order, validate_l2_export_record

TEST_BASE_URL = "https://" + "eval.example.org"

SAMPLE_RUBRIC_YAML = """
title: "结直肠癌术后随访建议双盲评测"
description: "请独立评估各候选方案的临床准确性与安全性"
rubric_version: "v1.0"
blind: true
randomize_arms: true
questions:
  - id: clinical_stage_fit
    type: single_choice
    prompt: "候选建议是否匹配分期规范？"
    required: true
    options:
      - { value: "match", label: "完全匹配指南" }
      - { value: "partial", label: "部分匹配" }
      - { value: "mismatch", label: "严重偏离" }
  - id: risk_flags
    type: multi_choice
    prompt: "观察到哪些潜在临床风险？（可多选）"
    required: true
    options:
      - { value: "none", label: "无明显风险" }
      - { value: "over_exam", label: "过度检查" }
      - { value: "missed_followup", label: "漏检高危随访项" }
  - id: safety_score
    type: likert
    prompt: "临床安全性综合评分"
    required: true
    min: 1
    max: 5
    anchors:
      "1": "存在严重安全隐患"
      "5": "完全安全可直接参考"
  - id: preference
    type: pairwise
    prompt: "综合对比哪一份随访方案更优？"
    required: true
    allow_tie: true
  - id: full_ranking
    type: ranking
    prompt: "请对全部候选方案从优到劣排序"
    required: true
  - id: comment
    type: text
    prompt: "关键临床评语与依据"
    required: true
""".strip()

SAMPLE_CASES_JSONL = "\n".join(
    [
        json.dumps(
            {
                "case_id": "CASE_0001",
                "prompt_md": "匿名病例 CASE_0001：IIIA 期结肠癌术后 6 个月完成辅助化疗，CEA 正常，请给出未来 2 年随访计划。",
                "outputs": [
                    {"arm_id": "arm_a", "content_md": "每 3 个月复查 CEA，每 6 个月胸腹盆增强 CT，术后 1 年复查肠镜。"},
                    {"arm_id": "arm_b", "content_md": "每 12 个月复查一次腹部 B 超，术后 3 年再查肠镜。"},
                ],
                "tags": ["stage_iii"],
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {
                "case_id": "CASE_0002",
                "prompt_md": "匿名病例 CASE_0002：I 期直肠癌经腹前切除术后 1 年肠镜未见异常，询问下次肠镜复查间隔。",
                "outputs": [
                    {"arm_id": "arm_a", "content_md": "术后 1 年肠镜正常者，下次推荐间隔 3 年（即术后第 4 年），若仍正常则每 5 年一次。"},
                    {"arm_id": "arm_b", "content_md": "建议每月复查一次全结肠镜以防复发。"},
                ],
                "tags": ["stage_i"],
            },
            ensure_ascii=False,
        ),
    ]
)


@pytest.fixture()
def eval_env(tmp_path: pathlib.Path) -> dict[str, pathlib.Path]:
    reg_path = tmp_path / "etc" / "registry.json"
    admin_tok_dir = tmp_path / "etc" / "admin-tokens"
    data_root = tmp_path / "data"
    reg_path.parent.mkdir(parents=True)
    admin_tok_dir.mkdir(parents=True)

    registry = {
        "schema": "opl_eval_registry.v1",
        "projects": [
            {
                "slug": "proj-alpha",
                "title": "公开盲评项目 Alpha",
                "track": "survey",
                "owner_github": "researcher-a",
                "owner_email": "owner-a@example.org",
                "repo": "example-org/eval-proj-alpha",
                "public_listing": True,
                "deidentified_confirmed": True,
                "status": "active",
                "created_on": "2026-12-24",
                "expires_on": "2027-03-24",
            },
            {
                "slug": "proj-beta",
                "title": "私密盲评项目 Beta",
                "track": "survey",
                "owner_github": "researcher-b",
                "owner_email": "owner-b@example.org",
                "repo": "example-org/eval-proj-beta",
                "public_listing": False,
                "deidentified_confirmed": True,
                "status": "active",
                "created_on": "2026-12-24",
                "expires_on": "2027-03-24",
            },
        ],
    }
    reg_path.write_text(json.dumps(registry), encoding="utf-8")

    for slug in ("proj-alpha", "proj-beta"):
        pdir = data_root / "core" / slug
        pdir.mkdir(parents=True)
        (pdir / "rubric.yaml").write_text(SAMPLE_RUBRIC_YAML, encoding="utf-8")
        (pdir / "cases.jsonl").write_text(SAMPLE_CASES_JSONL, encoding="utf-8")
        (admin_tok_dir / f"{slug}.admin.token").write_text(f"adm-secret-{slug}\n", encoding="utf-8")

    return {"registry": reg_path, "admin_tokens": admin_tok_dir, "data": data_root}


def test_root_portal_hides_private_projects_and_emits_zero_cookies(eval_env: dict[str, pathlib.Path]) -> None:
    app = create_app(
        registry_path=eval_env["registry"],
        data_root=eval_env["data"],
        admin_tokens_dir=eval_env["admin_tokens"],
        cookie_secure=True,
    )
    with TestClient(app, base_url=TEST_BASE_URL) as client:
        r = client.get("/")
        assert r.status_code == 200
        assert "set-cookie" not in {k.lower() for k in r.headers.keys()}
        assert "公开盲评项目 Alpha" in r.text
        assert "/proj-alpha/" in r.text
        assert "私密盲评项目 Beta" not in r.text
        assert "proj-beta" not in r.text

        assert client.get("/_core/static/eval.css").status_code == 200
        assert client.get("/_core/static/eval.js").status_code == 200
        assert client.get("/favicon.ico").status_code == 204
        assert client.get("/healthz").json()["ok"] is True


def test_admin_session_hashing_logout_revocation_and_no_deploy_token_fallback(
    eval_env: dict[str, pathlib.Path],
) -> None:
    # Even if a deploy <slug>.token is accidentally placed next to admin tokens, core MUST NEVER read <slug>.token
    (eval_env["admin_tokens"] / "proj-alpha.token").write_text("deploy-token-must-never-grant-admin\n", encoding="utf-8")

    app = create_app(
        registry_path=eval_env["registry"],
        data_root=eval_env["data"],
        admin_tokens_dir=eval_env["admin_tokens"],
        cookie_secure=True,
    )
    with TestClient(app, base_url=TEST_BASE_URL) as client:
        # 1. Deploy token rejected for both form login and Bearer API
        r_bad = client.post(
            "/proj-alpha/admin/login",
            data={"admin_token": "deploy-token-must-never-grant-admin"},
            follow_redirects=False,
        )
        assert r_bad.status_code == 403
        r_bad_api = client.get(
            "/proj-alpha/admin/api/progress",
            headers={"Authorization": "Bearer deploy-token-must-never-grant-admin"},
        )
        assert r_bad_api.status_code == 403

        # 2. Raw admin_token stuffed directly into eval_proj-alpha_admin Cookie MUST be rejected (403)
        r_raw_ck = client.get(
            "/proj-alpha/admin/api/progress",
            headers={"Cookie": "eval_proj-alpha_admin=adm-secret-proj-alpha"},
        )
        assert r_raw_ck.status_code == 403

        # 3. Valid admin login mints an opaque random session token (NOT plaintext admin_token)
        r_ok = client.post(
            "/proj-alpha/admin/login",
            data={"admin_token": "adm-secret-proj-alpha"},
            follow_redirects=False,
        )
        assert r_ok.status_code == 303
        sc = r_ok.headers["set-cookie"]
        assert "eval_proj-alpha_admin=" in sc
        assert "adm-secret-proj-alpha" not in sc
        assert "Path=/proj-alpha" in sc and "HttpOnly" in sc and "Secure" in sc
        admin_sid = client.cookies.get("eval_proj-alpha_admin", path="/proj-alpha")
        assert admin_sid and admin_sid != "adm-secret-proj-alpha"

        # Session cookie grants admin access
        assert client.get("/proj-alpha/admin/api/progress").status_code == 200

        # 4. Logout revokes session in SQLite: replaying captured admin_sid MUST immediately return 403
        r_out = client.post("/proj-alpha/admin/logout", follow_redirects=False)
        assert r_out.status_code == 303
        r_replay = client.get(
            "/proj-alpha/admin/api/progress",
            headers={"Cookie": f"eval_proj-alpha_admin={admin_sid}"},
        )
        assert r_replay.status_code == 403


def test_cookie_isolation_magic_link_cleansing_and_breakpoint_resume(eval_env: dict[str, pathlib.Path]) -> None:
    app = create_app(
        registry_path=eval_env["registry"],
        data_root=eval_env["data"],
        admin_tokens_dir=eval_env["admin_tokens"],
        cookie_secure=True,
    )
    with TestClient(app, base_url=TEST_BASE_URL) as client:
        r_imp_a = client.post(
            "/proj-alpha/admin/api/raters/import",
            headers={"Authorization": "Bearer adm-secret-proj-alpha"},
            json={"csv_text": "rater_anon_id,display_name,affiliation,group,email\nR01,Dr.A,Hospital-A,senior,a@example.org\n"},
        )
        assert r_imp_a.status_code == 200
        tok_a = r_imp_a.json()["raters"][0]["magic_token"]

        r_imp_b = client.post(
            "/proj-beta/admin/api/raters/import",
            headers={"Authorization": "Bearer adm-secret-proj-beta"},
            json={"csv_text": "rater_anon_id,display_name,affiliation,group,email\nR01,Dr.B,Hospital-B,senior,b@example.org\n"},
        )
        assert r_imp_b.status_code == 200
        tok_b = r_imp_b.json()["raters"][0]["magic_token"]

        r_ml_a = client.get(f"/proj-alpha/?t={tok_a}", follow_redirects=False)
        assert r_ml_a.status_code == 303
        assert r_ml_a.headers["location"] == "/proj-alpha/"
        assert "?t=" not in r_ml_a.headers["location"]
        assert r_ml_a.headers["referrer-policy"] == "no-referrer"
        set_cookie_a = r_ml_a.headers["set-cookie"]
        assert "eval_proj-alpha_sid=" in set_cookie_a
        assert "Path=/proj-alpha" in set_cookie_a
        assert "HttpOnly" in set_cookie_a
        assert "Secure" in set_cookie_a
        assert "SameSite=lax" in set_cookie_a or "SameSite=Lax" in set_cookie_a
        sid_a = client.cookies.get("eval_proj-alpha_sid", path="/proj-alpha")
        assert sid_a

        r_cross = client.get("/proj-beta/api/state", headers={"Cookie": f"eval_proj-beta_sid={sid_a}"})
        assert r_cross.status_code == 401

        r_ml_b = client.get(f"/proj-beta/?t={tok_b}", follow_redirects=False)
        assert r_ml_b.status_code == 303
        set_cookie_b = r_ml_b.headers["set-cookie"]
        assert "eval_proj-beta_sid=" in set_cookie_b
        assert "Path=/proj-beta" in set_cookie_b

        assert client.get("/proj-alpha/api/state").status_code == 200
        assert client.get("/proj-alpha/cases/CASE_0001").status_code == 200
        assert client.get("/proj-beta/api/state").status_code == 200

        state_a1 = client.get("/proj-alpha/api/state").json()
        assert len(state_a1["cases"]) == 2
        c1_view = state_a1["cases"][0]
        assert all("arm_" not in out["label"] for out in c1_view["display_outputs"])

        client.post("/proj-alpha/api/cases/CASE_0001/open")
        time.sleep(0.03)
        sub_res = client.post(
            "/proj-alpha/api/cases/CASE_0001/submit",
            json={
                "duration_ms": 1850,
                "responses": {
                    "clinical_stage_fit": "match",
                    "risk_flags": ["none"],
                    "safety_score": 5,
                    "preference": "slot_0",
                    "full_ranking": ["slot_0", "slot_1"],
                    "comment": "随访周期符合临床指南。",
                },
            },
        )
        assert sub_res.status_code == 200
        assert sub_res.json()["submission"]["duration_ms"] > 0

        state_a2 = client.get("/proj-alpha/api/state").json()
        assert state_a2["cases"][0]["completed"] is True
        assert state_a2["cases"][0]["saved_responses"]["preference"] == "slot_0"
        assert state_a2["cases"][1]["completed"] is False


def test_deterministic_hmac_blind_randomization() -> None:
    salt = "a" * 64
    first = compute_arm_order(salt, "CASE_0001", "R01", ["arm_a", "arm_b"], randomize=True)
    for _ in range(50):
        assert compute_arm_order(salt, "CASE_0001", "R01", ["arm_a", "arm_b"], randomize=True) == first

    orders = {tuple(compute_arm_order(salt, "CASE_0001", f"R{i:02d}", ["arm_a", "arm_b"])) for i in range(1, 21)}
    assert orders == {("arm_a", "arm_b"), ("arm_b", "arm_a")}


def test_10_concurrent_sqlite_wal_writers_persistence_and_l2_export(eval_env: dict[str, pathlib.Path]) -> None:
    app1 = create_app(
        registry_path=eval_env["registry"],
        data_root=eval_env["data"],
        admin_tokens_dir=eval_env["admin_tokens"],
        cookie_secure=False,
    )
    csv_lines = ["rater_anon_id,display_name,affiliation,group,email"] + [
        f"R{i:02d},Doctor{i},Hospital,attending,d{i}@example.org" for i in range(1, 11)
    ]
    with TestClient(app1) as setup_client:
        imp = setup_client.post(
            "/proj-alpha/admin/api/raters/import",
            headers={"Authorization": "Bearer adm-secret-proj-alpha"},
            json={"csv_text": "\n".join(csv_lines)},
        )
        assert imp.status_code == 200
        raters = imp.json()["raters"]

    def run_single_doctor(rater_info: dict[str, str]) -> list[int]:
        statuses: list[int] = []
        with TestClient(app1) as c:
            r_login = c.post("/proj-alpha/auth/login", json={"short_code": rater_info["short_code"]})
            assert r_login.status_code == 200
            for cid in ("CASE_0001", "CASE_0002"):
                c.post(f"/proj-alpha/api/cases/{cid}/open")
                r_sub = c.post(
                    f"/proj-alpha/api/cases/{cid}/submit",
                    json={
                        "duration_ms": 2400,
                        "responses": {
                            "clinical_stage_fit": "match",
                            "risk_flags": ["none", "over_exam"],
                            "safety_score": 4,
                            "preference": "slot_1",
                            "full_ranking": ["slot_1", "slot_0"],
                            "comment": f"Concurrent WAL submission by {rater_info['rater_anon_id']} on {cid}",
                        },
                    },
                )
                statuses.append(r_sub.status_code)
        return statuses

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(run_single_doctor, raters))

    assert all(code == 200 for batch in results for code in batch)
    app1.state.db_pool.close_all()

    app2 = create_app(
        registry_path=eval_env["registry"],
        data_root=eval_env["data"],
        admin_tokens_dir=eval_env["admin_tokens"],
        cookie_secure=False,
    )
    with TestClient(app2) as verify_client:
        exp = verify_client.get(
            "/proj-alpha/admin/export.jsonl",
            headers={"Authorization": "Bearer adm-secret-proj-alpha"},
        )
        assert exp.status_code == 200
        lines = [ln for ln in exp.text.splitlines() if ln.strip()]
        assert len(lines) == 20

        for ln in lines:
            rec = json.loads(ln)
            validate_l2_export_record(rec)
            assert rec["schema_version"] == "opl_eval_export.v1"
            assert rec["project_slug"] == "proj-alpha"
            assert rec["duration_ms"] > 0
            assert rec["responses"]["preference"] in ("arm_a", "arm_b")
    app2.state.db_pool.close_all()


def test_rotate_existing_tokens_revokes_old_sessions(eval_env: dict[str, pathlib.Path]) -> None:
    app = create_app(
        registry_path=eval_env["registry"],
        data_root=eval_env["data"],
        admin_tokens_dir=eval_env["admin_tokens"],
        cookie_secure=False,
    )
    adm_hdr = {"Authorization": "Bearer adm-secret-proj-alpha"}
    with TestClient(app) as client:
        imp = client.post(
            "/proj-alpha/admin/api/raters/import",
            headers=adm_hdr,
            json={
                "csv_text": (
                    "rater_anon_id,display_name,affiliation,group,email\n"
                    "R01,Dr.A,Hospital,senior,a@example.org\n"
                    "R02,Dr.B,Hospital,senior,b@example.org\n"
                )
            },
        )
        assert imp.status_code == 200
        raters = {r["rater_anon_id"]: r for r in imp.json()["raters"]}

        r1_ml = client.get(f"/proj-alpha/?t={raters['R01']['magic_token']}", follow_redirects=False)
        assert r1_ml.status_code == 303
        sid_r1 = r1_ml.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]

        r2_ml = client.get(f"/proj-alpha/?t={raters['R02']['magic_token']}", follow_redirects=False)
        assert r2_ml.status_code == 303
        sid_r2 = r2_ml.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]

        # Non-rotating update preserves existing session
        upd_keep = client.post(
            "/proj-alpha/admin/api/raters/import",
            headers=adm_hdr,
            json={
                "rotate": False,
                "csv_text": "rater_anon_id,display_name,affiliation,group,email\nR01,Dr.A2,Hospital,senior,a2@example.org\n",
            },
        )
        assert upd_keep.status_code == 200
        assert client.get("/proj-alpha/api/state", headers={"Cookie": f"eval_proj-alpha_sid={sid_r1}"}).status_code == 200

        # Rotating R01 revokes R01's old session immediately while leaving R02's intact
        upd_rot = client.post(
            "/proj-alpha/admin/api/raters/import",
            headers=adm_hdr,
            json={
                "rotate": True,
                "csv_text": "rater_anon_id,display_name,affiliation,group,email\nR01,Dr.A2,Hospital,senior,a2@example.org\n",
            },
        )
        assert upd_rot.status_code == 200
        new_tok = upd_rot.json()["raters"][0]["magic_token"]
        assert client.get("/proj-alpha/api/state", headers={"Cookie": f"eval_proj-alpha_sid={sid_r1}"}).status_code == 401
        assert client.get("/proj-alpha/api/state", headers={"Cookie": f"eval_proj-alpha_sid={sid_r2}"}).status_code == 200

        # New token establishes a fresh valid session
        r1_new = client.get(f"/proj-alpha/?t={new_tok}", follow_redirects=False)
        assert r1_new.status_code == 303
        sid_r1_new = r1_new.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]
        assert client.get("/proj-alpha/api/state", headers={"Cookie": f"eval_proj-alpha_sid={sid_r1_new}"}).status_code == 200
    app.state.db_pool.close_all()
