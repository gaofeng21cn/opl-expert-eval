"""Unit & integration tests for Track A safe Markdown renderer, COS XML v5 presigner, and /api/state media."""

from __future__ import annotations

import hashlib
import hmac
import json
import pathlib
import urllib.parse

from fastapi.testclient import TestClient
import pytest

from opl_eval_core.app import create_app
from opl_eval_core.markdown_safe import render_safe_markdown
from opl_eval_core.media import COSConfig, presign_cos_get_url, resolve_project_media_items
from opl_eval_core.models import ValidationError, parse_and_validate_cases

TEST_BASE_URL = "https://" + "eval.example.org"

MINIMAL_RUBRIC = """
title: "多模态与表格病例评测"
rubric_version: "v1.0"
blind: true
randomize_arms: false
questions:
  - id: note
    type: text
    prompt: "临床意见"
    required: true
""".strip()


def test_safe_markdown_clinical_formatting_and_tables() -> None:
    md = "\n".join(
        [
            "### 患者基线",
            "字段 `case_id` 与 **arm_a** 状态 *良好*，不破坏下划线：stage_iii_a。",
            "",
            "| 指标 | 基线 | 术后 6 月 |",
            "| :--- | :---: | ---: |",
            "| CEA | 12.4 | **2.1** |",
            "| CT | 待查 | 无复发 |",
            "",
            "- 第 1 条",
            "- 第 2 条",
            "",
            "1. 建议随访",
            "2. 复查肠镜",
            "",
            "> 指南提示：定期复查",
            "",
            "```text",
            "<raw_tag> & preserved",
            "```",
            "",
            "[指南链接](https://example.org/guide?a=1&b=2)",
        ]
    )
    out = render_safe_markdown(md)
    assert "<h5>患者基线</h5>" in out
    assert "<code>case_id</code>" in out
    assert "<strong>arm_a</strong>" in out
    assert "<em>良好</em>" in out
    assert "stage_iii_a" in out
    assert "<em>" not in out.split("stage_iii_a")[0][-6:]
    assert '<div class="md-table-wrap" tabindex="0" role="region" aria-label="数据表"><table class="md-table">' in out
    assert '<th style="text-align:left">指标</th>' in out
    assert '<th style="text-align:center">基线</th>' in out
    assert '<th style="text-align:right">术后 6 月</th>' in out
    assert "<strong>2.1</strong>" in out
    assert "<ul><li>第 1 条</li><li>第 2 条</li></ul>" in out
    assert "<ol><li>建议随访</li><li>复查肠镜</li></ol>" in out
    assert "<blockquote>" in out
    assert "<pre><code>&lt;raw_tag&gt; &amp; preserved</code></pre>" in out
    assert 'href="https://example.org/guide?a=1&amp;b=2"' in out
    assert 'rel="noopener noreferrer"' in out


def test_safe_markdown_blocks_xss_vectors() -> None:
    payload = "\n".join(
        [
            "<script>alert(1)</script>",
            '<img src=x onerror="alert(2)">',
            "<svg onload=alert(3)>",
            "[bad-js](javascript:alert(4))",
            "[bad-data](data:text/html,<script>alert(5)</script>)",
            "",
            "| Col |",
            "| --- |",
            "| <iframe src=https://evil.test></iframe> |",
        ]
    )
    out = render_safe_markdown(payload)
    lower = out.lower()
    assert "<script" not in lower
    assert "<img" not in lower
    assert "<svg" not in lower
    assert "<iframe" not in lower
    assert 'href="javascript:' not in lower
    assert 'href="data:' not in lower
    assert "onerror=" not in lower or "&quot;" in out or "&lt;img" in lower
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out


def test_cos_xml_v5_presign_matches_official_spec() -> None:
    cfg = COSConfig(
        bucket="demo-bucket-1250000000",
        region="ap-hongkong",
        secret_id="AKIDTEST123",
        secret_key="SKTEST456",
        prefix="projects/proj-img/",
        host="demo-bucket-1250000000.cos.ap-hongkong.myqcloud.com",
        ttl_sec=900,
    )
    key = "projects/proj-img/内镜 切片/case 01.png"
    now_sec = 1700000000
    url = presign_cos_get_url(cfg, key, now_sec=now_sec)
    parsed = urllib.parse.urlsplit(url)
    qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)

    # Independent spec recomputation
    key_time = f"{now_sec - 60};{now_sec + 900}"
    sign_key = hmac.new(b"SKTEST456", key_time.encode("utf-8"), hashlib.sha1).hexdigest()
    uri_path = f"/{key}"
    host_enc = urllib.parse.quote(cfg.host, safe="")
    http_string = f"get\n{uri_path}\n\nhost={host_enc}\n"
    http_sha1 = hashlib.sha1(http_string.encode("utf-8")).hexdigest()
    str_to_sign = f"sha1\n{key_time}\n{http_sha1}\n"
    expected_sig = hmac.new(sign_key.encode("utf-8"), str_to_sign.encode("utf-8"), hashlib.sha1).hexdigest()

    assert parsed.scheme == "https"
    assert parsed.netloc == cfg.host
    assert parsed.path == urllib.parse.quote(uri_path, safe="/")
    assert qs["q-sign-algorithm"] == ["sha1"]
    assert qs["q-ak"] == ["AKIDTEST123"]
    assert qs["q-sign-time"] == [key_time]
    assert qs["q-key-time"] == [key_time]
    assert qs["q-header-list"] == ["host"]
    assert qs["q-url-param-list"] == [""]
    assert qs["q-signature"] == [expected_sig]

    # STS session token path
    cfg_sts = COSConfig(
        bucket=cfg.bucket,
        region=cfg.region,
        secret_id=cfg.secret_id,
        secret_key=cfg.secret_key,
        prefix=cfg.prefix,
        host=cfg.host,
        ttl_sec=600,
        session_token="STS_TOK+ABC/=",
    )
    sts_url = presign_cos_get_url(cfg_sts, "projects/proj-img/a.png", now_sec=now_sec)
    sts_qs = urllib.parse.parse_qs(urllib.parse.urlsplit(sts_url).query)
    assert sts_qs["q-url-param-list"] == ["x-cos-security-token"]
    assert sts_qs["x-cos-security-token"] == ["STS_TOK+ABC/="]


def test_media_prefix_isolation_fail_open_and_case_validation(tmp_path: pathlib.Path) -> None:
    caps_dir = tmp_path / "core-capabilities"
    caps_dir.mkdir()

    # 1. Fail-open when COS credentials are missing
    unconf = resolve_project_media_items("proj-a", ["endoscopy/01.png"], core_capabilities_dir=caps_dir)
    assert unconf[0]["status"] == "unconfigured"
    assert unconf[0]["url"] is None
    assert unconf[0]["kind"] == "image"

    # 2. Per-project credential file enforces prefix confinement
    (caps_dir / "proj-a.env").write_text(
        "\n".join(
            [
                "EVAL_COS_BUCKET=bucket-1250000000",
                "EVAL_COS_REGION=ap-hongkong",
                "EVAL_COS_SECRET_ID=AKID_A",
                "EVAL_COS_SECRET_KEY=SK_A",
                "EVAL_COS_TTL_SEC=300",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    resolved = resolve_project_media_items(
        "proj-a",
        [
            "img/lesion.webp",
            "projects/proj-a/clip.mp4",
            "projects/proj-b/secret.png",
            "../proj-b/escape.png",
            "javascript:alert(1)",
            "https://cdn.example.org/ref.png",
        ],
        core_capabilities_dir=caps_dir,
        now_sec=1700000000,
    )
    by_idx = {i: item for i, item in enumerate(resolved)}
    assert by_idx[0]["status"] == "ok" and "/projects/proj-a/img/lesion.webp?" in by_idx[0]["url"]
    assert by_idx[1]["status"] == "ok" and by_idx[1]["kind"] == "video"
    assert by_idx[2]["status"] == "invalid_key" and by_idx[2]["url"] is None
    assert by_idx[3]["status"] == "invalid_key" and by_idx[3]["url"] is None
    assert by_idx[4]["status"] == "invalid_key" and by_idx[4]["url"] is None
    assert by_idx[5]["status"] == "ok" and by_idx[5]["url"] == "https://cdn.example.org/ref.png"

    # 3. parse_and_validate_cases rejects traversal/unsafe media_keys
    bad_line = json.dumps(
        {
            "case_id": "C1",
            "prompt_md": "test",
            "media_keys": ["../escape.png"],
            "outputs": [{"arm_id": "a", "content_md": "ok"}],
        }
    )
    with pytest.raises(ValidationError):
        parse_and_validate_cases(bad_line)


def test_api_state_serves_safe_markdown_and_presigned_media(tmp_path: pathlib.Path) -> None:
    reg_path = tmp_path / "etc" / "registry.json"
    admin_tok_dir = tmp_path / "etc" / "admin-tokens"
    caps_dir = tmp_path / "etc" / "core-capabilities"
    data_root = tmp_path / "data"
    for d in (reg_path.parent, admin_tok_dir, caps_dir, data_root / "core" / "proj-img"):
        d.mkdir(parents=True)

    reg_path.write_text(
        json.dumps(
            {
                "schema": "opl_eval_registry.v1",
                "projects": [
                    {
                        "slug": "proj-img",
                        "title": "内镜图文评测",
                        "track": "survey",
                        "owner_github": "owner",
                        "owner_email": "owner@example.org",
                        "repo": "example-org/eval-proj-img",
                        "public_listing": False,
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
    (admin_tok_dir / "proj-img.admin.token").write_text("adm-img-tok\n", encoding="utf-8")
    (caps_dir / "proj-img.env").write_text(
        "EVAL_COS_BUCKET=bkt-1250000000\nEVAL_COS_REGION=ap-hongkong\nEVAL_COS_SECRET_ID=AK1\nEVAL_COS_SECRET_KEY=SK1\n",
        encoding="utf-8",
    )
    (data_root / "core" / "proj-img" / "rubric.yaml").write_text(MINIMAL_RUBRIC, encoding="utf-8")
    case_line = json.dumps(
        {
            "case_id": "IMG_01",
            "prompt_md": "| 指标 | 数值 |\n| --- | --- |\n| CEA | **4.2** |\n\n<script>alert(1)</script>",
            "media_keys": ["endo/img01.png", "projects/other-proj/leak.png"],
            "outputs": [
                {
                    "arm_id": "model_a",
                    "content_md": "**结论**：建议复查",
                    "media_keys": ["overlay/roi_a.webp"],
                }
            ],
        },
        ensure_ascii=False,
    )
    (data_root / "core" / "proj-img" / "cases.jsonl").write_text(case_line + "\n", encoding="utf-8")

    app = create_app(
        registry_path=reg_path,
        data_root=data_root,
        admin_tokens_dir=admin_tok_dir,
        core_capabilities_dir=caps_dir,
        cookie_secure=True,
    )
    with TestClient(app, base_url=TEST_BASE_URL) as client:
        imp = client.post(
            "/proj-img/admin/api/raters/import",
            headers={"Authorization": "Bearer adm-img-tok"},
            json={"csv_text": "rater_anon_id,display_name,affiliation,group,email\nR01,Dr.X,H1,senior,x@example.org\n"},
        )
        assert imp.status_code == 200
        tok = imp.json()["raters"][0]["magic_token"]
        assert client.get(f"/proj-img/?t={tok}", follow_redirects=False).status_code == 303

        st = client.get("/proj-img/api/state")
        assert st.status_code == 200
        case_item = st.json()["cases"][0]
        assert '<table class="md-table">' in case_item["prompt_html"]
        assert "<script" not in case_item["prompt_html"].lower()
        assert case_item["media_items"][0]["status"] == "ok"
        assert "q-signature=" in case_item["media_items"][0]["url"]
        assert case_item["media_items"][1]["status"] == "invalid_key"
        arm_item = case_item["display_outputs"][0]
        assert "<strong>结论</strong>" in arm_item["content_html"]
        assert arm_item["media_items"][0]["status"] == "ok"
        assert "/projects/proj-img/overlay/roi_a.webp?" in arm_item["media_items"][0]["url"]
