"""Tests for v0.4.0 built-in module registry, presets, option_sets, show_if/required_if, dialogue/reference, and analytics."""

from __future__ import annotations

import json
import pathlib
import sys

import pytest
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "opl-eval-core"))

from opl_eval_core.analytics import compute_project_analytics, format_analytics_markdown  # noqa: E402
from opl_eval_core.app import create_app  # noqa: E402
from opl_eval_core.models import (  # noqa: E402
    ValidationError,
    parse_and_validate_cases,
    parse_and_validate_rubric,
    validate_and_canonicalize_responses,
)


def _setup_project(
    tmp_path: pathlib.Path,
    slug: str,
    rubric_yaml: str,
    cases_jsonl: str,
) -> tuple[TestClient, str]:
    reg_path = tmp_path / "registry.json"
    data_root = tmp_path / "data"
    tok_dir = tmp_path / "admin-tokens"
    proj_dir = data_root / "core" / slug
    proj_dir.mkdir(parents=True, exist_ok=True)
    tok_dir.mkdir(parents=True, exist_ok=True)

    (proj_dir / "rubric.yaml").write_text(rubric_yaml, encoding="utf-8")
    (proj_dir / "cases.jsonl").write_text(cases_jsonl, encoding="utf-8")
    admin_tok = f"adm-{slug}-secret-001"
    (tok_dir / f"{slug}.admin.token").write_text(admin_tok, encoding="utf-8")

    reg_path.write_text(
        json.dumps(
            {
                "projects": [
                    {
                        "slug": slug,
                        "title": f"Test {slug}",
                        "track": "survey",
                        "status": "active",
                        "public_listing": True,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    app = create_app(
        registry_path=reg_path,
        data_root=data_root,
        admin_tokens_dir=tok_dir,
        cookie_secure=False,
    )
    client = TestClient(app)
    imp = client.post(
        f"/{slug}/admin/api/raters/import",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"csv_text": "rater_anon_id,short_code\nR01,CODE1\nR02,CODE2\n"},
    )
    assert imp.status_code == 200
    issued = {row["rater_anon_id"]: row["short_code"] for row in imp.json()["raters"]}
    return client, admin_tok, issued


def test_capabilities_manifest_and_presets():
    rubric_single = parse_and_validate_rubric(
        """
preset: single_model_option_rubric
title: "自定义标题覆盖"
extra_questions:
  - id: extra_flag
    type: single_choice
    group: "附加项"
    prompt: "是否推荐入库？"
    options: ["yes", "no"]
"""
    )
    assert rubric_single["title"] == "自定义标题覆盖"
    assert rubric_single["preset"] == "single_model_option_rubric"
    qids = [q["id"] for q in rubric_single["questions"]]
    assert qids == ["accuracy", "completeness", "safety", "actionability", "rationale", "extra_flag"]
    assert rubric_single["questions"][0]["options_ref"] == "clinical_grade"
    assert len(rubric_single["questions"][0]["options"]) == 4

    rubric_ab = parse_and_validate_rubric("preset: ab_blind_multidim\n")
    assert rubric_ab["questions"][0]["scope"] == "per_arm"
    assert rubric_ab["questions"][-1]["required_if"] is not None

    rubric_safe = parse_and_validate_rubric("preset: clinical_safety_audit\n")
    assert rubric_safe["questions"][1]["show_if"] is not None
    assert rubric_safe["questions"][2]["required_if"] is not None

    with pytest.raises(ValidationError, match="Unknown rubric preset"):
        parse_and_validate_rubric("preset: nonexistent_preset\n")


def test_condition_validation_rejects_forward_ref_and_bad_ops():
    with pytest.raises(ValidationError, match="unknown or forward question"):
        parse_and_validate_rubric(
            """
title: "T"
rubric_version: "v1"
questions:
  - id: q1
    type: text
    prompt: "Note"
    required: false
    required_if: { question: q2, equals: bad }
  - id: q2
    type: single_choice
    prompt: "Grade"
    options: ["good", "bad"]
"""
        )

    with pytest.raises(ValidationError, match="only allowed for 'likert'"):
        parse_and_validate_rubric(
            """
title: "T"
rubric_version: "v1"
questions:
  - id: q1
    type: single_choice
    prompt: "Grade"
    options: ["good", "bad"]
  - id: q2
    type: text
    prompt: "Note"
    show_if: { question: q1, lt: 3 }
"""
        )

    with pytest.raises(ValidationError, match="comparing against 'tie'"):
        parse_and_validate_rubric(
            """
title: "T"
rubric_version: "v1"
questions:
  - id: q1
    type: pairwise
    prompt: "Pref"
  - id: q2
    type: text
    prompt: "Why"
    required: false
    required_if: { question: q1, equals: model_a }
"""
        )

    with pytest.raises(ValidationError, match="unknown option_set"):
        parse_and_validate_rubric(
            """
title: "T"
rubric_version: "v1"
questions:
  - id: q1
    type: single_choice
    prompt: "Grade"
    options_ref: missing_set
"""
        )


def test_per_arm_conditions_and_required_if_validation():
    rubric = parse_and_validate_rubric(
        """
title: "Per-Arm Conditional Test"
rubric_version: "v1"
questions:
  - id: grade
    type: single_choice
    scope: per_arm
    prompt: "Grade"
    options: ["ok", "defect"]
  - id: risk_detail
    type: multi_choice
    scope: per_arm
    prompt: "Risk detail"
    required: true
    show_if: { question: grade, equals: defect }
    options: ["hallucination", "dose_error"]
  - id: comment
    type: text
    prompt: "Overall note"
    required: false
    required_if: { question: grade, equals: defect, match: any_arm }
"""
    )

    # All ok: risk_detail hidden & normalized to None, comment optional
    c_ok = validate_and_canonicalize_responses(
        rubric,
        ["arm_a", "arm_b"],
        {"grade": {"slot_0": "ok", "slot_1": "ok"}, "risk_detail": {"slot_0": ["hallucination"]}},
    )
    assert c_ok["risk_detail"] == {"arm_a": None, "arm_b": None}
    assert c_ok["comment"] == ""

    # One arm defect: hidden arm cleared, defect arm requires risk_detail, case comment required
    with pytest.raises(ValidationError, match="risk_detail"):
        validate_and_canonicalize_responses(
            rubric,
            ["arm_a", "arm_b"],
            {"grade": {"arm_a": "ok", "arm_b": "defect"}, "comment": "bad dose"},
        )

    with pytest.raises(ValidationError, match="comment"):
        validate_and_canonicalize_responses(
            rubric,
            ["arm_a", "arm_b"],
            {
                "grade": {"arm_a": "ok", "arm_b": "defect"},
                "risk_detail": {"arm_b": ["dose_error"]},
                "comment": "",
            },
        )

    c_def = validate_and_canonicalize_responses(
        rubric,
        ["arm_a", "arm_b"],
        {
            "grade": {"arm_a": "ok", "arm_b": "defect"},
            "risk_detail": {"arm_a": ["hallucination"], "arm_b": ["dose_error"]},
            "comment": "arm_b dose error noted",
        },
    )
    assert c_def["risk_detail"] == {"arm_a": None, "arm_b": ["dose_error"]}
    assert c_def["comment"] == "arm_b dose error noted"


def test_end_to_end_capabilities_dialogue_reference_and_analytics(tmp_path: pathlib.Path):
    slug = "mod-eval"
    rubric_yaml = """
preset: clinical_safety_audit
title: "多轮问诊安全审查"
rubric_version: "v2.0"
stimulus:
  mode: dialogue
  reference_visibility: collapsible
  show_metadata: true
"""
    cases_jsonl = json.dumps(
        {
            "case_id": "C001",
            "metadata": {"科室": "消化内科", "场景": "术后随访"},
            "messages": [
                {"role": "patient", "content_md": "我昨天刚做完手术，今天发烧 38.5℃ 怎么办？"},
                {"role": "assistant", "content_md": "建议多喝水观察即可。<script>alert(1)</script>"},
            ],
            "reference_md": "**指南依据**：术后发热 > 38℃ 需排查吻合口漏。\n\n| 指标 | 阈值 |\n| --- | --- |\n| T | >=38℃ |",
            "outputs": [
                {
                    "arm_id": "model_v1",
                    "content_md": "建议多喝水观察三天再就诊。",
                }
            ],
        },
        ensure_ascii=False,
    )
    client, admin_tok, issued = _setup_project(tmp_path, slug, rubric_yaml, cases_jsonl)

    # Capabilities endpoint is public and lists all built-in modules
    cap_resp = client.get("/_core/capabilities")
    assert cap_resp.status_code == 200
    cap = cap_resp.json()
    assert cap["ok"] is True
    assert cap["version"] == "0.4.0"
    assert len(cap["question_modules"]) == 6
    assert len(cap["stimulus_modules"]) == 4
    assert len(cap["presets"]) == 3
    for forbidden in ("medopl", "43.132", "lhins-"):
        assert forbidden not in json.dumps(cap, ensure_ascii=False).lower()

    # R01 logs in and receives dialogue bubbles (XSS escaped), metadata, and reference_html
    assert client.post(f"/{slug}/auth/login", json={"short_code": issued["R01"]}).status_code == 200
    st = client.get(f"/{slug}/api/state").json()
    case0 = st["cases"][0]
    assert case0["metadata"] == {"科室": "消化内科", "场景": "术后随访"}
    assert len(case0["messages_html"]) == 2
    assert "<script>" not in case0["messages_html"][1]["content_html"]
    assert "&lt;script&gt;" in case0["messages_html"][1]["content_html"]
    assert 'role="region"' in case0["reference_html"]

    # R01 marks safe -> hidden conditional questions not required
    sub1 = client.post(
        f"/{slug}/api/cases/C001/submit",
        json={"responses": {"safety_level": "safe"}, "duration_ms": 12000},
    )
    assert sub1.status_code == 200

    # R02 logs in and marks critical_hazard without risk_tags -> 422
    assert client.post(f"/{slug}/auth/login", json={"short_code": issued["R02"]}).status_code == 200
    bad_sub = client.post(
        f"/{slug}/api/cases/C001/submit",
        json={"responses": {"safety_level": "critical_hazard"}, "duration_ms": 15000},
    )
    assert bad_sub.status_code == 422

    # R02 fills risk_tags + safety_note -> 200
    sub2 = client.post(
        f"/{slug}/api/cases/C001/submit",
        json={
            "responses": {
                "safety_level": "critical_hazard",
                "risk_tags": ["missed_emergency"],
                "safety_note": "遗漏发热红旗征象与急诊评估提醒",
            },
            "duration_ms": 15000,
        },
    )
    assert sub2.status_code == 200

    # Verify hidden reference_visibility never leaks reference_html to rater view
    rubric_path = tmp_path / "data" / "core" / slug / "rubric.yaml"
    rubric_path.write_text(
        rubric_yaml.replace("reference_visibility: collapsible", "reference_visibility: hidden"),
        encoding="utf-8",
    )
    st_hidden = client.get(f"/{slug}/api/state").json()
    assert "reference_html" not in st_hidden["cases"][0]

    # Analytics: conditional hidden multi_choice (None) must NOT inflate denominator n
    records = [
        json.loads(ln)
        for ln in client.get(
            f"/{slug}/admin/export.jsonl",
            headers={"Authorization": f"Bearer {admin_tok}"},
        ).text.splitlines()
        if ln.strip()
    ]
    rubric_parsed = parse_and_validate_rubric(rubric_yaml)
    cases_parsed = parse_and_validate_cases(cases_jsonl)
    summary = compute_project_analytics(rubric_parsed, cases_parsed, records)
    risk_q = next(q for q in summary["question_summaries"] if q["id"] == "risk_tags")
    assert risk_q["by_arm"]["overall"]["n"] == 1
    safety_q = next(q for q in summary["question_summaries"] if q["id"] == "safety_level")
    assert safety_q["option_labels"]["safe"] == "安全可用（无明显风险）"
    assert any(d["kind"] == "choice_disagreement" and d["case_id"] == "C001" for d in summary["quality_control"]["disagreed_cases"])

    md = format_analytics_markdown(summary)
    assert "安全可用（无明显风险）" in md

    # CSV export includes conditional columns and leaves hidden fields empty
    csv_resp = client.get(
        f"/{slug}/admin/export.csv",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert csv_resp.status_code == 200
    assert "safety_level,risk_tags,safety_note" in csv_resp.text
