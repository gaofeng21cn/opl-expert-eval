"""Tests for Wave 1 multi-dimensional per_arm grading, subset assignment, and zero-dependency analytics."""

from __future__ import annotations

import csv
import io
import json
import pathlib
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from opl_eval_core.analytics import compute_project_analytics, krippendorff_alpha
from opl_eval_core.app import create_app
from opl_eval_core.models import (
    ValidationError,
    compute_case_order,
    compute_subset_assignments,
    parse_and_validate_rubric,
)

TEST_ORIGIN = "https://" + "eval.example.org"

PER_ARM_RUBRIC = """
title: "多维度 AI 输出双盲评测"
description: "对各候选方案分别从准确性、完整性与安全性打分"
rubric_version: "v2.0"
blind: true
randomize_arms: true
assignment:
  mode: all
  randomize_case_order: false
  min_duration_ms: 3000
questions:
  - id: accuracy
    type: likert
    scope: per_arm
    group: "质量维度"
    prompt: "医学准确性"
    required: true
    min: 1
    max: 5
    anchors:
      "1": "存在明显错误"
      "5": "完全准确"
  - id: completeness
    type: single_choice
    scope: per_arm
    group: "质量维度"
    prompt: "关键信息完整性"
    required: true
    options:
      - { value: "complete", label: "完整" }
      - { value: "partial", label: "部分缺失" }
  - id: defect_tags
    type: multi_choice
    scope: per_arm
    group: "风险筛查"
    prompt: "风险标签"
    required: false
    options:
      - { value: "none", label: "无风险" }
      - { value: "hallucination", label: "幻觉" }
      - { value: "omission", label: "遗漏" }
  - id: arm_note
    type: text
    scope: per_arm
    group: "风险筛查"
    prompt: "分方案评语"
    required: false
  - id: preference
    type: pairwise
    group: "综合比较"
    prompt: "综合对比哪份方案更优"
    required: true
    allow_tie: true
""".strip()


def _setup_project(tmp_path: pathlib.Path, slug: str, rubric_yaml: str, n_cases: int = 4) -> dict[str, pathlib.Path]:
    reg_path = tmp_path / "etc" / "registry.json"
    adm_dir = tmp_path / "etc" / "admin-tokens"
    data_root = tmp_path / "data"
    pdir = data_root / "core" / slug
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    adm_dir.mkdir(parents=True, exist_ok=True)
    pdir.mkdir(parents=True, exist_ok=True)

    reg_path.write_text(
        json.dumps(
            {
                "schema": "opl_eval_registry.v1",
                "projects": [
                    {
                        "slug": slug,
                        "title": "多维评测测试",
                        "track": "survey",
                        "owner_github": "tester",
                        "owner_email": "t@example.org",
                        "repo": "example-org/eval-test",
                        "public_listing": False,
                        "deidentified_confirmed": True,
                        "status": "active",
                        "created_on": "2026-12-26",
                        "expires_on": "2027-03-26",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (adm_dir / f"{slug}.admin.token").write_text("adm-wave1-secret\n", encoding="utf-8")
    (pdir / "rubric.yaml").write_text(rubric_yaml, encoding="utf-8")
    lines = []
    for i in range(1, n_cases + 1):
        lines.append(
            json.dumps(
                {
                    "case_id": f"CASE_{i:04d}",
                    "prompt_md": f"匿名病例 {i}",
                    "outputs": [
                        {"arm_id": "model_alpha", "content_md": f"Alpha 输出 {i}"},
                        {"arm_id": "model_beta", "content_md": f"Beta 输出 {i}"},
                    ],
                },
                ensure_ascii=False,
            )
        )
    (pdir / "cases.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"registry": reg_path, "admin_tokens": adm_dir, "data": data_root}


def test_rubric_validation_rejects_invalid_per_arm_and_subset_config() -> None:
    bad_pairwise = """
title: "bad"
rubric_version: "v1"
questions:
  - { id: p, type: pairwise, scope: per_arm, prompt: "bad" }
"""
    with pytest.raises(ValidationError):
        parse_and_validate_rubric(bad_pairwise)

    bad_subset = """
title: "bad"
rubric_version: "v1"
assignment: { mode: subset }
questions:
  - { id: q, type: likert, prompt: "ok" }
"""
    with pytest.raises(ValidationError):
        parse_and_validate_rubric(bad_subset)

    parsed = parse_and_validate_rubric(PER_ARM_RUBRIC)
    assert parsed["questions"][0]["scope"] == "per_arm"
    assert parsed["questions"][0]["group"] == "质量维度"
    assert parsed["assignment"]["min_duration_ms"] == 3000


def test_per_arm_blind_unblind_resume_csv_export_and_analytics_api(tmp_path: pathlib.Path) -> None:
    env = _setup_project(tmp_path, "md-eval", PER_ARM_RUBRIC, n_cases=2)
    app = create_app(
        registry_path=env["registry"],
        data_root=env["data"],
        admin_tokens_dir=env["admin_tokens"],
        public_origin=TEST_ORIGIN,
        cookie_secure=False,
    )
    adm_hdr = {"Authorization": "Bearer adm-wave1-secret"}
    with TestClient(app, base_url=TEST_ORIGIN) as client:
        imp = client.post(
            "/md-eval/admin/api/raters/import",
            headers=adm_hdr,
            json={"csv_text": "rater_anon_id,display_name,affiliation,group,email\nR01,Dr1,H1,senior,r1@example.org\nR02,Dr2,H1,junior,r2@example.org\n"},
        )
        assert imp.status_code == 200
        raters = imp.json()["raters"]

        # R01 submits using blind slot_0/slot_1 keys (mapped deterministically for test verification)
        assert client.post("/md-eval/auth/login", json={"short_code": raters[0]["short_code"]}).status_code == 200
        st1 = client.get("/md-eval/api/state").json()
        assert st1["cases"][0]["case_id"] == "CASE_0001"
        sub1 = client.post(
            "/md-eval/api/cases/CASE_0001/submit",
            json={
                "duration_ms": 1200,  # below 3000ms QC threshold
                "responses": {
                    "accuracy": {"model_alpha": 5, "model_beta": 2},
                    "completeness": {"model_alpha": "complete", "model_beta": "partial"},
                    "defect_tags": {"model_alpha": ["none"], "model_beta": ["omission"]},
                    "arm_note": {"model_alpha": "清晰", "model_beta": "略简略"},
                    "preference": "model_alpha",
                },
            },
        )
        assert sub1.status_code == 200

        # Resume view maps canonical arm_ids back onto blind slot keys
        st1_resume = client.get("/md-eval/api/state").json()
        assert st1_resume["cases"][0]["completed"] is True
        resumed_acc = st1_resume["cases"][0]["saved_responses"]["accuracy"]
        assert set(resumed_acc.keys()) == {"slot_0", "slot_1"}
        assert set(resumed_acc.values()) == {5, 2}
        assert st1_resume["cases"][0]["saved_responses"]["preference"] in ("slot_0", "slot_1")

        # Invalid missing arm must be rejected with 422
        bad = client.post(
            "/md-eval/api/cases/CASE_0002/submit",
            json={
                "duration_ms": 5000,
                "responses": {
                    "accuracy": {"slot_0": 4},
                    "completeness": {"slot_0": "complete", "slot_1": "complete"},
                    "preference": "slot_0",
                },
            },
        )
        assert bad.status_code == 422

        # R02 rates CASE_0001 with explicitly opposite arm judgments to deterministically exercise IRR & disagreement detection
        client.post("/md-eval/auth/logout")
        assert client.post("/md-eval/auth/login", json={"short_code": raters[1]["short_code"]}).status_code == 200
        sub2 = client.post(
            "/md-eval/api/cases/CASE_0001/submit",
            json={
                "duration_ms": 8000,
                "responses": {
                    "accuracy": {"model_alpha": 1, "model_beta": 5},
                    "completeness": {"model_alpha": "partial", "model_beta": "complete"},
                    "defect_tags": {"model_alpha": ["hallucination"], "model_beta": ["none"]},
                    "arm_note": {"model_alpha": "存疑", "model_beta": "规范"},
                    "preference": "model_beta",
                },
            },
        )
        assert sub2.status_code == 200

        # Verify L2 JSONL unblinded arm_ids
        jsonl = client.get("/md-eval/admin/export.jsonl", headers=adm_hdr)
        assert jsonl.status_code == 200
        recs = [json.loads(ln) for ln in jsonl.text.splitlines() if ln.strip()]
        assert len(recs) == 2
        for rec in recs:
            assert set(rec["responses"]["accuracy"].keys()) == {"model_alpha", "model_beta"}

        # Verify flattened CSV columns <qid>__<arm_id>
        csv_resp = client.get("/md-eval/admin/export.csv", headers=adm_hdr)
        assert csv_resp.status_code == 200
        reader = csv.DictReader(io.StringIO(csv_resp.text))
        assert "accuracy__model_alpha" in (reader.fieldnames or [])
        assert "accuracy__model_beta" in (reader.fieldnames or [])
        assert "completeness__model_alpha" in (reader.fieldnames or [])
        assert "preference" in (reader.fieldnames or [])

        # Summary API & downloadable report.json require admin auth
        assert client.get("/md-eval/admin/api/summary").status_code == 403
        summary_resp = client.get("/md-eval/admin/api/summary", headers=adm_hdr)
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert summary["overview"]["total_submissions"] == 2
        assert summary["quality_control"]["fast_submissions_count"] == 1
        assert summary["quality_control"]["disagreed_cases_count"] >= 1

        report_resp = client.get("/md-eval/admin/report.json", headers=adm_hdr)
        assert report_resp.status_code == 200
        assert "attachment;" in report_resp.headers["content-disposition"]

        # Admin HTML dashboard renders analytics section cleanly
        assert client.post("/md-eval/admin/login", data={"admin_token": "adm-wave1-secret"}, follow_redirects=False).status_code == 303
        adm_html = client.get("/md-eval/admin/")
        assert adm_html.status_code == 200
        assert "统计汇总、一致性与质控" in adm_html.text
        assert "Krippendorff" in adm_html.text
    app.state.db_pool.close_all()


def test_subset_assignment_balanced_stratified_and_monotonic(tmp_path: pathlib.Path) -> None:
    salt = "f" * 64
    case_ids = [f"CASE_{i:04d}" for i in range(1, 13)]
    raters = [
        {"rater_anon_id": f"R{i:02d}", "group": "senior" if i <= 3 else "junior"}
        for i in range(1, 7)
    ]
    assigned = compute_subset_assignments(
        salt,
        case_ids,
        raters,
        raters_per_case=3,
        stratify_by_group=True,
        sentinel_case_ids=["CASE_0001"],
    )
    # Sentinel goes to all 6 raters; remaining 11 cases * 3 = 33 slots across 6 raters -> each gets 5 or 6 non-sentinel
    assert all("CASE_0001" in lst for lst in assigned.values())
    counts_by_case = {cid: sum(1 for lst in assigned.values() if cid in lst) for cid in case_ids}
    assert counts_by_case["CASE_0001"] == 6
    assert all(counts_by_case[cid] == 3 for cid in case_ids[1:])
    loads = [len(lst) for lst in assigned.values()]
    assert max(loads) - min(loads) <= 1

    # Case order randomization is deterministic and preserves full set
    o1 = compute_case_order(salt, "R01", case_ids, randomize=True)
    o2 = compute_case_order(salt, "R01", case_ids, randomize=True)
    assert o1 == o2 and set(o1) == set(case_ids)

    # DB persistence: unassigned case returns 404; adding a new rater does not wipe existing assignments
    subset_yaml = """
title: "分组交叉派单测试"
rubric_version: "v1.0"
assignment:
  mode: subset
  raters_per_case: 2
  stratify_by_group: true
  randomize_case_order: true
  sentinel_case_ids: ["CASE_0001"]
questions:
  - { id: score, type: likert, scope: per_arm, prompt: "总分", min: 1, max: 5 }
"""
    env = _setup_project(tmp_path, "sub-eval", subset_yaml, n_cases=6)
    app = create_app(
        registry_path=env["registry"],
        data_root=env["data"],
        admin_tokens_dir=env["admin_tokens"],
        cookie_secure=False,
    )
    adm_hdr = {"Authorization": "Bearer adm-wave1-secret"}
    with TestClient(app) as client:
        imp = client.post(
            "/sub-eval/admin/api/raters/import",
            headers=adm_hdr,
            json={
                "csv_text": (
                    "rater_anon_id,display_name,affiliation,group,email\n"
                    "R01,A,H,senior,a@example.org\n"
                    "R02,B,H,senior,b@example.org\n"
                    "R03,C,H,junior,c@example.org\n"
                    "R04,D,H,junior,d@example.org\n"
                )
            },
        )
        raters_info = imp.json()["raters"]
        client.post("/sub-eval/auth/login", json={"short_code": raters_info[0]["short_code"]})
        st_r1 = client.get("/sub-eval/api/state").json()
        assert "assignment" not in st_r1["rubric"]
        assert "sentinel_case_ids" not in json.dumps(st_r1["rubric"])
        r1_cases = [c["case_id"] for c in st_r1["cases"]]
        assert "CASE_0001" in r1_cases
        assert len(r1_cases) < 6

        unassigned = next(cid for cid in [f"CASE_{i:04d}" for i in range(1, 7)] if cid not in r1_cases)
        assert client.get(f"/sub-eval/cases/{unassigned}").status_code == 404
        assert client.post(f"/sub-eval/api/cases/{unassigned}/open").status_code == 404

        # Adding R05 must NOT mutate R01's existing assigned cases
        imp_r05 = client.post(
            "/sub-eval/admin/api/raters/import",
            headers=adm_hdr,
            json={"csv_text": "rater_anon_id,display_name,affiliation,group,email\nR05,E,H,junior,e@example.org\n"},
        )
        st_r1_after = client.get("/sub-eval/api/state").json()
        assert "assignment" not in st_r1_after["rubric"]
        assert [c["case_id"] for c in st_r1_after["cases"]] == r1_cases
        # Verify cached rubric was not mutated: R05 still receives sentinel CASE_0001
        r05_code = imp_r05.json()["raters"][0]["short_code"]
        client.post("/sub-eval/auth/logout")
        assert client.post("/sub-eval/auth/login", json={"short_code": r05_code}).status_code == 200
        st_r5 = client.get("/sub-eval/api/state").json()
        assert "assignment" not in st_r5["rubric"]
        assert "CASE_0001" in [c["case_id"] for c in st_r5["cases"]]
    app.state.db_pool.close_all()


def test_pairwise_multi_arm_tie_weight_normalized() -> None:
    rubric = parse_and_validate_rubric(
        """
title: "多臂 Pairwise 归一化"
rubric_version: "v1.0"
questions:
  - { id: pref, type: pairwise, prompt: "更优方案", allow_tie: true }
"""
    )
    recs_k2 = [
        {
            "case_id": "C1",
            "rater_anon_id": "R1",
            "arm_order": ["a", "b"],
            "responses": {"pref": "tie"},
            "duration_ms": 5000,
        },
    ]
    pw_k2 = compute_project_analytics(rubric, None, recs_k2)["question_summaries"][0]["by_arm"]
    assert pw_k2["a"]["win_rate"] == 0.5
    assert pw_k2["b"]["win_rate"] == 0.5
    assert round(sum(v["win_rate"] for v in pw_k2.values()), 4) == 1.0

    recs_k3 = [
        {
            "case_id": "C1",
            "rater_anon_id": "R1",
            "arm_order": ["a", "b", "c"],
            "responses": {"pref": "tie"},
            "duration_ms": 5000,
        },
    ]
    pw_k3 = compute_project_analytics(rubric, None, recs_k3)["question_summaries"][0]["by_arm"]
    assert all(pw_k3[k]["win_rate"] == round(1.0 / 3.0, 4) for k in ("a", "b", "c"))
    assert abs(sum(v["win_rate"] for v in pw_k3.values()) - 1.0) < 1e-3

    recs_k3_mixed = [
        {
            "case_id": "C1",
            "rater_anon_id": "R1",
            "arm_order": ["a", "b", "c"],
            "responses": {"pref": "tie"},
            "duration_ms": 5000,
        },
        {
            "case_id": "C2",
            "rater_anon_id": "R1",
            "arm_order": ["a", "b", "c"],
            "responses": {"pref": "a"},
            "duration_ms": 5000,
        },
    ]
    pw_k3_mix = compute_project_analytics(rubric, None, recs_k3_mixed)["question_summaries"][0]["by_arm"]
    assert abs(sum(v["win_rate"] for v in pw_k3_mix.values()) - 1.0) < 1e-3


def test_krippendorff_alpha_analytics_qc_and_cli(tmp_path: pathlib.Path) -> None:
    perfect = krippendorff_alpha([[5, 5, 5], [2, 2], [4, 4, 4]], level="interval")
    assert perfect["alpha"] == 1.0
    assert perfect["exact_agreement"] == 1.0
    assert perfect["within_one_agreement"] == 1.0

    # With missingness & mild 1-point discrepancy
    mild = krippendorff_alpha([[5, 4], [2, 2, 3], [1, 1], [4, 5]], level="interval")
    assert mild["alpha"] is not None and 0.7 < mild["alpha"] < 1.0
    assert mild["within_one_agreement"] == 1.0

    rubric = parse_and_validate_rubric(PER_ARM_RUBRIC)
    recs = []
    for i in range(1, 7):
        recs.append(
            {
                "schema_version": "opl_eval_export.v1",
                "project_slug": "demo",
                "rubric_version": "v2.0",
                "case_id": f"CASE_{i:04d}",
                "rater_anon_id": "R01",
                "arm_order": ["model_alpha", "model_beta"],
                "responses": {
                    "accuracy": {"model_alpha": 5, "model_beta": 5},  # straight-lining
                    "completeness": {"model_alpha": "complete", "model_beta": "complete"},
                    "preference": "model_alpha",  # always slot_0
                },
                "duration_ms": 1500 if i == 1 else 9000,
                "submitted_at": "2026-12-26T00:00:00Z",
            }
        )
    summary = compute_project_analytics(rubric, None, recs)
    assert summary["quality_control"]["fast_submissions_count"] == 1
    sl_qids = {x["question_id"] for x in summary["quality_control"]["straight_lining_raters"]}
    assert "accuracy" in sl_qids and "preference" in sl_qids

    # Offline CLI smoke test
    rub_path = tmp_path / "rubric.yaml"
    exp_path = tmp_path / "export.jsonl"
    rub_path.write_text(PER_ARM_RUBRIC, encoding="utf-8")
    exp_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "opl_eval_core.analyze_cli", "--rubric", str(rub_path), "--export", str(exp_path), "--format", "md"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Evaluation Analytics Summary" in proc.stdout
    assert "Krippendorff" in proc.stdout
