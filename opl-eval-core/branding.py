"""Fail-open instance brand overlay loader & strict allowlisted asset resolver.

Allows deployments to supply custom wordmarks, dual-mode icons, cross-subdomain
theme cookie settings, header/footer links, and an optional 9-dot app switcher
via a read-only directory (default: /etc/opl-eval/brand) without baking any
deployment-specific domains or private product catalogs into the core engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import os
import pathlib
import re
from typing import Any

LOGGER = logging.getLogger(__name__)

BRAND_ASSET_MIME: dict[str, str] = {
    "icon-light.webp": "image/webp",
    "icon-dark.webp": "image/webp",
    "apple-touch-icon.png": "image/png",
    "og-card.png": "image/png",
}

BUILTIN_ICON_PATHS: dict[str, str] = {
    "cloud": '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>',
    "key": (
        '<path d="m15.5 7.5 2.3 2.3a1 1 0 0 0 1.4 0l2.1-2.1a1 1 0 0 0 0-1.4L19 4"/>'
        '<path d="m21 2-9.6 9.6"/>'
        '<circle cx="7.5" cy="15.5" r="5.5"/>'
    ),
    "layers": (
        '<rect width="14" height="8" x="5" y="2" rx="2"/>'
        '<rect width="20" height="8" x="2" y="14" rx="2"/>'
        '<path d="M6 18h2"/>'
        '<path d="M12 18h6"/>'
    ),
    "mail": (
        '<rect width="20" height="16" x="2" y="4" rx="2"/>'
        '<path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>'
    ),
    "monitor": (
        '<rect width="20" height="14" x="2" y="3" rx="2"/>'
        '<line x1="8" x2="16" y1="21" y2="21"/>'
        '<line x1="12" x2="12" y1="17" y2="21"/>'
    ),
    "globe": (
        '<circle cx="12" cy="12" r="10"/>'
        '<path d="M2 12h20"/>'
        '<path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>'
    ),
    "grid": (
        '<rect width="7" height="7" x="3" y="3" rx="1"/>'
        '<rect width="7" height="7" x="14" y="3" rx="1"/>'
        '<rect width="7" height="7" x="14" y="14" rx="1"/>'
        '<rect width="7" height="7" x="3" y="14" rx="1"/>'
    ),
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
}

_COOKIE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_COOKIE_DOMAIN_RE = re.compile(r"^\.?[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class BrandConfig:
    """Normalized brand overlay configuration safe for HTML/JS rendering."""

    parent_name: str = ""
    product_name: str = "Expert Eval"
    portal_title: str = "临床 AI 专家双盲评测平台"
    portal_subtitle: str = "面向受邀临床专家的多项目去标识化盲评入口。通过专属邀请链接或下方公开项目即可免注册开始评审。"
    footer_brand: str = "Expert Eval"
    footer_note: str = "去标识化临床双盲评测基座"
    theme_cookie_name: str = ""
    theme_cookie_domain: str = ""
    nav_links: tuple[dict[str, str], ...] = field(default_factory=tuple)
    footer_links: tuple[dict[str, str], ...] = field(default_factory=tuple)
    switcher: dict[str, Any] | None = None
    has_icon_light: bool = False
    has_icon_dark: bool = False
    has_apple_touch_icon: bool = False
    has_og_card: bool = False


def _clean_text(value: Any, fallback: str = "", max_len: int = 240) -> str:
    if not isinstance(value, str):
        return fallback
    cleaned = _CONTROL_RE.sub("", value).strip()
    if not cleaned:
        return fallback
    return cleaned[:max_len]


def _safe_href(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    href = _CONTROL_RE.sub("", value).strip()
    if not href or len(href) > 512:
        return None
    lower = href.lower()
    if lower.startswith("https://") or lower.startswith("http://"):
        return href
    if href.startswith("/") and not href.startswith("//"):
        return href
    return None


def _parse_links(raw: Any, limit: int = 12) -> tuple[dict[str, str], ...]:
    if not isinstance(raw, list):
        return ()
    out: list[dict[str, str]] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        label = _clean_text(entry.get("label"), max_len=48)
        href = _safe_href(entry.get("href"))
        if not label or not href:
            continue
        item: dict[str, str] = {"label": label, "href": href}
        if entry.get("status_dot") is True:
            item["status_dot"] = "1"
        out.append(item)
        if len(out) >= limit:
            break
    return tuple(out)


def _parse_switcher(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    raw_items = raw.get("items")
    if not isinstance(raw_items, list):
        return None
    items: list[dict[str, str]] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        name = _clean_text(entry.get("name"), max_len=36)
        href = _safe_href(entry.get("href"))
        if not name or not href:
            continue
        desc = _clean_text(entry.get("desc"), max_len=48)
        icon_key = _clean_text(entry.get("icon"), "grid", max_len=24).lower()
        if icon_key not in BUILTIN_ICON_PATHS:
            icon_key = "grid"
        items.append({"name": name, "desc": desc, "href": href, "icon": icon_key})
        if len(items) >= 12:
            break
    if not items:
        return None
    caption = _clean_text(raw.get("caption"), "应用矩阵", max_len=64)
    footer = list(_parse_links(raw.get("footer"), limit=6))
    return {"caption": caption, "items": items, "footer": footer}


def _safe_cookie_name(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    val = raw.strip()
    return val if _COOKIE_NAME_RE.match(val) else ""


def _safe_cookie_domain(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    val = raw.strip().lower()
    if not val:
        return ""
    return val if _COOKIE_DOMAIN_RE.match(val) else ""


def _asset_exists(brand_dir: pathlib.Path | None, filename: str) -> bool:
    return resolve_brand_asset(brand_dir, filename) is not None


def resolve_brand_asset(brand_dir: pathlib.Path | None, filename: str) -> tuple[pathlib.Path, str] | None:
    """Resolve an allowlisted brand asset strictly inside brand_dir."""
    if brand_dir is None or filename not in BRAND_ASSET_MIME:
        return None
    if "/" in filename or "\\" in filename or ".." in filename:
        return None
    try:
        base_resolved = brand_dir.resolve()
        candidate = brand_dir / filename
        if not candidate.is_file() or candidate.is_symlink():
            return None
        resolved = candidate.resolve()
        if resolved.parent != base_resolved:
            return None
        return resolved, BRAND_ASSET_MIME[filename]
    except OSError:
        return None


def load_brand_config(brand_dir: pathlib.Path | None, cache: Any | None = None) -> BrandConfig:
    """Load BrandConfig with forward compatibility and fail-open fallback to clean defaults."""
    env_title = _clean_text(os.environ.get("EVAL_PORTAL_TITLE"), "临床 AI 专家双盲评测平台", max_len=120)
    raw: dict[str, Any] = {}

    if brand_dir is not None:
        cfg_path = brand_dir / "brand.json"
        if cfg_path.is_file():
            try:
                loaded = cache.load(cfg_path, json.loads) if cache is not None else json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    raw = loaded
                else:
                    LOGGER.warning("brand.json root must be an object; falling back to defaults")
            except Exception as exc:  # noqa: BLE001 — fail-open auxiliary branding
                LOGGER.warning("Failed to load brand.json (%s); falling back to defaults", exc)

    parent_name = _clean_text(raw.get("parent_name"), "", max_len=48)
    product_name = _clean_text(raw.get("product_name"), "Expert Eval", max_len=48)
    portal_title = _clean_text(raw.get("portal_title"), env_title, max_len=120)
    portal_subtitle = _clean_text(
        raw.get("portal_subtitle"),
        "面向受邀临床专家的多项目去标识化盲评入口。通过专属邀请链接或下方公开项目即可免注册开始评审。",
        max_len=240,
    )
    default_footer_brand = parent_name or product_name
    footer_brand = _clean_text(raw.get("footer_brand"), default_footer_brand, max_len=64)
    footer_note = _clean_text(raw.get("footer_note"), "去标识化临床双盲评测基座", max_len=120)

    return BrandConfig(
        parent_name=parent_name,
        product_name=product_name,
        portal_title=portal_title,
        portal_subtitle=portal_subtitle,
        footer_brand=footer_brand,
        footer_note=footer_note,
        theme_cookie_name=_safe_cookie_name(raw.get("theme_cookie_name")),
        theme_cookie_domain=_safe_cookie_domain(raw.get("theme_cookie_domain")),
        nav_links=_parse_links(raw.get("nav_links"), limit=6),
        footer_links=_parse_links(raw.get("footer_links"), limit=12),
        switcher=_parse_switcher(raw.get("switcher")),
        has_icon_light=_asset_exists(brand_dir, "icon-light.webp"),
        has_icon_dark=_asset_exists(brand_dir, "icon-dark.webp"),
        has_apple_touch_icon=_asset_exists(brand_dir, "apple-touch-icon.png"),
        has_og_card=_asset_exists(brand_dir, "og-card.png"),
    )
