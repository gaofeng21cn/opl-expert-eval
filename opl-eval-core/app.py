"""FastAPI application for opl-eval-core (Track A shared clinical survey engine + minimalist root portal)."""

from __future__ import annotations

import copy
import csv
import hashlib
import hmac
import html
import io
import json
import os
import pathlib
import threading
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from opl_eval_core.analytics import collect_arm_ids, compute_project_analytics
from opl_eval_core.branding import load_brand_config, resolve_brand_asset
from opl_eval_core.db import ProjectDBPool
from opl_eval_core.markdown_safe import render_safe_markdown
from opl_eval_core.media import resolve_project_media_items
from opl_eval_core.modules import get_capabilities_manifest
from opl_eval_core.models import (
    ValidationError,
    blind_responses_for_rater_view,
    compute_arm_order,
    parse_and_validate_cases,
    parse_and_validate_rubric,
    validate_and_canonicalize_responses,
    validate_l2_export_record,
    validate_slug,
)
from opl_eval_core.templates import (
    CHROME_JS,
    CORE_CSS,
    CORE_JS,
    build_theme_boot_js,
    render_admin_import_result,
    render_admin_page,
    render_project_login,
    render_project_workspace,
    render_root_portal,
)


class CoreConfigCache:
    """Bounded (mtime_ns, size) incremental file cache for registry.json, rubric.yaml, and cases.jsonl (SE-R5)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, tuple[int, int, Any]] = {}

    def load(self, path: pathlib.Path, parser: Any) -> Any:
        try:
            st = path.stat()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=f"Configuration not found: {path.name}") from exc
        key = str(path)
        sig = (st.st_mtime_ns, st.st_size)
        with self._lock:
            cached = self._entries.get(key)
            if cached is not None and (cached[0], cached[1]) == sig:
                return cached[2]
        text = path.read_text(encoding="utf-8")
        parsed = parser(text)
        with self._lock:
            if len(self._entries) > 256:
                self._entries.clear()
            self._entries[key] = (sig[0], sig[1], parsed)
        return parsed


def _etag_matches(if_none_match: str | None, etag: str) -> bool:
    if not if_none_match:
        return False
    for raw in if_none_match.split(","):
        cand = raw.strip()
        if cand == "*":
            return True
        if cand.startswith("W/"):
            cand = cand[2:].strip()
        if cand == etag:
            return True
    return False


def _cached_static_response(
    request: Request,
    content: bytes,
    *,
    media_type: str,
    cache_control: str,
    etag: str | None = None,
) -> Response:
    tag = etag or f'"{hashlib.sha256(content).hexdigest()[:16]}"'
    headers = {"Cache-Control": cache_control, "ETag": tag}
    if _etag_matches(request.headers.get("if-none-match"), tag):
        return Response(status_code=304, headers=headers)
    return Response(content=content, media_type=media_type, headers=headers)


def create_app(
    *,
    registry_path: pathlib.Path | None = None,
    data_root: pathlib.Path | None = None,
    admin_tokens_dir: pathlib.Path | None = None,
    tokens_dir: pathlib.Path | None = None,
    core_capabilities_dir: pathlib.Path | None = None,
    brand_dir: pathlib.Path | None = None,
    public_origin: str | None = None,
    cookie_secure: bool | None = None,
) -> FastAPI:
    eff_registry = registry_path or pathlib.Path(os.environ.get("EVAL_REGISTRY_PATH", "/etc/opl-eval/registry.json"))
    eff_data_root = data_root or pathlib.Path(os.environ.get("EVAL_DATA_ROOT", "/srv/opl-eval/data"))
    eff_admin_tokens_dir = admin_tokens_dir or tokens_dir or pathlib.Path(
        os.environ.get("EVAL_ADMIN_TOKENS_DIR", "/etc/opl-eval/admin-tokens")
    )
    eff_core_caps_dir = core_capabilities_dir or pathlib.Path(
        os.environ.get("EVAL_CORE_CAPABILITIES_DIR", "/etc/opl-eval/core-capabilities")
    )
    eff_brand_dir = brand_dir or pathlib.Path(os.environ.get("EVAL_BRAND_DIR", "/etc/opl-eval/brand"))
    default_origin = "https://" + "eval.example.org"
    eff_origin = (public_origin or os.environ.get("EVAL_PUBLIC_ORIGIN", default_origin)).rstrip("/")
    if cookie_secure is None:
        eff_secure = os.environ.get("EVAL_COOKIE_SECURE", "1").strip().lower() not in ("0", "false", "no")
    else:
        eff_secure = cookie_secure

    cache = CoreConfigCache()
    db_pool = ProjectDBPool(eff_data_root)

    app = FastAPI(title="OPL Eval Core", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db_pool = db_pool

    def _load_registry() -> dict[str, dict[str, Any]]:
        if not eff_registry.is_file():
            return {}
        raw = cache.load(eff_registry, json.loads)
        projects = raw.get("projects") if isinstance(raw, dict) else []
        out: dict[str, dict[str, Any]] = {}
        if isinstance(projects, list):
            for p in projects:
                if isinstance(p, dict) and isinstance(p.get("slug"), str):
                    out[p["slug"]] = p
        return out

    def _require_survey_project(slug: str) -> dict[str, Any]:
        try:
            validate_slug(slug)
        except ValidationError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        reg = _load_registry()
        proj = reg.get(slug)
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        if proj.get("status") == "archived":
            raise HTTPException(status_code=410, detail="Project has been archived")
        if proj.get("status") != "active" or proj.get("track") != "survey":
            raise HTTPException(status_code=404, detail="Survey project not active")
        return proj

    def _load_project_spec(slug: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        proj_dir = eff_data_root / "core" / slug
        rubric = cache.load(proj_dir / "rubric.yaml", parse_and_validate_rubric)
        cases = cache.load(proj_dir / "cases.jsonl", parse_and_validate_cases)
        return rubric, cases

    def _rater_cookie_name(slug: str) -> str:
        return f"eval_{slug}_sid"

    def _admin_cookie_name(slug: str) -> str:
        return f"eval_{slug}_admin"

    def _set_project_cookie(resp: Response, slug: str, name: str, value: str, max_age: int = 14 * 86400) -> None:
        resp.set_cookie(
            key=name,
            value=value,
            max_age=max_age,
            path=f"/{slug}",
            secure=eff_secure,
            httponly=True,
            samesite="lax",
        )

    def _require_rater_session(request: Request, slug: str) -> dict[str, str]:
        raw_sid = request.cookies.get(_rater_cookie_name(slug))
        session = db_pool.get(slug).verify_session(raw_sid)
        if session is None:
            raise HTTPException(status_code=401, detail="Unauthorized or cross-project session rejected")
        return session

    def _read_admin_token(slug: str) -> str | None:
        tok_file = eff_admin_tokens_dir / f"{slug}.admin.token"
        if not tok_file.is_file():
            return None
        val = tok_file.read_text(encoding="utf-8").strip()
        return val or None

    def _check_admin_auth(request: Request, slug: str) -> bool:
        auth_hdr = request.headers.get("authorization", "")
        if auth_hdr.lower().startswith("bearer "):
            expected = _read_admin_token(slug)
            cand = auth_hdr[7:].strip()
            if expected and cand and hmac.compare_digest(cand.encode("utf-8"), expected.encode("utf-8")):
                return True
            return False
        cookie_val = request.cookies.get(_admin_cookie_name(slug), "")
        if cookie_val:
            return db_pool.get(slug).verify_admin_session(cookie_val)
        return False

    def _require_admin(request: Request, slug: str) -> None:
        if not _check_admin_auth(request, slug):
            raise HTTPException(status_code=403, detail="Forbidden: invalid or missing project admin credentials")

    @app.middleware("http")
    async def _security_headers(request: Request, call_next: Any) -> Response:
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        if request.url.path != "/":
            resp.headers["Referrer-Policy"] = "no-referrer"
        return resp

    # ========================
    # Root Portal & Core Static
    # ========================

    def _load_brand():
        return load_brand_config(eff_brand_dir, cache=cache)

    @app.get("/", response_class=HTMLResponse)
    async def root_portal() -> Response:
        reg = _load_registry()
        public_projects = [
            p
            for p in reg.values()
            if p.get("status") == "active" and p.get("public_listing") is True
        ]
        public_projects.sort(key=lambda item: str(item.get("slug", "")))
        return HTMLResponse(
            content=render_root_portal(
                public_projects,
                brand=_load_brand(),
                canonical_origin=eff_origin,
            ),
            headers={"Cache-Control": "no-cache", "Referrer-Policy": "strict-origin"},
        )

    @app.get("/healthz")
    async def root_healthz() -> dict[str, Any]:
        reg = _load_registry()
        active_surveys = sum(
            1 for p in reg.values() if p.get("status") == "active" and p.get("track") == "survey"
        )
        return {"ok": True, "service": "opl-eval-core", "active_survey_projects": active_surveys}

    @app.get("/favicon.ico")
    async def favicon() -> Response:
        return Response(status_code=204)

    static_assets = {
        name: (data, f'"{hashlib.sha256(data).hexdigest()[:16]}"')
        for name, data in (
            ("eval.css", CORE_CSS.encode("utf-8")),
            ("eval.js", CORE_JS.encode("utf-8")),
            ("chrome.js", CHROME_JS.encode("utf-8")),
        )
    }

    @app.get("/_core/static/eval.css")
    async def core_css(request: Request) -> Response:
        data, tag = static_assets["eval.css"]
        return _cached_static_response(
            request,
            data,
            media_type="text/css; charset=utf-8",
            cache_control="public, max-age=300",
            etag=tag,
        )

    @app.get("/_core/static/eval.js")
    async def core_js(request: Request) -> Response:
        data, tag = static_assets["eval.js"]
        return _cached_static_response(
            request,
            data,
            media_type="application/javascript; charset=utf-8",
            cache_control="public, max-age=300",
            etag=tag,
        )

    @app.get("/_core/static/theme-boot.js")
    async def core_theme_boot_js(request: Request) -> Response:
        return _cached_static_response(
            request,
            build_theme_boot_js(_load_brand()).encode("utf-8"),
            media_type="application/javascript; charset=utf-8",
            cache_control="no-cache",
        )

    @app.get("/_core/static/chrome.js")
    async def core_chrome_js(request: Request) -> Response:
        data, tag = static_assets["chrome.js"]
        return _cached_static_response(
            request,
            data,
            media_type="application/javascript; charset=utf-8",
            cache_control="public, max-age=300",
            etag=tag,
        )

    @app.get("/_core/capabilities")
    async def core_capabilities(request: Request) -> Response:
        body = json.dumps({"ok": True, **get_capabilities_manifest()}, ensure_ascii=False).encode("utf-8")
        return _cached_static_response(
            request,
            body,
            media_type="application/json; charset=utf-8",
            cache_control="public, max-age=300",
        )

    @app.get("/_core/brand/{filename}")
    async def core_brand_asset(filename: str, request: Request) -> Response:
        resolved = resolve_brand_asset(eff_brand_dir, filename)
        if resolved is None:
            raise HTTPException(status_code=404, detail="Brand asset not found")
        asset_path, media_type = resolved
        return _cached_static_response(
            request,
            asset_path.read_bytes(),
            media_type=media_type,
            cache_control="public, max-age=3600",
        )

    # ========================
    # Per-Project Track A Routes
    # ========================

    @app.get("/{slug}")
    async def slug_canonical_redirect(slug: str, request: Request) -> Response:
        _require_survey_project(slug)
        qs = f"?{request.url.query}" if request.url.query else ""
        return RedirectResponse(url=f"/{slug}/{qs}", status_code=308)

    @app.get("/{slug}/healthz")
    async def project_healthz(slug: str) -> dict[str, Any]:
        _require_survey_project(slug)
        rubric, cases = _load_project_spec(slug)
        pragmas = db_pool.get(slug).verify_pragmas()
        return {
            "ok": pragmas["journal_mode"] == "wal",
            "slug": slug,
            "track": "survey",
            "rubric_version": rubric["rubric_version"],
            "case_count": len(cases),
        }

    @app.get("/{slug}/", response_class=HTMLResponse)
    async def project_entry(slug: str, request: Request, t: str | None = None) -> Response:
        proj = _require_survey_project(slug)
        rubric, _ = _load_project_spec(slug)
        pdb = db_pool.get(slug)
        title = rubric.get("title") or proj.get("title") or slug

        # Magic Link cleansing: validate ?t=<opaque_token>, issue Path=/<slug> HttpOnly Cookie, 303 to clean /<slug>/
        if t is not None:
            auth_res = pdb.authenticate_magic_token(t)
            if auth_res is None:
                return HTMLResponse(
                    content=render_project_login(
                        slug,
                        title,
                        rubric.get("description", ""),
                        error_msg="邀请链接无效或已过期，请联系项目负责人。",
                        brand=_load_brand(),
                    ),
                    status_code=401,
                    headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
                )
            raw_sid, _ = auth_res
            redirect = RedirectResponse(
                url=f"/{slug}/",
                status_code=303,
                headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
            )
            _set_project_cookie(redirect, slug, _rater_cookie_name(slug), raw_sid)
            return redirect

        session = pdb.verify_session(request.cookies.get(_rater_cookie_name(slug)))
        if session is None:
            return HTMLResponse(
                content=render_project_login(slug, title, rubric.get("description", ""), brand=_load_brand()),
                headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
            )
        return HTMLResponse(
            content=render_project_workspace(slug, title, session["rater_anon_id"], brand=_load_brand()),
            headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
        )

    @app.get("/{slug}/cases/{case_id}", response_class=HTMLResponse)
    async def project_case_subroute(slug: str, case_id: str, request: Request) -> Response:
        proj = _require_survey_project(slug)
        rubric, cases = _load_project_spec(slug)
        all_case_ids = [c["case_id"] for c in cases]
        if case_id not in all_case_ids:
            raise HTTPException(status_code=404, detail="Unknown case_id")
        title = rubric.get("title") or proj.get("title") or slug
        pdb = db_pool.get(slug)
        session = pdb.verify_session(request.cookies.get(_rater_cookie_name(slug)))
        if session is None:
            return HTMLResponse(
                content=render_project_login(slug, title, rubric.get("description", ""), brand=_load_brand()),
                headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
            )
        assigned_ids = pdb.get_rater_assigned_case_ids(
            session["rater_anon_id"],
            all_case_ids,
            rubric.get("assignment"),
        )
        if case_id not in assigned_ids:
            raise HTTPException(status_code=404, detail="Case not assigned to this rater")
        return HTMLResponse(
            content=render_project_workspace(
                slug,
                title,
                session["rater_anon_id"],
                initial_case_id=case_id,
                brand=_load_brand(),
            ),
            headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
        )

    @app.post("/{slug}/auth/login")
    async def project_short_code_login(slug: str, request: Request) -> Response:
        _require_survey_project(slug)
        try:
            body = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON body") from exc
        short_code = str((body or {}).get("short_code") or "").strip()
        auth_res = db_pool.get(slug).authenticate_short_code(short_code)
        if auth_res is None:
            raise HTTPException(status_code=401, detail="短口令无效或已停用")
        raw_sid, anon_id = auth_res
        resp = JSONResponse({"ok": True, "rater_anon_id": anon_id})
        _set_project_cookie(resp, slug, _rater_cookie_name(slug), raw_sid)
        return resp

    @app.post("/{slug}/auth/logout")
    async def project_logout(slug: str, request: Request) -> Response:
        _require_survey_project(slug)
        cname = _rater_cookie_name(slug)
        db_pool.get(slug).destroy_session(request.cookies.get(cname))
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(key=cname, path=f"/{slug}")
        return resp

    @app.get("/{slug}/api/state")
    async def project_rater_state(slug: str, request: Request) -> dict[str, Any]:
        _require_survey_project(slug)
        session = _require_rater_session(request, slug)
        rubric, cases = _load_project_spec(slug)
        pdb = db_pool.get(slug)
        salt = pdb.get_project_salt()
        rater_id = session["rater_anon_id"]
        all_case_ids = [c["case_id"] for c in cases]
        assigned_ids = pdb.get_rater_assigned_case_ids(rater_id, all_case_ids, rubric.get("assignment"))
        case_by_id = {c["case_id"]: c for c in cases}
        saved_map = pdb.get_rater_submissions(rater_id)
        blind = bool(rubric.get("blind", True))
        randomize = bool(rubric.get("randomize_arms", True))

        stimulus_cfg = rubric.get("stimulus") or {}
        ref_vis = str(stimulus_cfg.get("reference_visibility") or "collapsible")
        cases_view: list[dict[str, Any]] = []
        for cid in assigned_ids:
            c = case_by_id[cid]
            arm_by_id = {a["arm_id"]: a for a in c["outputs"]}
            arm_order = compute_arm_order(salt, cid, rater_id, list(arm_by_id.keys()), randomize=randomize)
            display_outputs = []
            for idx, arm_id in enumerate(arm_order):
                letter = chr(ord("A") + idx) if idx < 26 else str(idx + 1)
                arm_obj = arm_by_id[arm_id]
                arm_title = arm_obj.get("title", "")
                if blind:
                    label = f"候选方案 {letter}"
                else:
                    label = f"方案 {letter} ({arm_title or arm_id})"
                arm_md = arm_obj["content_md"]
                arm_keys = arm_obj.get("media_keys", [])
                arm_msgs = arm_obj.get("messages") or []
                out_item: dict[str, Any] = {
                    "slot_id": f"slot_{idx}",
                    "label": label,
                    "content_md": arm_md,
                    "content_html": render_safe_markdown(arm_md),
                    "media_keys": arm_keys,
                    "media_items": resolve_project_media_items(
                        slug,
                        arm_keys,
                        core_capabilities_dir=eff_core_caps_dir,
                    ),
                }
                if not blind and arm_title:
                    out_item["arm_title"] = arm_title
                if arm_msgs:
                    out_item["messages_html"] = [
                        {
                            "role": m["role"],
                            "role_label": m["role_label"],
                            "content_html": render_safe_markdown(m["content_md"]),
                        }
                        for m in arm_msgs
                    ]
                display_outputs.append(out_item)
            saved = saved_map.get(cid)
            blinded_saved = (
                blind_responses_for_rater_view(rubric, arm_order, saved["responses"])
                if saved is not None
                else None
            )
            case_keys = c.get("media_keys", [])
            case_view: dict[str, Any] = {
                "case_id": cid,
                "prompt_md": c["prompt_md"],
                "prompt_html": render_safe_markdown(c["prompt_md"]),
                "media_keys": case_keys,
                "media_items": resolve_project_media_items(
                    slug,
                    case_keys,
                    core_capabilities_dir=eff_core_caps_dir,
                ),
                "tags": c.get("tags", []),
                "display_outputs": display_outputs,
                "completed": saved is not None,
                "saved_responses": blinded_saved,
            }
            if c.get("metadata"):
                case_view["metadata"] = c["metadata"]
            if c.get("messages"):
                case_view["messages_html"] = [
                    {
                        "role": m["role"],
                        "role_label": m["role_label"],
                        "content_html": render_safe_markdown(m["content_md"]),
                    }
                    for m in c["messages"]
                ]
            if ref_vis != "hidden" and c.get("reference_md"):
                case_view["reference_html"] = render_safe_markdown(c["reference_md"])
            cases_view.append(case_view)

        rater_rubric = copy.deepcopy(rubric)
        rater_rubric.pop("assignment", None)
        return {
            "ok": True,
            "slug": slug,
            "rater": session,
            "rubric": rater_rubric,
            "cases": cases_view,
        }

    @app.post("/{slug}/api/cases/{case_id}/open")
    async def project_case_open(slug: str, case_id: str, request: Request) -> dict[str, Any]:
        _require_survey_project(slug)
        session = _require_rater_session(request, slug)
        rubric, cases = _load_project_spec(slug)
        all_case_ids = [c["case_id"] for c in cases]
        pdb = db_pool.get(slug)
        if case_id not in all_case_ids:
            raise HTTPException(status_code=404, detail="Unknown case_id")
        assigned_ids = pdb.get_rater_assigned_case_ids(session["rater_anon_id"], all_case_ids, rubric.get("assignment"))
        if case_id not in assigned_ids:
            raise HTTPException(status_code=404, detail="Case not assigned to this rater")
        opened_ms = pdb.record_case_open(session["rater_anon_id"], case_id)
        return {"ok": True, "case_id": case_id, "first_opened_ms": opened_ms}

    @app.post("/{slug}/api/cases/{case_id}/submit")
    async def project_case_submit(slug: str, case_id: str, request: Request) -> dict[str, Any]:
        _require_survey_project(slug)
        session = _require_rater_session(request, slug)
        rubric, cases = _load_project_spec(slug)
        all_case_ids = [c["case_id"] for c in cases]
        target_case = next((c for c in cases if c["case_id"] == case_id), None)
        if target_case is None:
            raise HTTPException(status_code=404, detail="Unknown case_id")

        pdb = db_pool.get(slug)
        rater_id = session["rater_anon_id"]
        assigned_ids = pdb.get_rater_assigned_case_ids(rater_id, all_case_ids, rubric.get("assignment"))
        if case_id not in assigned_ids:
            raise HTTPException(status_code=404, detail="Case not assigned to this rater")

        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Payload must be an object")

        salt = pdb.get_project_salt()
        arm_ids = [a["arm_id"] for a in target_case["outputs"]]
        arm_order = compute_arm_order(
            salt,
            case_id,
            rater_id,
            arm_ids,
            randomize=bool(rubric.get("randomize_arms", True)),
        )

        try:
            canonical = validate_and_canonicalize_responses(
                rubric,
                arm_order,
                payload.get("responses") or {},
            )
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        raw_dur = payload.get("duration_ms")
        client_dur = int(raw_dur) if isinstance(raw_dur, (int, float)) else None
        result = pdb.upsert_submission(
            rater_anon_id=rater_id,
            case_id=case_id,
            rubric_version=rubric["rubric_version"],
            arm_order=arm_order,
            canonical_responses=canonical,
            client_duration_ms=client_dur,
        )
        return {"ok": True, "submission": result}

    # ========================
    # Project Admin Endpoints
    # ========================

    @app.get("/{slug}/admin/", response_class=HTMLResponse)
    async def admin_dashboard(slug: str, request: Request) -> Response:
        proj = _require_survey_project(slug)
        rubric, cases = _load_project_spec(slug)
        title = rubric.get("title") or proj.get("title") or slug
        if not _check_admin_auth(request, slug):
            return HTMLResponse(
                content=render_admin_page(
                    slug=slug,
                    title=title,
                    rubric_version=rubric["rubric_version"],
                    authenticated=False,
                    brand=_load_brand(),
                ),
                headers={"Cache-Control": "no-store"},
            )
        pdb = db_pool.get(slug)
        progress = pdb.get_admin_progress([c["case_id"] for c in cases], rubric.get("assignment"))
        analytics_summary = compute_project_analytics(rubric, cases, pdb.export_l2_records())
        return HTMLResponse(
            content=render_admin_page(
                slug=slug,
                title=title,
                rubric_version=rubric["rubric_version"],
                authenticated=True,
                progress_rows=progress,
                analytics_summary=analytics_summary,
                brand=_load_brand(),
            ),
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/{slug}/admin/login")
    async def admin_login(slug: str, admin_token: str = Form(...)) -> Response:
        _require_survey_project(slug)
        expected = _read_admin_token(slug)
        cand = admin_token.strip()
        if not expected or not cand or not hmac.compare_digest(cand.encode("utf-8"), expected.encode("utf-8")):
            raise HTTPException(status_code=403, detail="Invalid admin token")
        raw_admin_sid = db_pool.get(slug).create_admin_session()
        resp = RedirectResponse(url=f"/{slug}/admin/", status_code=303, headers={"Cache-Control": "no-store"})
        _set_project_cookie(resp, slug, _admin_cookie_name(slug), raw_admin_sid, max_age=12 * 3600)
        return resp

    @app.post("/{slug}/admin/logout")
    async def admin_logout(slug: str, request: Request) -> Response:
        _require_survey_project(slug)
        cname = _admin_cookie_name(slug)
        db_pool.get(slug).destroy_admin_session(request.cookies.get(cname))
        resp = RedirectResponse(url=f"/{slug}/admin/", status_code=303, headers={"Cache-Control": "no-store"})
        resp.delete_cookie(key=cname, path=f"/{slug}")
        return resp

    @app.get("/{slug}/admin/api/progress")
    async def admin_api_progress(slug: str, request: Request) -> dict[str, Any]:
        _require_survey_project(slug)
        _require_admin(request, slug)
        rubric, cases = _load_project_spec(slug)
        progress = db_pool.get(slug).get_admin_progress([c["case_id"] for c in cases], rubric.get("assignment"))
        return {
            "ok": True,
            "slug": slug,
            "rubric_version": rubric["rubric_version"],
            "total_cases": len(cases),
            "raters": progress,
        }

    @app.get("/{slug}/admin/api/summary")
    async def admin_api_summary(slug: str, request: Request) -> dict[str, Any]:
        _require_survey_project(slug)
        _require_admin(request, slug)
        rubric, cases = _load_project_spec(slug)
        summary = compute_project_analytics(rubric, cases, db_pool.get(slug).export_l2_records())
        return {"ok": True, "slug": slug, **summary}

    @app.get("/{slug}/admin/report.json")
    async def admin_download_report_json(slug: str, request: Request) -> Response:
        _require_survey_project(slug)
        _require_admin(request, slug)
        rubric, cases = _load_project_spec(slug)
        summary = compute_project_analytics(rubric, cases, db_pool.get(slug).export_l2_records())
        return Response(
            content=json.dumps({"slug": slug, **summary}, ensure_ascii=False, indent=2) + "\n",
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{slug}-analytics-report.json"',
                "Cache-Control": "no-store",
            },
        )

    @app.post("/{slug}/admin/api/raters/import")
    async def admin_api_import_raters(slug: str, request: Request) -> dict[str, Any]:
        _require_survey_project(slug)
        _require_admin(request, slug)
        try:
            body = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
        csv_text = str((body or {}).get("csv_text") or "")
        rotate = bool((body or {}).get("rotate", False))
        try:
            issued = db_pool.get(slug).import_raters_csv(csv_text, rotate_existing_tokens=rotate)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        for item in issued:
            tok = item["magic_token"]
            if not tok.startswith("("):
                item["magic_link"] = f"{eff_origin}/{slug}/?t={tok}"
        return {"ok": True, "slug": slug, "imported": len(issued), "raters": issued}

    @app.post("/{slug}/admin/raters/import-form", response_class=HTMLResponse)
    async def admin_form_import_raters(slug: str, request: Request, csv_text: str = Form(...)) -> Response:
        proj = _require_survey_project(slug)
        _require_admin(request, slug)
        rubric, _ = _load_project_spec(slug)
        title = rubric.get("title") or proj.get("title") or slug
        try:
            issued = db_pool.get(slug).import_raters_csv(csv_text, rotate_existing_tokens=False)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        html_out = render_admin_import_result(
            slug=slug,
            title=title,
            issued=issued,
            origin=eff_origin,
            brand=_load_brand(),
        )
        return HTMLResponse(content=html_out, headers={"Cache-Control": "no-store"})

    @app.get("/{slug}/admin/export.jsonl")
    async def admin_export_l2_jsonl(slug: str, request: Request) -> Response:
        _require_survey_project(slug)
        _require_admin(request, slug)
        records = db_pool.get(slug).export_l2_records()
        lines: list[str] = []
        for rec in records:
            validate_l2_export_record(rec)
            lines.append(json.dumps(rec, ensure_ascii=False, separators=(",", ":")))
        content = ("\n".join(lines) + "\n") if lines else ""
        return Response(
            content=content,
            media_type="application/x-ndjson; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{slug}-eval-export.jsonl"',
                "Cache-Control": "no-store",
            },
        )

    @app.get("/{slug}/admin/export.csv")
    async def admin_export_unblinded_csv(slug: str, request: Request) -> Response:
        _require_survey_project(slug)
        _require_admin(request, slug)
        rubric, cases = _load_project_spec(slug)
        records = db_pool.get(slug).export_l2_records()
        arm_ids = collect_arm_ids(cases, records)

        # Build flat columns: case-scoped -> <qid>; per_arm -> <qid>__<arm_id>
        col_specs: list[tuple[str, str, str | None]] = []
        for q in rubric["questions"]:
            qid = q["id"]
            if q.get("scope") == "per_arm":
                for aid in arm_ids:
                    col_specs.append((f"{qid}__{aid}", qid, aid))
            else:
                col_specs.append((qid, qid, None))

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "project_slug",
                "rubric_version",
                "case_id",
                "rater_anon_id",
                "arm_order",
                "duration_ms",
                "submitted_at",
                *(header for header, _, _ in col_specs),
            ]
        )
        for rec in records:
            resp_map = rec["responses"]
            row_vals = []
            for _, qid, aid in col_specs:
                raw_v = resp_map.get(qid)
                if aid is not None:
                    v = raw_v.get(aid) if isinstance(raw_v, dict) else None
                else:
                    v = raw_v
                if isinstance(v, (list, dict)):
                    row_vals.append(json.dumps(v, ensure_ascii=False))
                elif v is None:
                    row_vals.append("")
                else:
                    row_vals.append(str(v))
            writer.writerow(
                [
                    rec["project_slug"],
                    rec["rubric_version"],
                    rec["case_id"],
                    rec["rater_anon_id"],
                    "|".join(rec["arm_order"]),
                    rec["duration_ms"],
                    rec["submitted_at"],
                    *row_vals,
                ]
            )
        return PlainTextResponse(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{slug}-unblinded.csv"',
                "Cache-Control": "no-store",
            },
        )

    return app


app = create_app()
