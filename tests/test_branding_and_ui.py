"""Unit & integration tests for opl-eval-core design system, brand overlay & asset allowlist."""

from __future__ import annotations

import json
import pathlib

from fastapi.testclient import TestClient

from opl_eval_core.app import create_app

TEST_ORIGIN = "https://" + "eval.example.org"

MINIMAL_RUBRIC = """
title: "示例双盲评测"
description: "仅用于界面与品牌覆盖层验证"
rubric_version: "v1.0"
blind: true
randomize_arms: false
questions:
  - id: note
    type: text
    prompt: "临床意见"
    required: true
""".strip()


def _write_env(tmp_path: pathlib.Path, projects: list[dict], *, with_brand: bool = False) -> dict[str, pathlib.Path]:
    reg_path = tmp_path / "etc" / "registry.json"
    admin_tok_dir = tmp_path / "etc" / "admin-tokens"
    brand_dir = tmp_path / "etc" / "brand"
    data_root = tmp_path / "data"
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    admin_tok_dir.mkdir(parents=True, exist_ok=True)
    data_root.mkdir(parents=True, exist_ok=True)

    reg_path.write_text(json.dumps({"schema": "opl_eval_registry.v1", "projects": projects}), encoding="utf-8")
    for proj in projects:
        slug = proj["slug"]
        if proj.get("track") != "survey":
            continue
        pdir = data_root / "core" / slug
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "rubric.yaml").write_text(MINIMAL_RUBRIC, encoding="utf-8")
        (pdir / "cases.jsonl").write_text(
            json.dumps(
                {
                    "case_id": "CASE_01",
                    "prompt_md": "示例题干",
                    "outputs": [{"arm_id": "a", "content_md": "示例输出"}],
                },
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        (admin_tok_dir / f"{slug}.admin.token").write_text("adm-brand-test\n", encoding="utf-8")

    if with_brand:
        brand_dir.mkdir(parents=True, exist_ok=True)
        (brand_dir / "icon-light.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBP")
        (brand_dir / "icon-dark.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBP")
        (brand_dir / "apple-touch-icon.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (brand_dir / "og-card.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (brand_dir / "brand.json").write_text(
            json.dumps(
                {
                    "parent_name": "Example Lab",
                    "product_name": "Eval",
                    "portal_title": "临床 AI 双盲评测平台",
                    "portal_subtitle": "中性示例副标题",
                    "footer_brand": "Example Lab",
                    "footer_note": "示例评测基座",
                    "theme_cookie_name": "ex_theme",
                    "theme_cookie_domain": ".example.org",
                    "unknown_future_field": {"ok": True},
                    "nav_links": [
                        {"label": "主站", "href": "https://example.org"},
                        {"label": "危险链接", "href": "javascript:alert(1)"},
                    ],
                    "footer_links": [
                        {"label": "主站", "href": "https://example.org"},
                        {"label": "状态", "href": "https://status.example.org"},
                    ],
                    "switcher": {
                        "caption": "Example Lab Suite",
                        "items": [
                            {"name": "Space", "desc": "云端空间", "href": "https://space.example.org", "icon": "cloud"},
                            {"name": "Router", "desc": "模型路由", "href": "https://router.example.org", "icon": "key"},
                        ],
                        "footer": [
                            {"label": "← 主站", "href": "https://example.org"},
                            {"label": "服务状态", "href": "https://status.example.org", "status_dot": True},
                        ],
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    return {
        "registry": reg_path,
        "admin_tokens": admin_tok_dir,
        "brand": brand_dir,
        "data": data_root,
    }


def test_default_open_source_portal_without_brand_dir(tmp_path: pathlib.Path) -> None:
    env = _write_env(tmp_path, [], with_brand=False)
    app = create_app(
        registry_path=env["registry"],
        data_root=env["data"],
        admin_tokens_dir=env["admin_tokens"],
        brand_dir=env["brand"],
        public_origin=TEST_ORIGIN,
        cookie_secure=False,
    )
    with TestClient(app, base_url=TEST_ORIGIN) as client:
        res = client.get("/")
        assert res.status_code == 200
        assert "set-cookie" not in {k.lower() for k in res.headers}
        assert "data-eval-switcher" not in res.text
        assert "eval-theme-toggle" in res.text
        assert "opl-lang-btn" not in res.text
        assert "/_core/static/theme-boot.js" in res.text
        assert "/_core/static/chrome.js" in res.text
        assert "empty-card" in res.text

        boot = client.get("/_core/static/theme-boot.js")
        assert boot.status_code == 200
        assert '"cookieDomain":""' in boot.text

        chrome = client.get("/_core/static/chrome.js")
        assert chrome.status_code == 200

        js = client.get("/_core/static/eval.js")
        assert js.status_code == 200
        assert "closedby" in js.text
        assert "getBoundingClientRect" in js.text


def test_brand_overlay_injection_and_asset_allowlist(tmp_path: pathlib.Path) -> None:
    projects = [
        {
            "slug": "solo-survey",
            "title": "单一公开示例项目",
            "track": "survey",
            "public_listing": True,
            "status": "active",
            "expires_on": "2027-03-24",
        }
    ]
    env = _write_env(tmp_path, projects, with_brand=True)
    app = create_app(
        registry_path=env["registry"],
        data_root=env["data"],
        admin_tokens_dir=env["admin_tokens"],
        brand_dir=env["brand"],
        public_origin=TEST_ORIGIN,
        cookie_secure=True,
    )
    with TestClient(app, base_url=TEST_ORIGIN) as client:
        res = client.get("/")
        assert res.status_code == 200
        assert "set-cookie" not in {k.lower() for k in res.headers}
        assert "Example Lab" in res.text
        assert "/_core/brand/icon-light.webp" in res.text
        assert "/_core/brand/icon-dark.webp" in res.text
        assert "/_core/brand/apple-touch-icon.png" in res.text
        assert "/_core/brand/og-card.png" in res.text
        assert "data-eval-switcher" in res.text
        assert "Example Lab Suite" in res.text
        assert "javascript:alert" not in res.text
        assert "project-card--solo" in res.text
        assert "opl-lang-btn" not in res.text

        boot = client.get("/_core/static/theme-boot.js")
        assert boot.status_code == 200
        assert ".example.org" in boot.text
        assert "ex_theme" in boot.text

        assert client.get("/_core/brand/icon-light.webp").headers["content-type"] == "image/webp"
        assert client.get("/_core/brand/icon-dark.webp").headers["content-type"] == "image/webp"
        assert client.get("/_core/brand/apple-touch-icon.png").headers["content-type"] == "image/png"
        assert client.get("/_core/brand/og-card.png").headers["content-type"] == "image/png"

        # Non-allowlisted files & path traversal strictly rejected
        assert client.get("/_core/brand/brand.json").status_code == 404
        assert client.get("/_core/brand/foo.txt").status_code == 404
        assert client.get("/_core/brand/..%2Fregistry.json").status_code == 404


def test_multi_project_grid_and_admin_import_shell(tmp_path: pathlib.Path) -> None:
    projects = [
        {
            "slug": "proj-one",
            "title": "公开示例项目一",
            "track": "survey",
            "public_listing": True,
            "status": "active",
            "expires_on": "2027-03-24",
        },
        {
            "slug": "proj-two",
            "title": "公开示例项目二",
            "track": "survey",
            "public_listing": True,
            "status": "active",
            "expires_on": "2027-04-24",
        },
    ]
    env = _write_env(tmp_path, projects, with_brand=True)
    app = create_app(
        registry_path=env["registry"],
        data_root=env["data"],
        admin_tokens_dir=env["admin_tokens"],
        brand_dir=env["brand"],
        public_origin=TEST_ORIGIN,
        cookie_secure=False,
    )
    with TestClient(app, base_url=TEST_ORIGIN) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert "projects-grid" in home.text
        assert "project-card--solo" not in home.text

        login = client.get("/proj-one/")
        assert login.status_code == 200
        assert "auth-card" in login.text
        assert "eval-theme-toggle" in login.text

        adm_login = client.get("/proj-one/admin/")
        assert adm_login.status_code == 200
        assert "项目管理鉴权" in adm_login.text

        assert client.post("/proj-one/admin/login", data={"admin_token": "adm-brand-test"}, follow_redirects=False).status_code == 303
        adm_dash = client.get("/proj-one/admin/")
        assert adm_dash.status_code == 200
        assert "admin-stats" in adm_dash.text

        imp = client.post(
            "/proj-one/admin/raters/import-form",
            data={"csv_text": "rater_anon_id,display_name,affiliation,group,email\nR01,Dr.A,H1,senior,a@example.org\n"},
        )
        assert imp.status_code == 200
        assert "eval-theme-toggle" in imp.text
        assert "已导入 1 位专家" in imp.text
        assert "/_core/static/theme-boot.js" in imp.text

        css_res = client.get("/_core/static/eval.css")
        assert css_res.status_code == 200
        assert "grid-template-rows: subgrid" in css_res.text
        assert ".wb-hairline-progress" in css_res.text
        assert ".analytics-bar-fill" in css_res.text
        assert "light-dark(" in css_res.text
        css_etag = css_res.headers.get("etag")
        assert css_etag and css_res.headers.get("cache-control") == "public, max-age=300"
        assert client.get("/_core/static/eval.css", headers={"If-None-Match": css_etag}).status_code == 304
        assert client.get("/_core/static/eval.css", headers={"If-None-Match": f"W/{css_etag}"}).status_code == 304

        boot_res = client.get("/_core/static/theme-boot.js")
        assert boot_res.status_code == 200 and boot_res.headers.get("cache-control") == "no-cache"
        assert client.get("/_core/static/theme-boot.js", headers={"If-None-Match": boot_res.headers["etag"]}).status_code == 304

        brand_icon = client.get("/_core/brand/icon-light.webp")
        assert brand_icon.status_code == 200 and brand_icon.headers.get("cache-control") == "public, max-age=3600"
        assert client.get("/_core/brand/icon-light.webp", headers={"If-None-Match": brand_icon.headers["etag"]}).status_code == 304

        js_res = client.get("/_core/static/eval.js")
        assert js_res.status_code == 200
        assert js_res.headers.get("etag")
        assert client.get("/_core/static/eval.js", headers={"If-None-Match": js_res.headers["etag"]}).status_code == 304
        assert "eval-lightbox-zoom" in js_res.text
        assert "eval-lightbox-contrast" in js_res.text
        assert "eval-lightbox-invert" in js_res.text
        assert "draft-save-stamp" in js_res.text
        assert "focus-mode-btn" in js_res.text

        pragmas = app.state.db_pool.get("proj-one").verify_pragmas()
        assert pragmas["journal_mode"] == "wal"
        assert pragmas["synchronous"] == 1
        assert pragmas["busy_timeout"] >= 5000
        assert pragmas["foreign_keys"] == 1
