"""Zero-build HTML5/CSS3/Vanilla-JS templates for opl-eval-core.

Design system:
- 92% pure neutral porcelain/obsidian Light/Dark surfaces + precision sky-cobalt accent (#0369a1 / #38bdf8)
- Dual-mode 56px frosted public portal topbar & 48px workbench topbar
- Fail-open brand overlay support via BrandConfig (wordmark, icons, optional 9-dot app switcher, footer links)
- Zero external CDN requests, zero inline event handlers, strict subpath isolation under /<slug>/*
"""

from __future__ import annotations

import html
from importlib import resources
import json
from typing import Any

from opl_eval_core.branding import BUILTIN_ICON_PATHS, BrandConfig

FAVICON_DATA_URI = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' rx='8' fill='%23171717'/%3E"
    "%3Cpath d='M9 16.5l4.5 4.5L23 11' stroke='%2338bdf8' stroke-width='3' "
    "fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E"
)

NINE_DOT_SVG = (
    '<svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">'
    '<circle cx="3.25" cy="3.25" r="1.35"/><circle cx="8" cy="3.25" r="1.35"/><circle cx="12.75" cy="3.25" r="1.35"/>'
    '<circle cx="3.25" cy="8" r="1.35"/><circle cx="8" cy="8" r="1.35"/><circle cx="12.75" cy="8" r="1.35"/>'
    '<circle cx="3.25" cy="12.75" r="1.35"/><circle cx="8" cy="12.75" r="1.35"/><circle cx="12.75" cy="12.75" r="1.35"/>'
    "</svg>"
)

SUN_ICON_SVG = (
    '<svg class="opl-theme-icon-sun" width="15" height="15" viewBox="0 0 24 24" fill="none" '
    'stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="4"/>'
    '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>'
    "</svg>"
)

MOON_ICON_SVG = (
    '<svg class="opl-theme-icon-moon" width="15" height="15" viewBox="0 0 24 24" fill="none" '
    'stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>'
    "</svg>"
)

ARROW_RIGHT_SVG = (
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>'
)

DEFAULT_MARK_SVG = (
    '<svg class="opl-brand-icon opl-brand-mark-svg" viewBox="0 0 32 32" width="26" height="26" aria-hidden="true">'
    '<rect width="32" height="32" rx="8" fill="currentColor"/>'
    '<path d="M9 16.5l4.5 4.5L23 11" stroke="var(--opl-accent-mark)" stroke-width="3" '
    'fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)

def _load_static_asset(filename: str) -> str:
    return (
        resources.files(__package__ or "opl_eval_core")
        .joinpath("static", filename)
        .read_text(encoding="utf-8")
        .strip()
    )


CORE_CSS = _load_static_asset("eval.css")
CHROME_JS = _load_static_asset("chrome.js")
CORE_JS = _load_static_asset("eval.js")


def build_theme_boot_js(brand: BrandConfig) -> str:
    """Render minimal synchronous FOUC-prevention bootstrap script configured from BrandConfig."""
    cfg_json = json.dumps(
        {"cookieName": brand.theme_cookie_name, "cookieDomain": brand.theme_cookie_domain},
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("</", "<\\/")
    return (
        f"(function(){{var cfg={cfg_json};window.__EVAL_THEME_CFG=cfg;"
        "var s=null;if(cfg.cookieName){try{"
        "var re=new RegExp('(?:^|;\\\\s*)'+cfg.cookieName+'=(light|dark|system)(?:;|$)');"
        "var m=(document.cookie||'').match(re);"
        "if(m){if(m[1]==='light'||m[1]==='dark'){s=m[1];try{localStorage.setItem('opl-theme',s);}catch(_){}}"
        "else{try{localStorage.removeItem('opl-theme');}catch(_){}}}"
        "}catch(_){}}"
        "if(!s){try{var ls=localStorage.getItem('opl-theme');if(ls==='light'||ls==='dark')s=ls;}catch(_){}}"
        "var d=window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches;"
        "var eff=(s==='light'||s==='dark')?s:(d?'dark':'light');"
        "document.documentElement.dataset.theme=eff;"
        "var meta=document.querySelector('meta[name=\"color-scheme\"]');"
        "if(meta){meta.content=(s==='light'||s==='dark')?s:'light dark';}"
        "})();"
    )


def _icon_svg(icon_key: str, size: int = 16) -> str:
    path_data = BUILTIN_ICON_PATHS.get(icon_key, BUILTIN_ICON_PATHS["grid"])
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{path_data}</svg>'
    )


def _render_brand_icons(brand: BrandConfig, *, small: bool = False) -> str:
    size = 22 if small else 26
    cls_extra = " opl-brand-icon--sm" if small else ""
    if brand.has_icon_light:
        dark_src = "/_core/brand/icon-dark.webp" if brand.has_icon_dark else "/_core/brand/icon-light.webp"
        return (
            f'<img alt="" class="opl-brand-icon opl-brand-icon--light{cls_extra}" '
            f'width="{size}" height="{size}" src="/_core/brand/icon-light.webp">'
            f'<img alt="" class="opl-brand-icon opl-brand-icon--dark{cls_extra}" '
            f'width="{size}" height="{size}" src="{dark_src}">'
        )
    if small:
        return (
            '<svg class="opl-brand-icon opl-brand-icon--sm" viewBox="0 0 32 32" width="22" height="22" aria-hidden="true">'
            '<rect width="32" height="32" rx="8" fill="currentColor"/>'
            '<path d="M9 16.5l4.5 4.5L23 11" stroke="var(--opl-accent-mark)" stroke-width="3" '
            'fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        )
    return DEFAULT_MARK_SVG


def _render_theme_toggle_button() -> str:
    return (
        '<button type="button" id="eval-theme-toggle" class="opl-theme-btn" '
        'aria-label="切换浅色或深色外观" title="切换浅色 / 深色外观">'
        f"{SUN_ICON_SVG}{MOON_ICON_SVG}</button>"
    )


def _render_switcher(brand: BrandConfig) -> str:
    sw = brand.switcher
    if not sw:
        return ""
    caption = html.escape(str(sw.get("caption") or "应用矩阵"))
    items_html = []
    for item in sw.get("items") or []:
        name = html.escape(str(item.get("name") or ""))
        desc = html.escape(str(item.get("desc") or ""))
        href = html.escape(str(item.get("href") or "/"))
        icon_key = str(item.get("icon") or "grid")
        items_html.append(
            f'<a class="opl-switcher__item" href="{href}">'
            f'<span class="opl-switcher__glyph">{_icon_svg(icon_key, 16)}</span>'
            f'<span class="opl-switcher__copy">'
            f'<span class="opl-switcher__name">{name}</span>'
            f'<span class="opl-switcher__desc">{desc}</span>'
            f"</span></a>"
        )
    foot_links = []
    for link in sw.get("footer") or []:
        label = html.escape(str(link.get("label") or ""))
        href = html.escape(str(link.get("href") or "/"))
        dot = '<span class="opl-switcher__status-dot" aria-hidden="true"></span>' if link.get("status_dot") else ""
        foot_links.append(f'<a class="opl-switcher__foot-link" href="{href}">{dot}<span>{label}</span></a>')
    foot_block = f'<div class="opl-switcher__foot">{"".join(foot_links)}</div>' if foot_links else ""
    return (
        '<div class="opl-switcher" data-eval-switcher>'
        f'<button type="button" class="opl-switcher__btn" aria-haspopup="dialog" aria-expanded="false" '
        f'aria-label="切换应用" title="切换应用">{NINE_DOT_SVG}</button>'
        f'<div class="opl-switcher__panel" role="dialog" aria-label="{caption}" hidden>'
        f'<div class="opl-switcher__caption">{caption}</div>'
        f'<div class="opl-switcher__grid">{"".join(items_html)}</div>'
        f"{foot_block}</div></div>"
    )


def _render_portal_header(brand: BrandConfig) -> str:
    if brand.parent_name:
        wordmark = (
            f'<span class="opl-brand-parent">{html.escape(brand.parent_name)}</span>'
            '<span class="opl-brand-sep" aria-hidden="true">/</span>'
            f'<span class="opl-brand-product">{html.escape(brand.product_name)}</span>'
        )
    else:
        wordmark = f'<span class="opl-brand-parent">{html.escape(brand.product_name)}</span>'

    nav_links_html = "".join(
        f'<a class="eval-nav__link" href="{html.escape(link["href"])}">{html.escape(link["label"])}</a>'
        for link in brand.nav_links
    )
    return (
        '<header class="eval-nav-wrap">'
        '<nav class="eval-nav" aria-label="全局导航">'
        '<div class="opl-brand-anchor">'
        f"{_render_switcher(brand)}"
        '<a class="opl-brand-lockup" href="/">'
        f"{_render_brand_icons(brand, small=False)}"
        f'<span class="opl-brand-wordmark">{wordmark}</span>'
        "</a></div>"
        f'<div class="eval-nav__actions">{nav_links_html}{_render_theme_toggle_button()}</div>'
        "</nav></header>"
    )


def _render_workbench_topbar(
    brand: BrandConfig,
    *,
    title: str,
    meta_text: str = "",
    actions_html: str = "",
    home_href: str = "/",
) -> str:
    meta_html = f'<span class="eval-wb-meta">{html.escape(meta_text)}</span>' if meta_text else ""
    return (
        '<header class="eval-wb-topbar">'
        '<div class="eval-wb-topbar__inner">'
        '<div class="eval-wb-brand">'
        f'<a class="opl-brand-lockup" href="{html.escape(home_href)}" aria-label="返回评测平台首页" title="返回首页">'
        f"{_render_brand_icons(brand, small=True)}"
        "</a>"
        f'<span class="eval-wb-title">{html.escape(title)}</span>'
        f"{meta_html}"
        "</div>"
        f'<div class="eval-wb-actions">{actions_html}{_render_theme_toggle_button()}</div>'
        "</div>"
        '<div class="wb-hairline-progress" aria-hidden="true"><div id="wb-hairline-fill" class="wb-hairline-progress__fill"></div></div>'
        "</header>"
    )


def _page_shell(
    *,
    title: str,
    body_html: str,
    brand: BrandConfig | None = None,
    description: str = "",
    canonical_origin: str = "",
    include_eval_js: bool = False,
    referrer_policy: str = "no-referrer",
) -> str:
    eff_brand = brand or BrandConfig()
    esc_title = html.escape(title)
    esc_ref = html.escape(referrer_policy)
    favicon_href = "/_core/brand/icon-light.webp" if eff_brand.has_icon_light else FAVICON_DATA_URI
    favicon_type = ' type="image/webp"' if eff_brand.has_icon_light else ""
    apple_icon_tag = (
        '\n  <link rel="apple-touch-icon" sizes="180x180" href="/_core/brand/apple-touch-icon.png">'
        if eff_brand.has_apple_touch_icon
        else ""
    )
    meta_desc = f'\n  <meta name="description" content="{html.escape(description)}">' if description else ""
    og_tags = ""
    if eff_brand.has_og_card and canonical_origin:
        origin_clean = canonical_origin.rstrip("/")
        og_tags = (
            f'\n  <meta property="og:type" content="website">'
            f'\n  <meta property="og:title" content="{esc_title}">'
            + (f'\n  <meta property="og:description" content="{html.escape(description)}">' if description else "")
            + f'\n  <meta property="og:url" content="{html.escape(origin_clean)}/">'
            f'\n  <meta property="og:image" content="{html.escape(origin_clean)}/_core/brand/og-card.png">'
            f'\n  <meta property="og:image:width" content="1200">'
            f'\n  <meta property="og:image:height" content="630">'
            f'\n  <meta name="twitter:card" content="summary_large_image">'
            f'\n  <meta name="twitter:image" content="{html.escape(origin_clean)}/_core/brand/og-card.png">'
        )
    eval_script = '<script src="/_core/static/eval.js" defer></script>' if include_eval_js else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <meta name="referrer" content="{esc_ref}">
  <title>{esc_title}</title>{meta_desc}{og_tags}
  <link rel="icon"{favicon_type} href="{favicon_href}">{apple_icon_tag}
  <script src="/_core/static/theme-boot.js"></script>
  <link rel="stylesheet" href="/_core/static/eval.css">
</head>
<body>
{body_html}
<script src="/_core/static/chrome.js" defer></script>
{eval_script}
</body>
</html>
"""


def render_root_portal(
    public_projects: list[dict[str, Any]],
    *,
    brand: BrandConfig | None = None,
    canonical_origin: str = "",
) -> str:
    eff_brand = brand or BrandConfig()
    if len(public_projects) == 1:
        p = public_projects[0]
        slug = html.escape(str(p["slug"]))
        title = html.escape(str(p.get("title") or p["slug"]))
        track_label = "问卷盲评" if p.get("track") == "survey" else "定制交互"
        expires = html.escape(str(p.get("expires_on") or ""))
        meta_parts = [f'<span class="meta-item">{track_label}</span>', f'<span class="meta-item">路径 <code>/{slug}/</code></span>']
        if expires:
            meta_parts.append(f'<span class="meta-item">有效期至 {expires}</span>')
        projects_html = (
            '<article class="project-card project-card--featured project-card--solo">'
            '<div class="project-card__lead">'
            f'<span class="eval-glyph eval-glyph--lg eval-glyph--accent">{_icon_svg("check", 20)}</span>'
            '<div class="project-card__body">'
            f'<h3 class="project-card__title">{title}</h3>'
            f'<p class="project-card__meta">{"".join(meta_parts)}</p>'
            "</div></div>"
            f'<div class="project-card__action"><a class="btn btn--cta btn--lg" href="/{slug}/">'
            f"<span>进入评测</span>{ARROW_RIGHT_SVG}</a></div>"
            "</article>"
        )
    elif len(public_projects) > 1:
        cards = []
        for idx, p in enumerate(public_projects):
            slug = html.escape(str(p["slug"]))
            title = html.escape(str(p.get("title") or p["slug"]))
            track_label = "问卷盲评" if p.get("track") == "survey" else "定制交互"
            expires = html.escape(str(p.get("expires_on") or ""))
            meta_parts = [f'<span class="meta-item">{track_label}</span>', f'<span class="meta-item">路径 <code>/{slug}/</code></span>']
            if expires:
                meta_parts.append(f'<span class="meta-item">有效期至 {expires}</span>')
            featured_cls = " project-card--featured" if idx == 0 else ""
            glyph_cls = "eval-glyph eval-glyph--accent" if idx == 0 else "eval-glyph"
            cards.append(
                f'<article class="project-card{featured_cls}">'
                '<div class="project-card__lead">'
                f'<span class="{glyph_cls}">{_icon_svg("check", 18)}</span>'
                '<div class="project-card__body">'
                f'<h3 class="project-card__title">{title}</h3>'
                f'<p class="project-card__meta">{"".join(meta_parts)}</p>'
                "</div></div>"
                '<div class="project-card__foot">'
                f'<span class="muted">{track_label}</span>'
                f'<a class="btn btn--cta btn--sm" href="/{slug}/"><span>进入评测</span>{ARROW_RIGHT_SVG}</a>'
                "</div></article>"
            )
        projects_html = f'<div class="projects-grid">{"".join(cards)}</div>'
    else:
        projects_html = (
            '<div class="empty-card">'
            "<h3>当前暂无公开列出的评测项目</h3>"
            "<p>私密研究课题默认不对外展示。受邀临床专家请直接点击项目负责人发送的专属邀请链接进入对应评测工作台。</p>"
            "</div>"
        )

    footer_links_html = "".join(
        f'<a href="{html.escape(link["href"])}">{html.escape(link["label"])}</a>'
        for link in eff_brand.footer_links
    )
    footer_brand_html = f"<strong>{html.escape(eff_brand.footer_brand)}</strong>"
    if eff_brand.footer_note:
        footer_brand_html += f'<span>·</span><span>{html.escape(eff_brand.footer_note)}</span>'

    page_title = (
        f"{eff_brand.product_name} · {eff_brand.parent_name}"
        if eff_brand.parent_name
        else eff_brand.portal_title
    )
    body = f"""
    <div class="eval-page--portal">
      {_render_portal_header(eff_brand)}
      <main class="eval-main">
        <section aria-labelledby="hero-heading" class="eval-hero">
          <h1 class="eval-hero__title" id="hero-heading">{html.escape(eff_brand.portal_title)}</h1>
          <p class="eval-hero__lede">{html.escape(eff_brand.portal_subtitle)}</p>
        </section>

        <section aria-labelledby="projects-heading" class="eval-section">
          <div class="section-head">
            <h2 id="projects-heading">公开评测项目</h2>
            <p class="section-head__note">仅展示公开示例，受邀研究项目经专属链接进入</p>
          </div>
          {projects_html}
        </section>

        <section aria-labelledby="pillars-heading" class="eval-section">
          <div class="section-head">
            <h2 id="pillars-heading">评审机制与安全保障</h2>
            <p class="section-head__note">专为临床专家盲评设计</p>
          </div>
          <div class="pillars-grid">
            <article class="pillar-card">
              <div class="pillar-card__head">
                <span class="eval-glyph">{_icon_svg("key", 18)}</span>
                <h3>受邀专家免注册直达</h3>
              </div>
              <p>专属邀请链接自动清洗地址栏并下发受限会话，手机微信与桌面端均可随时中断续评。</p>
            </article>
            <article class="pillar-card">
              <div class="pillar-card__head">
                <span class="eval-glyph">{_icon_svg("layers", 18)}</span>
                <h3>双盲对照与项目隔离</h3>
              </div>
              <p>候选方案按确定性密码学规则独立随机排序，各课题账号、Cookie 与数据目录彼此隔离。</p>
            </article>
            <article class="pillar-card">
              <div class="pillar-card__head">
                <span class="eval-glyph">{_icon_svg("shield", 18)}</span>
                <h3>去标识化与质控导出</h3>
              </div>
              <p>严禁患者可识别信息入库，自动统计页面有效阅读耗时并支持标准化揭盲结果导出。</p>
            </article>
          </div>
        </section>
      </main>
      <footer class="eval-footer">
        <div class="eval-footer__inner">
          <div class="eval-footer__brand">{footer_brand_html}</div>
          <div class="eval-footer__links">{footer_links_html}</div>
        </div>
      </footer>
    </div>
    """
    return _page_shell(
        title=page_title,
        body_html=body,
        brand=eff_brand,
        description=eff_brand.portal_subtitle,
        canonical_origin=canonical_origin,
        include_eval_js=False,
        referrer_policy="strict-origin",
    )


def render_project_login(
    slug: str,
    title: str,
    description: str,
    error_msg: str = "",
    *,
    brand: BrandConfig | None = None,
) -> str:
    eff_brand = brand or BrandConfig()
    boot_json = json.dumps({"slug": slug}, ensure_ascii=False)
    err_block = (
        f'<div id="login-msg" class="status-msg err">{html.escape(error_msg)}</div>'
        if error_msg
        else '<div id="login-msg" class="status-msg"></div>'
    )
    desc_html = f'<p class="muted" style="margin:0">{html.escape(description)}</p>' if description else ""
    body = f"""
    <div class="eval-page--workbench">
      {_render_workbench_topbar(eff_brand, title=title, meta_text=f"/{slug}/")}
      <main class="auth-wrap">
        <section class="auth-card" aria-labelledby="login-heading">
          <div class="auth-card__head">
            <span class="eval-glyph eval-glyph--lg eval-glyph--accent">{_icon_svg("key", 20)}</span>
            <h1 id="login-heading">受邀专家登录</h1>
            {desc_html}
          </div>
          <p class="muted" style="margin:0 0 18px">请通过专属邀请链接直接进入，或输入项目短口令：</p>
          <form id="eval-login-form">
            <label class="field-label" for="short-code-input">项目专属短口令</label>
            <input id="short-code-input" type="password" autocomplete="one-time-code" placeholder="例如 R01-8F3A2C">
            <div style="margin-top:16px">
              <button type="submit" class="btn btn--cta btn--lg" style="width:100%">进入盲评工作台</button>
            </div>
            {err_block}
          </form>
        </section>
      </main>
    </div>
    <script id="eval-boot-config" type="application/json">{boot_json}</script>
    """
    return _page_shell(
        title=f"{title} · 专家登录",
        body_html=body,
        brand=eff_brand,
        include_eval_js=True,
    )


def render_project_workspace(
    slug: str,
    title: str,
    rater_anon_id: str,
    initial_case_id: str | None = None,
    *,
    brand: BrandConfig | None = None,
) -> str:
    eff_brand = brand or BrandConfig()
    boot_obj: dict[str, Any] = {"slug": slug}
    if initial_case_id:
        boot_obj["initial_case_id"] = initial_case_id
    boot_json = json.dumps(boot_obj, ensure_ascii=False)
    actions_html = (
        '<button id="focus-mode-btn" type="button" class="btn btn--sm btn--outline" title="沉浸盲评模式 (F)" aria-pressed="false">沉浸盲评</button>'
        '<button id="shortcut-help-btn" type="button" class="btn btn--sm btn--outline" title="快捷键帮助 (?)" aria-label="快捷键帮助">?</button>'
        '<button id="logout-btn" type="button" class="btn btn--sm btn--outline">退出登录</button>'
    )
    body = f"""
    <div class="eval-page--workbench">
      {_render_workbench_topbar(eff_brand, title=title, meta_text=f"专家 {rater_anon_id}", actions_html=actions_html)}
      <main id="eval-workspace" class="wb-container wb-container--wide">
        <div class="card"><p class="muted" style="margin:0">正在加载评测病例与历史进度...</p></div>
      </main>
    </div>
    <script id="eval-boot-config" type="application/json">{boot_json}</script>
    """
    return _page_shell(
        title=f"{title} · 盲评工作台",
        body_html=body,
        brand=eff_brand,
        include_eval_js=True,
    )


def _render_analytics_card(summary: dict[str, Any] | None) -> str:
    if not summary or not (summary.get("overview") or {}).get("total_submissions"):
        return (
            '<div class="card">'
            "<h2>统计汇总、一致性与质控</h2>"
            '<p class="muted" style="margin:0">尚无提交记录；专家提交评分后，此处将自动展示各方案多维均值/中位数、Krippendorff’s α 一致性与高分歧待复核病例。</p>'
            "</div>"
        )

    ov = summary["overview"]
    qc = summary["quality_control"]
    fast_cnt = int(qc.get("fast_submissions_count") or 0)
    sl_list = qc.get("straight_lining_raters") or []
    dis_list = qc.get("disagreed_cases") or []
    med_s = f"{ov['median_duration_ms'] / 1000.0:.1f}s" if ov.get("median_duration_ms") is not None else "N/A"

    dim_blocks: list[str] = []
    for qs in summary.get("question_summaries") or []:
        qtype = qs["type"]
        if qtype == "text":
            continue
        scope_tag = "逐方案" if qs.get("scope") == "per_arm" else "整例"
        prompt_txt = str(qs["prompt"]).strip()
        sep = " " if prompt_txt.endswith(("？", "?")) else " · "
        dim_blocks.append(
            f'<div class="analytics-dim-head">{html.escape(prompt_txt)}{sep}<code>{html.escape(qs["id"])}</code>（{scope_tag}）</div>'
        )
        if qtype == "likert":
            rows_html = []
            arm_items = [(aid, st) for aid, st in (qs.get("by_arm") or {}).items() if st.get("n")]
            scale_max = max([float(st.get("max") or 5.0) for _, st in arm_items] + [5.0])
            for aid, st in arm_items:
                bar_pct = max(0, min(100, round((float(st["mean"]) / scale_max) * 100)))
                mean_cell = (
                    f'<div class="analytics-metric-cell"><span>{st["mean"]:.2f} ± {st["std"]:.2f}</span>'
                    f'<span class="analytics-bar-wrap" aria-hidden="true"><span class="analytics-bar-fill" style="width:{bar_pct}%"></span></span></div>'
                )
                rows_html.append(
                    f"<tr><td><code>{html.escape(aid)}</code></td><td>{st['n']}</td>"
                    f"<td>{mean_cell}</td>"
                    f"<td>{st['median']:.2f} ({st['q1']:.2f}–{st['q3']:.2f})</td>"
                    f"<td>{st['min']:.0f}–{st['max']:.0f}</td></tr>"
                )
            dim_blocks.append(
                '<div class="table-wrap"><table><thead><tr><th>方案</th><th>n</th><th>均值 ± 标准差</th><th>中位数 (IQR)</th><th>极值</th></tr></thead>'
                f"<tbody>{''.join(rows_html)}</tbody></table></div>"
            )
        elif qtype == "pairwise":
            rows_html = []
            for aid, st in (qs.get("by_arm") or {}).items():
                if st.get("win_rate") is not None:
                    wr_pct = max(0, min(100, round(float(st["win_rate"]) * 100)))
                    wr_cell = (
                        f'<div class="analytics-metric-cell"><span>{st["win_rate"] * 100:.1f}%</span>'
                        f'<span class="analytics-bar-wrap" aria-hidden="true"><span class="analytics-bar-fill" style="width:{wr_pct}%"></span></span></div>'
                    )
                else:
                    wr_cell = "N/A"
                rows_html.append(
                    f"<tr><td><code>{html.escape(aid)}</code></td><td>{st['appearances']}</td>"
                    f"<td>{st['wins']}</td><td>{st['ties']}</td><td>{st['losses']}</td><td>{wr_cell}</td></tr>"
                )
            dim_blocks.append(
                '<div class="table-wrap"><table><thead><tr><th>方案</th><th>出场</th><th>胜</th><th>平</th><th>负</th><th>胜率</th></tr></thead>'
                f"<tbody>{''.join(rows_html)}</tbody></table></div>"
            )
        elif qtype == "ranking":
            rows_html = []
            for aid, st in (qs.get("by_arm") or {}).items():
                if st.get("first_place_rate") is not None:
                    fpr_pct = max(0, min(100, round(float(st["first_place_rate"]) * 100)))
                    fpr_cell = (
                        f'<div class="analytics-metric-cell"><span>{st["first_place_rate"] * 100:.1f}%</span>'
                        f'<span class="analytics-bar-wrap" aria-hidden="true"><span class="analytics-bar-fill" style="width:{fpr_pct}%"></span></span></div>'
                    )
                else:
                    fpr_cell = "N/A"
                rows_html.append(
                    f"<tr><td><code>{html.escape(aid)}</code></td><td>{st['n']}</td><td>{st['mean_rank']}</td><td>{fpr_cell}</td></tr>"
                )
            dim_blocks.append(
                '<div class="table-wrap"><table><thead><tr><th>方案</th><th>n</th><th>平均名次</th><th>第一名比例</th></tr></thead>'
                f"<tbody>{''.join(rows_html)}</tbody></table></div>"
            )
        elif qtype in ("single_choice", "multi_choice"):
            opt_labels = qs.get("option_labels") or {}
            rows_html = []
            for aid, st in (qs.get("by_arm") or {}).items():
                opts_txt = "；".join(
                    f"{opt_labels.get(opt, opt)}: {d['count']} ({d['pct'] * 100:.1f}%)"
                    for opt, d in st["options"].items()
                )
                rows_html.append(f"<tr><td><code>{html.escape(aid)}</code></td><td>{st['n']}</td><td>{html.escape(opts_txt or '-')}</td></tr>")
            dim_blocks.append(
                '<div class="table-wrap"><table><thead><tr><th>方案</th><th>n</th><th>选项分布</th></tr></thead>'
                f"<tbody>{''.join(rows_html)}</tbody></table></div>"
            )

    irr_rows_html = []
    for row in summary.get("inter_rater_reliability") or []:
        a_s = f"{row['alpha']:.3f}" if row["alpha"] is not None else "N/A"
        e_s = f"{row['exact_agreement'] * 100:.1f}%" if row["exact_agreement"] is not None else "N/A"
        w_s = f"{row['within_one_agreement'] * 100:.1f}%" if row["within_one_agreement"] is not None else "-"
        irr_rows_html.append(
            f"<tr><td><code>{html.escape(row['id'])}</code></td><td>{html.escape(row['level'])}</td>"
            f"<td>{row['units_paired']}</td><td>{a_s}</td><td>{e_s}</td><td>{w_s}</td></tr>"
        )

    dis_html = ""
    if dis_list:
        d_rows = []
        for d in dis_list[:10]:
            vals_str = ", ".join(f"{k}:{v}" for k, v in d["values_by_rater"].items())
            d_rows.append(
                f"<tr><td><code>{html.escape(d['case_id'])}</code></td><td><code>{html.escape(d['question_id'])}</code></td>"
                f"<td><code>{html.escape(d['arm_id'])}</code></td><td>{html.escape(vals_str)}</td></tr>"
            )
        dis_html = (
            '<div class="analytics-section-title">高分歧待复核病例（前 10 项）</div>'
            '<div class="table-wrap"><table><thead><tr><th>病例</th><th>题目</th><th>对象</th><th>各专家打分</th></tr></thead>'
            f"<tbody>{''.join(d_rows)}</tbody></table></div>"
        )

    fast_cls = "qc-pill qc-pill--warn" if fast_cnt > 0 else "qc-pill"
    sl_cls = "qc-pill qc-pill--warn" if sl_list else "qc-pill"
    dis_cls = "qc-pill qc-pill--warn" if dis_list else "qc-pill"
    return (
        '<div class="card">'
        "<h2>统计汇总、一致性与质控</h2>"
        f'<p class="muted" style="margin:0 0 12px">有效提交 {ov["total_submissions"]} 条 · 参与专家 {ov["unique_raters"]} 人 · 中位作答时长 {med_s}</p>'
        '<div class="qc-summary-grid">'
        f'<div class="{fast_cls}">过快提交（&lt; {ov["min_duration_ms_threshold"] / 1000.0:.1f}s）：<strong>{fast_cnt}</strong></div>'
        f'<div class="{sl_cls}">疑似连点提醒：<strong>{len(sl_list)}</strong></div>'
        f'<div class="{dis_cls}">高分歧待复核项：<strong>{len(qc.get("disagreed_cases") or [])}</strong></div>'
        "</div>"
        '<div class="analytics-section-title">各维度 × 各方案得分汇总</div>'
        f"{''.join(dim_blocks)}"
        '<div class="analytics-section-title">组间一致性（Krippendorff’s α）</div>'
        '<div class="table-wrap"><table><thead><tr><th>题目</th><th>量纲</th><th>配对单元</th><th>α</th><th>精确一致</th><th>±1 一致</th></tr></thead>'
        f"<tbody>{''.join(irr_rows_html) or '<tr><td colspan=6 class=muted>暂无可计算的配对题目。</td></tr>'}</tbody></table></div>"
        f"{dis_html}"
        "</div>"
    )


def render_admin_page(
    *,
    slug: str,
    title: str,
    rubric_version: str,
    authenticated: bool,
    progress_rows: list[dict[str, Any]] | None = None,
    analytics_summary: dict[str, Any] | None = None,
    brand: BrandConfig | None = None,
) -> str:
    eff_brand = brand or BrandConfig()
    esc_slug = html.escape(slug)
    if not authenticated:
        body = f"""
        <div class="eval-page--workbench">
          {_render_workbench_topbar(eff_brand, title=f"{title} · 管理端", meta_text=f"/{slug}/admin/")}
          <main class="auth-wrap">
            <form method="post" action="/{esc_slug}/admin/login" class="auth-card">
              <div class="auth-card__head">
                <span class="eval-glyph eval-glyph--lg">{_icon_svg("shield", 20)}</span>
                <h1>项目管理鉴权</h1>
                <p class="muted" style="margin:0">请输入项目级 Admin Token 查看专家完成度并导出揭盲结果。</p>
              </div>
              <label class="field-label" for="admin-token-input">Admin Token</label>
              <input id="admin-token-input" type="password" name="admin_token" required placeholder="输入项目管理员令牌">
              <div style="margin-top:16px">
                <button type="submit" class="btn btn--cta btn--lg" style="width:100%">登录管理台</button>
              </div>
            </form>
          </main>
        </div>
        """
        return _page_shell(title=f"{title} · 管理登录", body_html=body, brand=eff_brand, include_eval_js=False)

    rows = progress_rows or []
    rater_count = len(rows)
    completed_sum = sum(int(r.get("completed_count") or 0) for r in rows)
    total_possible = sum(int(r.get("total_cases") or 0) for r in rows)
    avg_rate = f"{round((completed_sum / total_possible) * 100)}%" if total_possible > 0 else "0%"

    trs = []
    for r in rows:
        missing_txt = ", ".join(r["missing_case_ids"][:6])
        if len(r["missing_case_ids"]) > 6:
            missing_txt += f" 等 {len(r['missing_case_ids'])} 例"
        trs.append(
            f"<tr>"
            f"<td><code>{html.escape(r['rater_anon_id'])}</code></td>"
            f"<td>{html.escape(r['display_name'] or '-')}</td>"
            f"<td>{html.escape(r['affiliation'] or '-')}</td>"
            f"<td>{r['completed_count']} / {r['total_cases']}</td>"
            f"<td>{round(r['total_duration_ms'] / 1000.0, 1)}s</td>"
            f"<td><code>{html.escape(r['short_code'])}</code></td>"
            f"<td class='muted missing-cases' title='{html.escape(missing_txt or '全部完成')}'>{html.escape(missing_txt or '全部完成')}</td>"
            f"</tr>"
        )
    table_body = "".join(trs) or "<tr><td colspan='7' class='muted'>尚未导入受邀专家名单（raters.csv）。</td></tr>"

    actions = (
        f'<a class="btn btn--sm btn--cta" href="/{esc_slug}/admin/export.jsonl">导出 L2 JSONL</a>'
        f'<a class="btn btn--sm btn--outline" href="/{esc_slug}/admin/export.csv">导出揭盲 CSV</a>'
        f'<a class="btn btn--sm btn--outline" href="/{esc_slug}/admin/report.json">下载统计 JSON</a>'
        f'<form method="post" action="/{esc_slug}/admin/logout" style="margin:0">'
        '<button type="submit" class="btn btn--sm btn--outline">退出管理台</button></form>'
    )
    body = f"""
    <div class="eval-page--workbench">
      {_render_workbench_topbar(eff_brand, title=title, meta_text=f"管理后台 · 量表 {rubric_version}", actions_html=actions)}
      <main class="wb-container">
        <div class="admin-stats">
          <div class="stat-card">
            <div class="stat-card__label">受邀专家人数</div>
            <div class="stat-card__value">{rater_count}</div>
          </div>
          <div class="stat-card">
            <div class="stat-card__label">累计已评病例</div>
            <div class="stat-card__value">{completed_sum}</div>
          </div>
          <div class="stat-card">
            <div class="stat-card__label">平均完成率</div>
            <div class="stat-card__value">{avg_rate}</div>
          </div>
        </div>
        <div class="card">
          <h2>专家评分进度与质控</h2>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>匿名编号</th><th>姓名（仅管理可见）</th><th>单位</th><th>完成进度</th><th>累计有效耗时</th><th>短口令</th><th>缺漏病例</th>
                </tr>
              </thead>
              <tbody>{table_body}</tbody>
            </table>
          </div>
        </div>
        {_render_analytics_card(analytics_summary)}
        <form method="post" action="/{esc_slug}/admin/raters/import-form" class="card">
          <h2>导入受邀专家名单（raters.csv）</h2>
          <p class="muted" style="margin:0 0 12px">字段格式：<code>rater_anon_id,display_name,affiliation,group,email[,assigned_cases]</code>（可选 <code>assigned_cases</code> 用 <code>|</code> 分隔指定病例；严禁提交至公开 Git 仓库）。</p>
          <textarea name="csv_text" placeholder="rater_anon_id,display_name,affiliation,group,email&#10;R01,张医生,示范医院,senior,doc1@example.org"></textarea>
          <div style="margin-top:14px">
            <button type="submit" class="btn btn--cta">导入并签发邀请链接</button>
          </div>
        </form>
      </main>
    </div>
    """
    return _page_shell(title=f"{title} · 管理后台", body_html=body, brand=eff_brand, include_eval_js=False)


def render_admin_import_result(
    *,
    slug: str,
    title: str,
    issued: list[dict[str, str]],
    origin: str,
    brand: BrandConfig | None = None,
) -> str:
    eff_brand = brand or BrandConfig()
    esc_slug = html.escape(slug)
    lines = []
    for item in issued:
        tok = item["magic_token"]
        link = f"{origin.rstrip('/')}/{slug}/?t={tok}" if not tok.startswith("(") else tok
        lines.append(
            f"<li><code>{html.escape(item['rater_anon_id'])}</code> · "
            f"短口令 <code>{html.escape(item['short_code'])}</code> · "
            f"链接 <code>{html.escape(link)}</code></li>"
        )
    body = f"""
    <div class="eval-page--workbench">
      {_render_workbench_topbar(eff_brand, title=title, meta_text="专家名单导入结果")}
      <main class="wb-container">
        <div class="card">
          <h2>已导入 {len(issued)} 位专家</h2>
          <p class="muted" style="margin:0">请立即离线保存以下专属邀请链接与短口令，刷新页面后将不再显示明文令牌。</p>
          <ul class="import-list">{"".join(lines)}</ul>
          <a class="btn btn--cta" href="/{esc_slug}/admin/">返回管理后台</a>
        </div>
      </main>
    </div>
    """
    return _page_shell(title=f"{title} · 导入结果", body_html=body, brand=eff_brand, include_eval_js=False)
