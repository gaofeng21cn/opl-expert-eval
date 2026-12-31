"""Zero-build HTML5/CSS3/Vanilla-JS templates for opl-eval-core.

Design system:
- 92% pure neutral porcelain/obsidian Light/Dark surfaces + precision sky-cobalt accent (#0369a1 / #38bdf8)
- Dual-mode 56px frosted public portal topbar & 48px workbench topbar
- Fail-open brand overlay support via BrandConfig (wordmark, icons, optional 9-dot app switcher, footer links)
- Zero external CDN requests, zero inline event handlers, strict subpath isolation under /<slug>/*
"""

from __future__ import annotations

import html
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

CORE_CSS = """
:root {
  color-scheme: light dark;

  /* Light baseline (Porcelain & Graphite + Precision Sky-700) */
  --opl-bg-canvas-light: #ffffff;
  --opl-bg-app-light: #fafafa;
  --opl-bg-subtle-light: #f5f5f7;
  --opl-bg-surface-light: #ffffff;
  --opl-bg-inset-light: #f1f2f5;
  --opl-bg-topbar-light: rgba(255, 255, 255, 0.86);

  --opl-ink-primary-light: #171717;
  --opl-ink-secondary-light: #404040;
  --opl-ink-muted-light: #525866;

  --opl-border-subtle-light: rgba(23, 23, 23, 0.06);
  --opl-border-light: #e5e5e5;
  --opl-border-strong-light: #d1d5db;

  --opl-accent-light: #0369a1;
  --opl-accent-fill-light: #0369a1;
  --opl-accent-hover-light: #075985;
  --opl-accent-soft-light: #f0f9ff;
  --opl-accent-border-light: #bae6fd;
  --opl-accent-mark-light: #38bdf8;

  --opl-cta-bg-light: #171717;
  --opl-cta-fg-light: #ffffff;
  --opl-cta-hover-light: #2b2b30;

  --opl-ok-light: #15803d;
  --opl-ok-soft-light: #f0fdf4;
  --opl-ok-border-light: #bbf7d0;
  --opl-warn-light: #b45309;
  --opl-warn-soft-light: #fffbeb;
  --opl-warn-border-light: #fde68a;
  --opl-danger-light: #b91c1c;
  --opl-danger-soft-light: #fef2f2;
  --opl-danger-border-light: #fecaca;

  --opl-shadow-card-light: 0 1px 2px rgba(17, 17, 17, 0.04), 0 8px 24px -10px rgba(17, 17, 17, 0.06);
  --opl-shadow-popover-light: 0 0 0 1px rgba(17, 17, 17, 0.08), 0 18px 42px -8px rgba(17, 17, 17, 0.16),
    0 4px 12px -2px rgba(17, 17, 17, 0.06);

  /* Dark baseline (Deep Obsidian + Luminous Sky-400) */
  --opl-bg-canvas-dark: #0c0d10;
  --opl-bg-app-dark: #0c0d10;
  --opl-bg-subtle-dark: #13151b;
  --opl-bg-surface-dark: #161921;
  --opl-bg-inset-dark: #1e222d;
  --opl-bg-topbar-dark: rgba(12, 13, 16, 0.84);

  --opl-ink-primary-dark: #f3f4f6;
  --opl-ink-secondary-dark: #b4bac8;
  --opl-ink-muted-dark: #9ca3b5;

  --opl-border-subtle-dark: rgba(255, 255, 255, 0.08);
  --opl-border-dark: rgba(255, 255, 255, 0.14);
  --opl-border-strong-dark: rgba(255, 255, 255, 0.24);

  --opl-accent-dark: #38bdf8;
  --opl-accent-fill-dark: #0369a1;
  --opl-accent-hover-dark: #075985;
  --opl-accent-soft-dark: rgba(56, 189, 248, 0.13);
  --opl-accent-border-dark: rgba(56, 189, 248, 0.34);
  --opl-accent-mark-dark: #0369a1;

  --opl-cta-bg-dark: #f4f4f6;
  --opl-cta-fg-dark: #0c0d10;
  --opl-cta-hover-dark: #e2e5ec;

  --opl-ok-dark: #22c55e;
  --opl-ok-soft-dark: rgba(34, 197, 94, 0.14);
  --opl-ok-border-dark: rgba(34, 197, 94, 0.32);
  --opl-warn-dark: #f59e0b;
  --opl-warn-soft-dark: rgba(245, 158, 11, 0.15);
  --opl-warn-border-dark: rgba(245, 158, 11, 0.34);
  --opl-danger-dark: #f87171;
  --opl-danger-soft-dark: rgba(248, 113, 113, 0.15);
  --opl-danger-border-dark: rgba(248, 113, 113, 0.34);

  --opl-shadow-card-dark: inset 0 1px 0 rgba(255, 255, 255, 0.04), 0 10px 28px -10px rgba(0, 0, 0, 0.45);
  --opl-shadow-popover-dark: inset 0 1px 0 rgba(255, 255, 255, 0.07), 0 0 0 1px rgba(255, 255, 255, 0.12),
    0 22px 48px -8px rgba(0, 0, 0, 0.68);

  /* Active resolved tokens (default light) */
  --opl-bg-canvas: var(--opl-bg-canvas-light);
  --opl-bg-app: var(--opl-bg-app-light);
  --opl-bg-subtle: var(--opl-bg-subtle-light);
  --opl-bg-surface: var(--opl-bg-surface-light);
  --opl-bg-inset: var(--opl-bg-inset-light);
  --opl-bg-topbar: var(--opl-bg-topbar-light);

  --opl-ink-primary: var(--opl-ink-primary-light);
  --opl-ink-secondary: var(--opl-ink-secondary-light);
  --opl-ink-muted: var(--opl-ink-muted-light);

  --opl-border-subtle: var(--opl-border-subtle-light);
  --opl-border: var(--opl-border-light);
  --opl-border-strong: var(--opl-border-strong-light);

  --opl-accent: var(--opl-accent-light);
  --opl-accent-fill: var(--opl-accent-fill-light);
  --opl-accent-hover: var(--opl-accent-hover-light);
  --opl-accent-soft: var(--opl-accent-soft-light);
  --opl-accent-border: var(--opl-accent-border-light);
  --opl-accent-mark: var(--opl-accent-mark-light);

  --opl-cta-bg: var(--opl-cta-bg-light);
  --opl-cta-fg: var(--opl-cta-fg-light);
  --opl-cta-hover: var(--opl-cta-hover-light);

  --opl-ok: var(--opl-ok-light);
  --opl-ok-soft: var(--opl-ok-soft-light);
  --opl-ok-border: var(--opl-ok-border-light);
  --opl-warn: var(--opl-warn-light);
  --opl-warn-soft: var(--opl-warn-soft-light);
  --opl-warn-border: var(--opl-warn-border-light);
  --opl-danger: var(--opl-danger-light);
  --opl-danger-soft: var(--opl-danger-soft-light);
  --opl-danger-border: var(--opl-danger-border-light);

  --opl-shadow-card: var(--opl-shadow-card-light);
  --opl-shadow-popover: var(--opl-shadow-popover-light);

  /* Typography, geometry & motion */
  --opl-font-sans: -apple-system, BlinkMacSystemFont, "Inter Variable", Inter, "SF Pro Text",
    "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
  --opl-font-mono: ui-monospace, "SFMono-Regular", "SF Mono", Menlo, Consolas, monospace;

  --opl-r-sm: 8px;
  --opl-r-md: 12px;
  --opl-r-lg: 16px;
  --opl-r-pill: 9999px;

  --opl-topbar-public-h: 56px;
  --opl-topbar-workbench-h: 48px;
  --opl-ease: cubic-bezier(0.22, 1, 0.36, 1);
}

:root:has(> head > meta[name="color-scheme"][content="dark"]) {
  color-scheme: dark;
}
:root:has(> head > meta[name="color-scheme"][content="light"]) {
  color-scheme: light;
}

@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]):not(:has(> head > meta[name="color-scheme"][content="light"])) {
    --opl-bg-canvas: var(--opl-bg-canvas-dark);
    --opl-bg-app: var(--opl-bg-app-dark);
    --opl-bg-subtle: var(--opl-bg-subtle-dark);
    --opl-bg-surface: var(--opl-bg-surface-dark);
    --opl-bg-inset: var(--opl-bg-inset-dark);
    --opl-bg-topbar: var(--opl-bg-topbar-dark);
    --opl-ink-primary: var(--opl-ink-primary-dark);
    --opl-ink-secondary: var(--opl-ink-secondary-dark);
    --opl-ink-muted: var(--opl-ink-muted-dark);
    --opl-border-subtle: var(--opl-border-subtle-dark);
    --opl-border: var(--opl-border-dark);
    --opl-border-strong: var(--opl-border-strong-dark);
    --opl-accent: var(--opl-accent-dark);
    --opl-accent-fill: var(--opl-accent-fill-dark);
    --opl-accent-hover: var(--opl-accent-hover-dark);
    --opl-accent-soft: var(--opl-accent-soft-dark);
    --opl-accent-border: var(--opl-accent-border-dark);
    --opl-accent-mark: var(--opl-accent-mark-dark);
    --opl-cta-bg: var(--opl-cta-bg-dark);
    --opl-cta-fg: var(--opl-cta-fg-dark);
    --opl-cta-hover: var(--opl-cta-hover-dark);
    --opl-ok: var(--opl-ok-dark);
    --opl-ok-soft: var(--opl-ok-soft-dark);
    --opl-ok-border: var(--opl-ok-border-dark);
    --opl-warn: var(--opl-warn-dark);
    --opl-warn-soft: var(--opl-warn-soft-dark);
    --opl-warn-border: var(--opl-warn-border-dark);
    --opl-danger: var(--opl-danger-dark);
    --opl-danger-soft: var(--opl-danger-soft-dark);
    --opl-danger-border: var(--opl-danger-border-dark);
    --opl-shadow-card: var(--opl-shadow-card-dark);
    --opl-shadow-popover: var(--opl-shadow-popover-dark);
  }
}

html[data-theme="dark"],
:root:has(> head > meta[name="color-scheme"][content="dark"]) {
  color-scheme: dark;
  --opl-bg-canvas: var(--opl-bg-canvas-dark);
  --opl-bg-app: var(--opl-bg-app-dark);
  --opl-bg-subtle: var(--opl-bg-subtle-dark);
  --opl-bg-surface: var(--opl-bg-surface-dark);
  --opl-bg-inset: var(--opl-bg-inset-dark);
  --opl-bg-topbar: var(--opl-bg-topbar-dark);
  --opl-ink-primary: var(--opl-ink-primary-dark);
  --opl-ink-secondary: var(--opl-ink-secondary-dark);
  --opl-ink-muted: var(--opl-ink-muted-dark);
  --opl-border-subtle: var(--opl-border-subtle-dark);
  --opl-border: var(--opl-border-dark);
  --opl-border-strong: var(--opl-border-strong-dark);
  --opl-accent: var(--opl-accent-dark);
  --opl-accent-fill: var(--opl-accent-fill-dark);
  --opl-accent-hover: var(--opl-accent-hover-dark);
  --opl-accent-soft: var(--opl-accent-soft-dark);
  --opl-accent-border: var(--opl-accent-border-dark);
  --opl-accent-mark: var(--opl-accent-mark-dark);
  --opl-cta-bg: var(--opl-cta-bg-dark);
  --opl-cta-fg: var(--opl-cta-fg-dark);
  --opl-cta-hover: var(--opl-cta-hover-dark);
  --opl-ok: var(--opl-ok-dark);
  --opl-ok-soft: var(--opl-ok-soft-dark);
  --opl-ok-border: var(--opl-ok-border-dark);
  --opl-warn: var(--opl-warn-dark);
  --opl-warn-soft: var(--opl-warn-soft-dark);
  --opl-warn-border: var(--opl-warn-border-dark);
  --opl-danger: var(--opl-danger-dark);
  --opl-danger-soft: var(--opl-danger-soft-dark);
  --opl-danger-border: var(--opl-danger-border-dark);
  --opl-shadow-card: var(--opl-shadow-card-dark);
  --opl-shadow-popover: var(--opl-shadow-popover-dark);
}

html[data-theme="light"] {
  color-scheme: light;
}

*,
*::before,
*::after {
  box-sizing: border-box;
}

html {
  scroll-behavior: smooth;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
  -webkit-text-size-adjust: 100%;
}

body {
  margin: 0;
  font-family: var(--opl-font-sans);
  font-size: 0.9375rem;
  line-height: 1.55;
  color: var(--opl-ink-primary);
  background: var(--opl-bg-canvas);
  accent-color: var(--opl-accent);
  caret-color: var(--opl-accent);
}

::selection {
  background: var(--opl-accent-soft);
  color: var(--opl-ink-primary);
}

a {
  color: inherit;
  text-decoration: none;
}

code {
  font-family: var(--opl-font-mono);
}

.tabular {
  font-variant-numeric: tabular-nums;
}

:where(a, button, input, select, textarea, summary):focus-visible {
  outline: 2px solid var(--opl-accent);
  outline-offset: 2px;
}

/* ---------- Page Shells ---------- */
.eval-page--portal {
  display: grid;
  min-height: 100dvh;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: auto 1fr auto;
  background:
    radial-gradient(960px 380px at 50% -40px, var(--opl-accent-soft), transparent 72%),
    var(--opl-bg-canvas);
}

.eval-page--workbench {
  display: grid;
  min-height: 100dvh;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: auto 1fr;
  background: var(--opl-bg-app);
}

/* ---------- Brand Lockup, 9-Dot Switcher & Theme Toggle ---------- */
.opl-brand-anchor {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  flex-shrink: 0;
}

.opl-brand-lockup {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  padding: 4px 6px 4px 4px;
  border-radius: var(--opl-r-sm);
  color: var(--opl-ink-primary);
  min-width: 0;
  transition: background-color 140ms var(--opl-ease);
}

.opl-brand-lockup:hover {
  background: var(--opl-bg-subtle);
}

.opl-brand-icon {
  width: 26px;
  height: 26px;
  border-radius: 6.5px;
  display: block;
  flex-shrink: 0;
}

.opl-brand-icon--sm {
  width: 22px;
  height: 22px;
  border-radius: 5.5px;
}

.opl-brand-icon--dark {
  display: none;
}

@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]):not(:has(> head > meta[name="color-scheme"][content="light"])) .opl-brand-icon--light {
    display: none;
  }
  :root:not([data-theme="light"]):not(:has(> head > meta[name="color-scheme"][content="light"])) .opl-brand-icon--dark {
    display: block;
  }
}

html[data-theme="dark"] .opl-brand-icon--light,
:root:has(> head > meta[name="color-scheme"][content="dark"]) .opl-brand-icon--light {
  display: none;
}

html[data-theme="dark"] .opl-brand-icon--dark,
:root:has(> head > meta[name="color-scheme"][content="dark"]) .opl-brand-icon--dark {
  display: block;
}

.opl-brand-wordmark {
  display: inline-flex;
  align-items: baseline;
  gap: 7px;
  white-space: nowrap;
  line-height: 1.2;
}

.opl-brand-parent {
  font-size: 0.9375rem;
  font-weight: 650;
  letter-spacing: -0.018em;
  color: var(--opl-ink-primary);
}

.opl-brand-sep {
  font-size: 0.875rem;
  font-weight: 400;
  color: var(--opl-ink-muted);
  opacity: 0.65;
  user-select: none;
}

.opl-brand-product {
  font-size: 0.9375rem;
  font-weight: 560;
  letter-spacing: -0.012em;
  color: var(--opl-ink-secondary);
}

.opl-switcher {
  position: relative;
  display: inline-flex;
  flex-shrink: 0;
}

.opl-switcher__btn {
  width: 32px;
  height: 32px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: var(--opl-r-sm);
  background: transparent;
  color: var(--opl-ink-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color 140ms var(--opl-ease), color 140ms var(--opl-ease), border-color 140ms var(--opl-ease);
}

.opl-switcher__btn:hover,
.opl-switcher__btn[aria-expanded="true"] {
  background: var(--opl-bg-inset);
  border-color: var(--opl-border-strong);
  color: var(--opl-ink-primary);
}

.opl-switcher__panel {
  position: absolute;
  top: calc(100% + 10px);
  left: 0;
  z-index: 120;
  width: min(312px, calc(100vw - 28px));
  border: 1px solid var(--opl-border-strong);
  border-radius: 14px;
  background: var(--opl-bg-surface);
  box-shadow: 0 22px 48px -12px rgba(17, 17, 17, 0.22), 0 4px 14px -4px rgba(17, 17, 17, 0.1);
  padding: 10px;
  display: grid;
  gap: 8px;
  transform-origin: top left;
  animation: opl-switcher-in 150ms var(--opl-ease) both;
}

.opl-switcher__panel[hidden] {
  display: none !important;
}

@keyframes opl-switcher-in {
  from {
    opacity: 0;
    transform: translateY(-4px) scale(0.98);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.opl-switcher__caption {
  padding: 2px 6px 0;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.015em;
  color: var(--opl-ink-muted);
}

.opl-switcher__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 5px;
}

.opl-switcher__item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
  border: 1px solid transparent;
  border-radius: 10px;
  color: var(--opl-ink-primary);
  min-width: 0;
  transition: background-color 130ms var(--opl-ease), border-color 130ms var(--opl-ease);
}

.opl-switcher__item:hover {
  background: var(--opl-bg-subtle);
}

.opl-switcher__glyph {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  border: 1px solid var(--opl-border);
  background: var(--opl-bg-subtle);
  color: var(--opl-ink-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.opl-switcher__copy {
  display: grid;
  min-width: 0;
  gap: 1px;
}

.opl-switcher__name {
  font-size: 0.84rem;
  font-weight: 640;
  letter-spacing: -0.01em;
  color: var(--opl-ink-primary);
  line-height: 1.25;
}

.opl-switcher__desc {
  font-size: 0.72rem;
  color: var(--opl-ink-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.25;
}

.opl-switcher__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 8px;
  border-top: 1px solid var(--opl-border-subtle);
  padding: 7px 4px 2px;
  font-size: 0.75rem;
}

.opl-switcher__foot-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 7px;
  border-radius: 6px;
  color: var(--opl-ink-secondary);
  font-weight: 540;
  transition: background-color 130ms var(--opl-ease), color 130ms var(--opl-ease);
}

.opl-switcher__foot-link:hover {
  background: var(--opl-bg-subtle);
  color: var(--opl-ink-primary);
}

.opl-switcher__status-dot {
  width: 6.5px;
  height: 6.5px;
  border-radius: 50%;
  background: var(--opl-ok);
  flex-shrink: 0;
}

.opl-theme-btn {
  width: 32px;
  height: 32px;
  padding: 0;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-sm);
  background: var(--opl-bg-surface);
  color: var(--opl-ink-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: background-color 140ms var(--opl-ease), color 140ms var(--opl-ease), border-color 140ms var(--opl-ease);
}

.opl-theme-btn:hover {
  background: var(--opl-bg-subtle);
  color: var(--opl-ink-primary);
  border-color: var(--opl-border-strong);
}

.opl-theme-icon-sun {
  display: none;
}

.opl-theme-icon-moon {
  display: block;
}

@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]):not(:has(> head > meta[name="color-scheme"][content="light"])) .opl-theme-icon-sun {
    display: block;
  }
  :root:not([data-theme="light"]):not(:has(> head > meta[name="color-scheme"][content="light"])) .opl-theme-icon-moon {
    display: none;
  }
}

html[data-theme="dark"] .opl-theme-icon-sun,
:root:has(> head > meta[name="color-scheme"][content="dark"]) .opl-theme-icon-sun {
  display: block;
}

html[data-theme="dark"] .opl-theme-icon-moon,
:root:has(> head > meta[name="color-scheme"][content="dark"]) .opl-theme-icon-moon {
  display: none;
}

/* ---------- Public Portal 56px Topbar ---------- */
.eval-nav-wrap {
  position: sticky;
  top: 0;
  z-index: 40;
  border-bottom: 1px solid var(--opl-border-subtle);
  background: var(--opl-bg-topbar);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
}

.eval-nav {
  display: flex;
  width: min(1080px, calc(100% - 48px));
  height: var(--opl-topbar-public-h);
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin: 0 auto;
}

.eval-nav__actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.eval-nav__link {
  padding: 5px 8px;
  border-radius: 6px;
  color: var(--opl-ink-secondary);
  font-size: 0.84375rem;
  font-weight: 520;
  white-space: nowrap;
  transition: color 140ms var(--opl-ease), background-color 140ms var(--opl-ease);
}

.eval-nav__link:hover {
  color: var(--opl-ink-primary);
  background: var(--opl-bg-subtle);
}

/* ---------- Workbench 48px Topbar ---------- */
.eval-wb-topbar {
  position: sticky;
  top: 0;
  z-index: 40;
  min-height: var(--opl-topbar-workbench-h);
  padding: 6px 16px;
  border-bottom: 1px solid var(--opl-border);
  background: var(--opl-bg-topbar);
  backdrop-filter: saturate(180%) blur(16px);
  -webkit-backdrop-filter: saturate(180%) blur(16px);
}

.wb-hairline-progress {
  position: absolute;
  inset-inline: 0;
  inset-block-end: -1px;
  height: 2px;
  background: transparent;
  pointer-events: none;
  overflow: hidden;
}

.wb-hairline-progress__fill {
  height: 100%;
  width: 0%;
  background: linear-gradient(90deg, var(--opl-accent), var(--opl-accent-fill));
  transition: width 240ms var(--opl-ease);
}

.eval-page--workbench[data-focus-mode="1"] .wb-overview-card {
  display: none;
}

.eval-page--workbench[data-focus-mode="1"] .wb-container--wide {
  width: min(1460px, calc(100% - 24px));
  padding-top: 14px;
}

#focus-mode-btn[aria-pressed="true"] {
  border-color: var(--opl-accent-border);
  background: var(--opl-accent-soft);
  color: var(--opl-accent);
}

.eval-wb-topbar__inner {
  display: flex;
  max-width: 1120px;
  min-height: 36px;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 0 auto;
}

.eval-wb-brand {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.eval-wb-title {
  font-size: 0.9rem;
  font-weight: 650;
  letter-spacing: -0.014em;
  color: var(--opl-ink-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.eval-wb-meta {
  font-size: 0.8125rem;
  color: var(--opl-ink-muted);
  white-space: nowrap;
}

.eval-wb-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

/* ---------- Buttons ---------- */
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 38px;
  padding: 0 16px;
  border-radius: var(--opl-r-sm);
  border: 1px solid transparent;
  font-family: inherit;
  font-size: 0.875rem;
  font-weight: 560;
  white-space: nowrap;
  cursor: pointer;
  text-decoration: none;
  transition: background-color 140ms var(--opl-ease), border-color 140ms var(--opl-ease), color 140ms var(--opl-ease);
}

.btn--sm {
  min-height: 32px;
  height: 32px;
  padding: 0 12px;
  font-size: 0.8125rem;
}

.btn--lg {
  min-height: 44px;
  padding: 0 22px;
  font-size: 0.9375rem;
}

.btn--cta {
  border-color: var(--opl-cta-bg);
  background: var(--opl-cta-bg);
  color: var(--opl-cta-fg);
}

.btn--cta:hover:not(:disabled) {
  border-color: var(--opl-cta-hover);
  background: var(--opl-cta-hover);
}

.btn--accent {
  background: var(--opl-accent-fill);
  color: #ffffff;
}

.btn--accent:hover:not(:disabled) {
  background: var(--opl-accent-hover);
}

.btn--outline,
.btn-secondary {
  border-color: var(--opl-border-strong);
  background: var(--opl-bg-surface);
  color: var(--opl-ink-primary);
}

.btn--outline:hover:not(:disabled),
.btn-secondary:hover:not(:disabled) {
  background: var(--opl-bg-subtle);
}

.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* ---------- Portal Main, Hero, Project Cards & Pillars ---------- */
.eval-main {
  display: grid;
  width: min(1080px, calc(100% - 48px));
  min-width: 0;
  align-content: start;
  gap: 56px;
  margin: 0 auto;
  padding: 64px 0 80px;
}

.eval-hero {
  display: grid;
  min-width: 0;
  justify-items: center;
  gap: 16px;
  max-width: 680px;
  margin: 0 auto;
  text-align: center;
}

.eval-hero__title {
  margin: 0;
  color: var(--opl-ink-primary);
  font-size: clamp(2rem, 4.1vw, 3rem);
  font-weight: 700;
  letter-spacing: -0.032em;
  line-height: 1.15;
  text-wrap: balance;
}

.eval-hero__lede {
  margin: 0;
  max-width: 600px;
  color: var(--opl-ink-secondary);
  font-size: 1.03125rem;
  line-height: 1.65;
  text-wrap: pretty;
}

.eval-section {
  display: grid;
  min-width: 0;
  gap: 16px;
}

.section-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px 16px;
}

.section-head h2 {
  margin: 0;
  color: var(--opl-ink-primary);
  font-size: 1.0625rem;
  font-weight: 660;
  letter-spacing: -0.02em;
}

.section-head__note {
  margin: 0;
  color: var(--opl-ink-muted);
  font-size: 0.8125rem;
}

.projects-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.project-card {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 16px;
  padding: 26px;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-lg);
  background: var(--opl-bg-surface);
  transition: border-color 160ms var(--opl-ease), background-color 160ms var(--opl-ease);
}

@supports (grid-template-rows: subgrid) {
  .projects-grid > .project-card:not(.project-card--solo) {
    display: grid;
    grid-row: span 2;
    grid-template-rows: subgrid;
    row-gap: 16px;
  }
}

.project-card:hover {
  border-color: var(--opl-border-strong);
}

.project-card--featured {
  background:
    linear-gradient(180deg, var(--opl-accent-soft) 0%, transparent 110px),
    var(--opl-bg-surface);
}

.project-card--solo {
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 28px 30px;
}

.project-card__lead {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  gap: 16px;
}

.project-card__body {
  display: grid;
  min-width: 0;
  gap: 6px;
}

.project-card__title {
  margin: 0;
  color: var(--opl-ink-primary);
  font-size: 1.0625rem;
  font-weight: 660;
  letter-spacing: -0.018em;
  line-height: 1.38;
}

.project-card__meta {
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 12px;
  color: var(--opl-ink-muted);
  font-size: 0.84375rem;
  line-height: 1.5;
  font-variant-numeric: tabular-nums;
}

.project-card__meta code {
  color: var(--opl-ink-secondary);
  font-size: 0.8125rem;
}

.meta-item {
  white-space: nowrap;
}

.project-card__foot {
  margin-top: auto;
  padding-top: 16px;
  border-top: 1px solid var(--opl-border-subtle);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.project-card--solo .project-card__action {
  flex-shrink: 0;
}

.empty-card {
  padding: 36px 24px;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-lg);
  background: var(--opl-bg-surface);
  text-align: center;
}

.empty-card h3 {
  margin: 0 0 8px;
  font-size: 1rem;
  font-weight: 640;
  color: var(--opl-ink-primary);
}

.empty-card p {
  margin: 0 auto;
  max-width: 520px;
  color: var(--opl-ink-muted);
  font-size: 0.875rem;
  line-height: 1.6;
}

.eval-glyph {
  width: 36px;
  height: 36px;
  border-radius: 9px;
  border: 1px solid var(--opl-border);
  background: var(--opl-bg-subtle);
  color: var(--opl-ink-primary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.eval-glyph--lg {
  width: 42px;
  height: 42px;
  border-radius: 11px;
}

.eval-glyph--accent {
  border-color: var(--opl-accent-border);
  background: var(--opl-accent-soft);
  color: var(--opl-accent);
}

.pillars-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.pillar-card {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 12px;
  padding: 24px;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-lg);
  background: var(--opl-bg-surface);
}

@supports (grid-template-rows: subgrid) {
  .pillars-grid > .pillar-card {
    display: grid;
    grid-row: span 2;
    grid-template-rows: subgrid;
    row-gap: 12px;
  }
}

.pillar-card__head {
  display: flex;
  align-items: center;
  gap: 11px;
}

.pillar-card h3 {
  margin: 0;
  font-size: 0.96875rem;
  font-weight: 650;
  letter-spacing: -0.015em;
  color: var(--opl-ink-primary);
}

.pillar-card p {
  margin: 0;
  color: var(--opl-ink-secondary);
  font-size: 0.875rem;
  line-height: 1.6;
}

/* ---------- Footer ---------- */
.eval-footer {
  border-top: 1px solid var(--opl-border-subtle);
  background: var(--opl-bg-canvas);
}

.eval-footer__inner {
  display: flex;
  width: min(1080px, calc(100% - 48px));
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 20px;
  margin: 0 auto;
  padding: 20px 0;
  color: var(--opl-ink-muted);
  font-size: 0.8125rem;
}

.eval-footer__brand {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.eval-footer__inner strong {
  color: var(--opl-ink-primary);
  font-weight: 640;
}

.eval-footer__links {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}

.eval-footer__links a {
  transition: color 140ms var(--opl-ease);
}

.eval-footer__links a:hover {
  color: var(--opl-ink-primary);
}

/* ---------- Auth Card (Login) ---------- */
.auth-wrap {
  display: grid;
  align-content: center;
  justify-items: center;
  padding: 40px 16px 64px;
}

.auth-card {
  width: min(480px, 100%);
  padding: 32px 30px;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-lg);
  background: var(--opl-bg-surface);
  box-shadow: var(--opl-shadow-card);
}

.auth-card p {
  text-wrap: pretty;
}

.auth-card__head {
  display: grid;
  justify-items: start;
  gap: 12px;
  margin-bottom: 18px;
}

.auth-card h1 {
  margin: 0;
  font-size: 1.375rem;
  font-weight: 700;
  letter-spacing: -0.025em;
  line-height: 1.3;
  color: var(--opl-ink-primary);
}

.field-label {
  display: block;
  margin-bottom: 6px;
  font-size: 0.84375rem;
  font-weight: 600;
  color: var(--opl-ink-primary);
}

/* ---------- Workbench Workspace & Cards ---------- */
.wb-container {
  width: min(1080px, calc(100% - 32px));
  margin: 0 auto;
  padding: 24px 0 64px;
}

.wb-container--wide {
  width: min(1320px, calc(100% - 32px));
}

.wb-split {
  display: grid;
  grid-template-columns: minmax(0, 1.12fr) minmax(430px, 0.88fr);
  gap: 18px;
  align-items: start;
}

.wb-case-pane {
  min-width: 0;
}

.wb-rubric-pane {
  min-width: 0;
  position: sticky;
  top: 64px;
  max-height: calc(100dvh - 80px);
  display: flex;
  flex-direction: column;
  padding: 0;
  overflow: hidden;
}

.wb-rubric-body {
  padding: 20px 22px 16px;
  overflow-y: auto;
  flex: 1 1 auto;
  min-height: 0;
}

.wb-rubric-footer {
  flex: 0 0 auto;
  padding: 12px 22px 16px;
  border-top: 1px solid var(--opl-border);
  background: var(--opl-bg-surface);
  border-bottom-left-radius: var(--opl-r-lg);
  border-bottom-right-radius: var(--opl-r-lg);
}

.wb-rubric-pane .form-actions {
  margin: 0;
  padding: 0;
  border-top: none;
}

.wb-rubric-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 8px;
  min-height: 20px;
}

.draft-save-stamp {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.78125rem;
  color: var(--opl-ink-muted);
  font-variant-numeric: tabular-nums;
}

.draft-save-stamp::before {
  content: "";
  width: 6px;
  height: 6px;
  border-radius: 999px;
  background: var(--opl-ok);
  opacity: 0.8;
}

.wb-rubric-pane .status-msg {
  margin-top: 0;
}

.q-group-head {
  margin: 16px 0 6px;
  padding-top: 12px;
  border-top: 1px solid var(--opl-border);
  font-size: 0.8125rem;
  font-weight: 700;
  color: var(--opl-accent);
  letter-spacing: 0.01em;
}

.q-group-head:first-child {
  margin-top: 4px;
  padding-top: 0;
  border-top: none;
}

.q-block.is-kb-focus {
  border-radius: 10px;
  box-shadow: inset 0 0 0 1.5px var(--opl-accent-border);
  background: var(--opl-accent-soft);
  padding: 12px 12px;
  margin: 6px -12px;
}

.per-arm-row.is-kb-focus,
.per-arm-sub.is-kb-focus {
  border-radius: 10px;
  box-shadow: 0 0 0 2px var(--opl-accent);
  background: var(--opl-accent-soft);
  padding: 6px 8px;
  margin: -6px -8px;
}

.kb-hint-text {
  display: inline;
}

.likert-wrap {
  margin-top: 10px;
}

.likert-bar {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
  gap: 6px;
}

.likert-cell {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 42px;
  border: 1px solid var(--opl-border-strong);
  border-radius: 8px;
  background: var(--opl-bg-surface);
  color: var(--opl-ink-primary);
  font-size: 0.9375rem;
  font-weight: 620;
  font-variant-numeric: tabular-nums;
  cursor: pointer;
  transition: background-color 130ms var(--opl-ease), border-color 130ms var(--opl-ease), color 130ms var(--opl-ease);
}

.likert-cell:hover {
  background: var(--opl-bg-subtle);
  border-color: var(--opl-accent);
}

.likert-cell input[type="radio"] {
  position: absolute;
  inset: 0;
  opacity: 0;
  margin: 0;
  cursor: pointer;
}

.likert-cell:has(input:checked) {
  background: var(--opl-accent-fill);
  border-color: var(--opl-accent-fill);
  color: #ffffff;
}

.likert-cell:has(input:focus-visible) {
  outline: 2px solid var(--opl-accent);
  outline-offset: 2px;
}

.likert-anchors {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px 12px;
  margin-top: 6px;
  font-size: 0.78125rem;
  color: var(--opl-ink-muted);
}

.per-arm-matrix {
  display: grid;
  gap: 10px;
  margin-top: 10px;
}

.per-arm-row {
  display: grid;
  grid-template-columns: 92px minmax(0, 1fr);
  gap: 10px;
  align-items: center;
}

.per-arm-label {
  font-size: 0.84375rem;
  font-weight: 640;
  color: var(--opl-accent);
  white-space: nowrap;
}

.per-arm-sub {
  margin-top: 10px;
  padding: 12px 14px;
  border: 1px solid var(--opl-border);
  border-radius: 10px;
  background: var(--opl-bg-subtle);
}

.per-arm-sub__title {
  font-size: 0.8125rem;
  font-weight: 650;
  color: var(--opl-accent);
  margin-bottom: 6px;
}

.kb-help-dlg {
  border: 1px solid var(--opl-border-strong);
  border-radius: 14px;
  padding: 20px 24px;
  max-width: min(440px, 92vw);
  background: var(--opl-bg-surface);
  color: var(--opl-ink-primary);
  box-shadow: var(--opl-shadow-popover);
}

.kb-help-dlg::backdrop {
  background: rgba(12, 13, 16, 0.55);
  backdrop-filter: blur(2px);
}

.kb-list {
  display: grid;
  gap: 10px;
  margin: 14px 0 18px;
  font-size: 0.875rem;
}

.kb-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
}

.kbd {
  display: inline-block;
  padding: 2px 7px;
  border: 1px solid var(--opl-border-strong);
  border-radius: 6px;
  background: var(--opl-bg-subtle);
  font-family: var(--opl-font-mono);
  font-size: 0.78125rem;
  color: var(--opl-ink-primary);
}

.qc-summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}

.qc-pill {
  padding: 12px 14px;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-md);
  background: var(--opl-bg-subtle);
  font-size: 0.84375rem;
  font-variant-numeric: tabular-nums;
}

.qc-pill--warn {
  background: var(--opl-warn-soft);
  border-color: var(--opl-warn-border);
  color: var(--opl-warn);
}

.analytics-section-title {
  margin: 18px 0 8px;
  font-size: 0.9375rem;
  font-weight: 660;
  color: var(--opl-ink-primary);
}

.analytics-dim-head {
  margin: 14px 0 6px;
  font-size: 0.875rem;
  font-weight: 640;
  color: var(--opl-ink-secondary);
}

@media (max-width: 1079px) {
  .kb-hint-text {
    display: none;
  }
  .wb-split {
    grid-template-columns: 1fr;
  }
  .wb-rubric-pane {
    position: static;
    max-height: none;
    overflow: visible;
  }
  .wb-rubric-body {
    overflow: visible;
    padding: 20px 20px 14px;
  }
  .wb-rubric-footer {
    padding: 12px 20px 18px;
  }
  .wb-rubric-pane .form-actions {
    margin: 0;
    padding: 0;
    border-top: none;
  }
  .qc-summary-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 520px) {
  .per-arm-row {
    grid-template-columns: 1fr;
    gap: 6px;
  }
}

.card {
  background: var(--opl-bg-surface);
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-lg);
  padding: 22px 24px;
  margin-bottom: 16px;
}

.card h1 {
  margin: 0 0 8px;
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.card h2 {
  margin: 0 0 10px;
  font-size: 1.0625rem;
  font-weight: 660;
  letter-spacing: -0.016em;
  color: var(--opl-ink-primary);
}

.card h3 {
  margin: 0 0 8px;
  font-size: 0.96875rem;
  font-weight: 640;
}

.muted {
  color: var(--opl-ink-muted);
  font-size: 0.875rem;
  line-height: 1.55;
}

.progress-row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px 16px;
  margin-bottom: 10px;
}

.progress-summary {
  font-size: 0.9375rem;
  font-weight: 650;
  color: var(--opl-ink-primary);
  font-variant-numeric: tabular-nums;
}

.progress-track {
  width: 100%;
  height: 6px;
  border-radius: var(--opl-r-pill);
  background: var(--opl-border-strong);
  overflow: hidden;
  margin-bottom: 14px;
}

.progress-fill {
  height: 100%;
  border-radius: var(--opl-r-pill);
  background: var(--opl-accent-fill);
  transition: width 220ms var(--opl-ease);
}

.case-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.pill {
  min-height: 34px;
  padding: 0 12px;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-sm);
  background: var(--opl-bg-surface);
  color: var(--opl-ink-secondary);
  font-family: var(--opl-font-mono);
  font-size: 0.8125rem;
  font-weight: 550;
  cursor: pointer;
  transition: background-color 130ms var(--opl-ease), border-color 130ms var(--opl-ease), color 130ms var(--opl-ease);
}

.pill:hover {
  background: var(--opl-bg-subtle);
  border-color: var(--opl-border-strong);
  color: var(--opl-ink-primary);
}

.pill.done {
  border-color: var(--opl-ok-border);
  background: var(--opl-ok-soft);
  color: var(--opl-ok);
}

.pill.active {
  border-color: var(--opl-cta-bg);
  background: var(--opl-cta-bg);
  color: var(--opl-cta-fg);
}

.case-prompt-box {
  background: var(--opl-bg-subtle);
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-md);
  padding: 16px 18px;
  margin-top: 10px;
}

.case-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px 16px;
}

.case-status {
  font-size: 0.8125rem;
  font-weight: 560;
  color: var(--opl-ok);
}

.arms-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 14px;
  margin-top: 16px;
}

.arm-box {
  background: var(--opl-bg-surface);
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-md);
  padding: 16px 18px;
}

.arm-header {
  font-size: 0.9rem;
  font-weight: 660;
  color: var(--opl-accent);
  margin-bottom: 10px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--opl-border-subtle);
}

/* ---------- Safe Markdown Rendering ---------- */
.md-body {
  word-break: break-word;
  font-size: 0.9375rem;
  line-height: 1.65;
  color: var(--opl-ink-primary);
}
.md-body > :first-child { margin-top: 0; }
.md-body > :last-child { margin-bottom: 0; }
.md-body p { margin: 0 0 10px; }
.md-body h3, .md-body h4, .md-body h5, .md-body h6 {
  margin: 14px 0 6px;
  font-weight: 650;
  color: var(--opl-ink-primary);
}
.md-body ul, .md-body ol { margin: 6px 0 10px; padding-left: 22px; }
.md-body li { margin: 3px 0; }
.md-body blockquote {
  margin: 10px 0;
  padding: 8px 14px;
  background: var(--opl-accent-soft);
  border: 1px solid var(--opl-accent-border);
  border-radius: var(--opl-r-sm);
  color: var(--opl-ink-secondary);
}
.md-body pre {
  margin: 10px 0;
  padding: 12px 14px;
  background: #0c0d10;
  color: #f3f4f6;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: var(--opl-r-sm);
  overflow-x: auto;
  font-size: 0.84375rem;
  line-height: 1.55;
}
.md-body code {
  font-family: var(--opl-font-mono);
  font-size: 0.86em;
  background: var(--opl-bg-inset);
  padding: 1.5px 5px;
  border-radius: 5px;
}
.md-body pre code { background: none; padding: 0; color: inherit; }
.md-body hr { border: none; border-top: 1px solid var(--opl-border); margin: 14px 0; }
.md-body a { color: var(--opl-accent); text-decoration: underline; text-underline-offset: 2px; }
.md-table-wrap {
  overflow: auto;
  max-inline-size: 100%;
  max-block-size: min(460px, 70vh);
  margin: 10px 0;
  border-radius: var(--opl-r-sm);
}
.md-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 0.875rem;
  background: var(--opl-bg-surface);
  font-variant-numeric: tabular-nums;
}
.md-table th, .md-table td {
  border-right: 1px solid var(--opl-border);
  border-bottom: 1px solid var(--opl-border);
  padding: 8px 10px;
}
.md-table tr > :first-child { border-left: 1px solid var(--opl-border); }
.md-table thead tr:first-child > th { border-top: 1px solid var(--opl-border); }
.md-table thead {
  position: sticky;
  inset-block-start: 0;
  z-index: 1;
}
.md-table thead th {
  background: var(--opl-bg-subtle);
  font-weight: 620;
}

/* ---------- Wave 2: Zero-Code Modules (Dialogue, Reference, Option Matrix, Conditions) ---------- */
.case-meta-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 9px;
  border-radius: var(--opl-r-pill);
  border: 1px solid var(--opl-border);
  background: var(--opl-bg-subtle);
  color: var(--opl-ink-secondary);
  font-size: 0.78125rem;
  line-height: 1.4;
}
.meta-chip strong {
  color: var(--opl-ink-muted);
  font-weight: 560;
}

.dialogue-thread {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 10px;
}
.dialogue-turn {
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-md);
  padding: 10px 14px;
  background: var(--opl-bg-surface);
}
.dialogue-turn--patient,
.dialogue-turn--user {
  background: var(--opl-bg-subtle);
  margin-right: 12px;
}
.dialogue-turn--assistant,
.dialogue-turn--doctor {
  background: var(--opl-accent-soft);
  border-color: var(--opl-accent-border);
  margin-left: 12px;
}
.dialogue-turn--system {
  background: var(--opl-bg-inset);
  font-size: 0.875rem;
}
.dialogue-role {
  display: inline-block;
  font-size: 0.75rem;
  font-weight: 660;
  color: var(--opl-accent);
  margin-bottom: 4px;
  letter-spacing: 0.01em;
}
.dialogue-turn--patient .dialogue-role,
.dialogue-turn--user .dialogue-role {
  color: var(--opl-ink-secondary);
}

.ref-disclosure {
  margin-top: 12px;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-md);
  background: var(--opl-bg-subtle);
  overflow: hidden;
}
.ref-disclosure > summary {
  cursor: pointer;
  padding: 10px 14px;
  font-size: 0.875rem;
  font-weight: 640;
  color: var(--opl-ink-secondary);
  user-select: none;
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.ref-disclosure > summary::-webkit-details-marker { display: none; }
.ref-disclosure > summary::after {
  content: "展开";
  font-size: 0.75rem;
  font-weight: 560;
  color: var(--opl-accent);
}
.ref-disclosure[open] > summary::after { content: "收起"; }
.ref-disclosure[open] > summary {
  border-bottom: 1px solid var(--opl-border-subtle);
}
.ref-disclosure__body {
  padding: 12px 14px;
  background: var(--opl-bg-surface);
}

.opt-matrix-wrap {
  margin-top: 10px;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-md);
  overflow-x: auto;
  max-inline-size: 100%;
  container-type: inline-size;
  background: var(--opl-bg-surface);
}
.opt-matrix-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 0.84375rem;
}
.opt-matrix-table thead {
  position: sticky;
  inset-block-start: 0;
  z-index: 1;
}
.opt-matrix-table thead th {
  padding: 9px 6px;
  background: var(--opl-bg-subtle);
  border-bottom: 1px solid var(--opl-border);
  font-size: 0.78125rem;
  font-weight: 640;
  color: var(--opl-ink-secondary);
  text-align: center;
  white-space: nowrap;
}
.opt-matrix-table thead th:first-child {
  text-align: left;
  padding-left: 12px;
  min-width: 104px;
}
.opt-matrix-table tbody th,
.opt-matrix-table tbody td {
  padding: 7px 4px;
  border-bottom: 1px solid var(--opl-border-subtle);
  vertical-align: middle;
}
.opt-matrix-table tbody tr:last-child th,
.opt-matrix-table tbody tr:last-child td {
  border-bottom: none;
}
.opt-matrix-table tbody th {
  position: sticky;
  inset-inline-start: 0;
  background: var(--opl-bg-surface);
  text-align: left;
  font-weight: 600;
  color: var(--opl-ink-primary);
  padding-left: 12px;
  padding-right: 8px;
}
.opt-matrix-table tbody td {
  text-align: center;
}
.opt-matrix-cell {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 34px;
  min-height: 34px;
  padding: 4px 6px;
  border-radius: 8px;
  cursor: pointer;
  transition: background-color 120ms var(--opl-ease);
}
.opt-matrix-cell:hover {
  background: var(--opl-bg-subtle);
}
.opt-matrix-cell:has(input:checked) {
  background: var(--opl-accent-soft);
}
.opt-matrix-cell input[type="radio"] {
  margin: 0;
  width: 16px;
  height: 16px;
  accent-color: var(--opl-accent-fill);
  cursor: pointer;
}
.opt-matrix-mobile-lbl {
  display: none;
  font-size: 0.78125rem;
  margin-left: 6px;
  color: var(--opl-ink-secondary);
}
.opt-matrix-table tr.is-kb-focus > th,
.opt-matrix-table tr.is-kb-focus > td {
  background: var(--opl-accent-soft);
}

@container (width < 390px) {
  .opt-matrix-table,
  .opt-matrix-table thead,
  .opt-matrix-table tbody,
  .opt-matrix-table tr,
  .opt-matrix-table th,
  .opt-matrix-table td {
    display: block;
  }
  .opt-matrix-table thead {
    display: none;
  }
  .opt-matrix-table tbody tr {
    padding: 10px 12px;
    border-bottom: 1px solid var(--opl-border);
  }
  .opt-matrix-table tbody tr:last-child {
    border-bottom: none;
  }
  .opt-matrix-table tbody th {
    position: static;
    padding: 0 0 8px;
    border-bottom: none;
    background: transparent;
  }
  .opt-matrix-table tbody td {
    display: inline-block;
    padding: 0 6px 6px 0;
    border-bottom: none;
    text-align: left;
  }
  .opt-matrix-cell {
    border: 1px solid var(--opl-border);
    padding: 6px 10px;
    background: var(--opl-bg-surface);
  }
  .opt-matrix-cell:has(input:checked) {
    border-color: var(--opl-accent-fill);
    background: var(--opl-accent-soft);
  }
  .opt-matrix-mobile-lbl {
    display: inline;
  }
}

.per-arm-opt-bar {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
  gap: 6px;
}
.opt-pill {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 36px;
  padding: 4px 8px;
  border: 1px solid var(--opl-border);
  border-radius: 8px;
  background: var(--opl-bg-surface);
  color: var(--opl-ink-secondary);
  font-size: 0.8125rem;
  font-weight: 560;
  cursor: pointer;
  text-align: center;
  line-height: 1.25;
  transition: background-color 120ms var(--opl-ease), border-color 120ms var(--opl-ease), color 120ms var(--opl-ease);
}
.opt-pill input {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
  pointer-events: none;
}
.opt-pill:hover {
  border-color: var(--opl-border-strong);
  background: var(--opl-bg-subtle);
  color: var(--opl-ink-primary);
}
.opt-pill:has(input:checked) {
  border-color: var(--opl-accent-fill);
  background: var(--opl-accent-fill);
  color: #ffffff;
}
.opt-pill:has(input:focus-visible) {
  outline: 2px solid var(--opl-accent-fill);
  outline-offset: 2px;
}

.is-cond-hidden {
  display: none !important;
}
.q-block.is-cond-required {
  border-left: 3px solid var(--opl-warn);
  padding-left: 12px;
}
.cond-req-badge {
  display: inline-flex;
  align-items: center;
  margin-left: 8px;
  padding: 1px 7px;
  border-radius: var(--opl-r-pill);
  font-size: 0.71875rem;
  font-weight: 640;
  background: var(--opl-warn-soft);
  border: 1px solid var(--opl-warn-border);
  color: var(--opl-warn);
  vertical-align: middle;
}

/* ---------- Media Gallery & Lightbox ---------- */
.media-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 10px;
  margin-top: 12px;
}
.media-card {
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-md);
  background: var(--opl-bg-surface);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.media-thumb-btn {
  border: none;
  padding: 0;
  background: #0c0d10;
  cursor: zoom-in;
  display: block;
  width: 100%;
}
.media-thumb {
  display: block;
  width: 100%;
  max-height: 220px;
  object-fit: cover;
}
.media-video {
  display: block;
  width: 100%;
  max-height: 260px;
  background: #000;
}
.media-caption {
  padding: 7px 10px;
  font-size: 0.8125rem;
  color: var(--opl-ink-muted);
  word-break: break-all;
}
.media-placeholder {
  padding: 12px;
  font-size: 0.8125rem;
  color: var(--opl-warn);
  background: var(--opl-warn-soft);
}

.eval-lightbox {
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 14px;
  padding: 0;
  max-width: min(94vw, 1200px);
  max-height: 92vh;
  background: #0c0d10;
  color: #f3f4f6;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.62);
}
.eval-lightbox::backdrop {
  background: rgba(12, 13, 16, 0.8);
  backdrop-filter: blur(4px);
}
.eval-lightbox-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 12px;
  padding: 10px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.12);
}
.eval-lightbox-title {
  font-size: 0.875rem;
  word-break: break-all;
  color: #f3f4f6;
}
.eval-lightbox-tools {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.eval-lightbox-tool,
.eval-lightbox-close {
  border-color: rgba(255, 255, 255, 0.2);
  background: rgba(255, 255, 255, 0.08);
  color: #f3f4f6;
}
.eval-lightbox-tool:hover,
.eval-lightbox-close:hover {
  background: rgba(255, 255, 255, 0.16);
}
.eval-lightbox-tool[aria-pressed="true"] {
  border-color: rgba(110, 168, 254, 0.65);
  background: rgba(59, 130, 246, 0.28);
  color: #ffffff;
}
.eval-lightbox-stage {
  overflow: auto;
  max-width: min(94vw, 1200px);
  max-height: 80vh;
  padding: 8px;
}
.eval-lightbox-img {
  display: block;
  max-width: min(92vw, 1180px);
  max-height: 78vh;
  margin: 0 auto;
  object-fit: contain;
  transition: filter 150ms var(--opl-ease);
}
.eval-lightbox-img.is-zoomed {
  max-width: none;
  max-height: none;
  width: min(184vw, 2200px);
  cursor: zoom-out;
}
.eval-lightbox-img.is-high-contrast {
  filter: contrast(1.38) brightness(1.04);
}
.eval-lightbox-img.is-inverted {
  filter: invert(1);
}
.eval-lightbox-img.is-high-contrast.is-inverted {
  filter: invert(1) contrast(1.38) brightness(1.04);
}

/* ---------- Grading Form & Brand-Consistent Controls ---------- */
.q-block {
  padding: 18px 0;
  border-top: 1px solid var(--opl-border-subtle);
}
.q-block:first-child {
  border-top: none;
  padding-top: 4px;
}
.q-title {
  font-size: 0.9375rem;
  font-weight: 620;
  color: var(--opl-ink-primary);
  margin-bottom: 4px;
}
.req {
  color: var(--opl-danger);
  margin-left: 4px;
}
.opt-list {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 10px;
}
.opt-item {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  padding: 10px 14px;
  min-height: 44px;
  border: 1px solid var(--opl-border);
  border-radius: 10px;
  background: var(--opl-bg-surface);
  color: var(--opl-ink-primary);
  cursor: pointer;
  font-size: 0.9rem;
  transition: border-color 130ms var(--opl-ease), background-color 130ms var(--opl-ease);
}
.opt-item:hover {
  background: var(--opl-bg-subtle);
  border-color: var(--opl-border-strong);
}
.opt-item:has(input:checked) {
  border-color: var(--opl-accent-border);
  background: var(--opl-accent-soft);
  color: var(--opl-ink-primary);
  font-weight: 600;
}
.opt-item:has(input:focus-visible) {
  outline: 2px solid var(--opl-accent);
  outline-offset: 2px;
}
.opt-item input[type="radio"],
.opt-item input[type="checkbox"] {
  accent-color: var(--opl-accent);
  width: 16px;
  height: 16px;
  margin: 0;
  flex-shrink: 0;
}

@supports not (accent-color: #0369a1) {
  .opt-item input[type="radio"],
  .opt-item input[type="checkbox"] {
    position: absolute;
    clip-path: inset(50%);
    overflow: hidden;
    width: 1px;
    height: 1px;
    margin: -1px;
    padding: 0;
    border: 0;
    white-space: nowrap;
  }
  .opt-item > span {
    position: relative;
    padding-left: 24px;
  }
  .opt-item > span::before {
    content: "";
    position: absolute;
    left: 0;
    top: 50%;
    transform: translateY(-50%);
    width: 15px;
    height: 15px;
    border: 1.5px solid var(--opl-border-strong);
    background: var(--opl-bg-surface);
    border-radius: 4px;
  }
  .opt-item input[type="radio"] + span::before {
    border-radius: 50%;
  }
  .opt-item input:checked + span::before {
    background: var(--opl-accent);
    border-color: var(--opl-accent);
  }
  .opt-item input[type="checkbox"]:checked + span::after {
    content: "✓";
    position: absolute;
    left: 3px;
    top: 50%;
    transform: translateY(-52%);
    color: #fff;
    font-size: 0.72rem;
    font-weight: 700;
  }
  .opt-item input[type="radio"]:checked + span::after {
    content: "";
    position: absolute;
    left: 4.5px;
    top: 50%;
    transform: translateY(-50%);
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: #fff;
  }
}

input[type="text"],
input[type="password"],
textarea,
select {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--opl-border-strong);
  border-radius: var(--opl-r-sm);
  font-size: 0.9375rem;
  font-family: inherit;
  color: var(--opl-ink-primary);
  background: var(--opl-bg-surface);
  transition: border-color 130ms var(--opl-ease), box-shadow 130ms var(--opl-ease);
}

input[type="text"]:focus,
input[type="password"]:focus,
textarea:focus,
select:focus {
  border-color: var(--opl-accent);
  outline: none;
  box-shadow: 0 0 0 3px var(--opl-accent-soft);
}

textarea {
  min-height: 96px;
  resize: vertical;
  line-height: 1.55;
}

.form-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--opl-border-subtle);
}

.missing-cases {
  max-width: 240px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-msg {
  margin-top: 12px;
  padding: 10px 14px;
  border-radius: var(--opl-r-sm);
  border: 1px solid transparent;
  font-size: 0.875rem;
  display: none;
}
.status-msg.err {
  display: block;
  background: var(--opl-danger-soft);
  border-color: var(--opl-danger-border);
  color: var(--opl-danger);
}
.status-msg.ok {
  display: block;
  background: var(--opl-ok-soft);
  border-color: var(--opl-ok-border);
  color: var(--opl-ok);
}

.rank-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}

.rank-label {
  min-width: 58px;
  font-size: 0.84375rem;
  font-weight: 600;
  color: var(--opl-ink-secondary);
  font-variant-numeric: tabular-nums;
}

/* ---------- Admin Overview & Table ---------- */
.admin-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 16px;
}

.stat-card {
  padding: 18px 20px;
  border: 1px solid var(--opl-border);
  border-radius: var(--opl-r-md);
  background: var(--opl-bg-surface);
}

@supports (grid-template-rows: subgrid) {
  .admin-stats > .stat-card {
    display: grid;
    grid-row: span 2;
    grid-template-rows: subgrid;
    row-gap: 4px;
  }
}

.analytics-metric-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  font-variant-numeric: tabular-nums;
}

.analytics-bar-wrap {
  flex: 0 1 88px;
  min-width: 56px;
  height: 6px;
  border-radius: 999px;
  background: var(--opl-bg-inset);
  overflow: hidden;
}

.analytics-bar-fill {
  height: 100%;
  border-radius: 999px;
  background: var(--opl-accent-fill);
}

.stat-card__label {
  font-size: 0.8125rem;
  color: var(--opl-ink-muted);
  margin-bottom: 4px;
}

.stat-card__value {
  font-size: 1.5rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--opl-ink-primary);
  font-variant-numeric: tabular-nums;
}

.table-wrap {
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.875rem;
  font-variant-numeric: tabular-nums;
}

th, td {
  text-align: left;
  padding: 11px 10px;
  border-bottom: 1px solid var(--opl-border-subtle);
}

thead th {
  font-size: 0.8125rem;
  font-weight: 620;
  color: var(--opl-ink-muted);
  border-bottom-color: var(--opl-border);
  white-space: nowrap;
}

tbody tr:hover {
  background: var(--opl-bg-subtle);
}

.import-list {
  margin: 12px 0 18px;
  padding-left: 20px;
  display: grid;
  gap: 8px;
  font-size: 0.875rem;
  word-break: break-all;
}

/* ---------- Responsive ---------- */
@media (max-width: 960px) {
  .pillars-grid {
    grid-template-columns: 1fr;
  }
  .projects-grid {
    grid-template-columns: 1fr;
  }
  .project-card--solo {
    flex-direction: column;
    align-items: stretch;
  }
  .project-card--solo .project-card__action .btn {
    width: 100%;
  }
}

@media (max-width: 640px) {
  .eval-nav,
  .eval-main,
  .eval-footer__inner {
    width: calc(100% - 32px);
  }
  .eval-nav__link {
    display: none;
  }
  .eval-hero__lede {
    text-wrap: balance;
  }
  .eval-main {
    gap: 40px;
    padding: 40px 0 56px;
  }
  .project-card,
  .project-card--solo,
  .pillar-card {
    padding: 20px;
  }
  .admin-stats {
    grid-template-columns: 1fr;
  }
  .wb-container {
    width: calc(100% - 24px);
    padding: 16px 0 48px;
  }
  .card {
    padding: 16px;
  }
  .opt-list {
    flex-direction: column;
  }
  .opt-item {
    width: 100%;
  }
  .form-actions .btn--cta {
    flex: 1 1 auto;
  }
  .eval-footer__links {
    gap: 10px 14px;
  }
  .eval-wb-meta {
    display: none;
  }
  .opl-brand-anchor {
    gap: 3px;
  }
  .opl-brand-lockup {
    gap: 7px;
    padding: 4px;
  }
  .opl-brand-icon {
    width: 24px;
    height: 24px;
  }
  .opl-brand-wordmark {
    gap: 5px;
  }
  .opl-brand-parent,
  .opl-brand-product {
    font-size: 0.875rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  html {
    scroll-behavior: auto;
  }
  .opl-switcher__panel {
    animation: none;
  }
  .btn,
  .opl-brand-lockup,
  .opl-switcher__btn,
  .opl-switcher__item,
  .opl-switcher__foot-link,
  .opl-theme-btn,
  .eval-nav__link,
  .eval-footer__links a,
  .project-card,
  .pill,
  .likert-cell,
  .progress-fill,
  .wb-hairline-progress__fill,
  .eval-lightbox-img,
  .opt-item,
  input[type="text"],
  input[type="password"],
  textarea,
  select {
    transition: none;
  }
}
""".strip()

CHROME_JS = """
(function () {
  "use strict";
  var cfg = window.__EVAL_THEME_CFG || { cookieName: "", cookieDomain: "" };
  var STORAGE_KEY = "opl-theme";
  var meta = document.querySelector('meta[name="color-scheme"]');
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function writeCookie(val) {
    if (!cfg.cookieName) return;
    try {
      var domPart = cfg.cookieDomain ? "; Domain=" + cfg.cookieDomain : "";
      var secPart = (cfg.cookieDomain || location.protocol === "https:") ? "; Secure" : "";
      document.cookie = cfg.cookieName + "=" + val + domPart + "; Path=/; Max-Age=31536000; SameSite=Lax" + secPart;
    } catch (_) {}
  }

  function readCookie() {
    if (!cfg.cookieName) return null;
    try {
      var re = new RegExp("(?:^|;\\s*)" + cfg.cookieName + "=(light|dark|system)(?:;|$)");
      var m = (document.cookie || "").match(re);
      return m ? m[1] : null;
    } catch (_) {
      return null;
    }
  }

  function readStored() {
    var c = readCookie();
    if (c === "light" || c === "dark") {
      try { localStorage.setItem(STORAGE_KEY, c); } catch (_) {}
      return c;
    }
    if (c === "system") {
      try { localStorage.removeItem(STORAGE_KEY); } catch (_) {}
      return null;
    }
    try {
      var s = localStorage.getItem(STORAGE_KEY);
      if (s === "light" || s === "dark") return s;
    } catch (_) {}
    return null;
  }

  function persist(choice) {
    try {
      if (choice === "light" || choice === "dark") {
        localStorage.setItem(STORAGE_KEY, choice);
        writeCookie(choice);
      } else {
        localStorage.removeItem(STORAGE_KEY);
        writeCookie("system");
      }
    } catch (_) {
      writeCookie(choice || "system");
    }
  }

  function resolveEffective(stored) {
    if (stored === "light" || stored === "dark") return stored;
    return media && media.matches ? "dark" : "light";
  }

  var toggleBtn = document.getElementById("eval-theme-toggle");

  function applyTheme(stored) {
    if (meta) {
      meta.content = (stored === "light" || stored === "dark") ? stored : "light dark";
    }
    var eff = resolveEffective(stored);
    document.documentElement.dataset.theme = eff;
    if (toggleBtn) {
      var label = eff === "dark" ? "当前深色外观，点击切换为浅色" : "当前浅色外观，点击切换为深色";
      toggleBtn.setAttribute("aria-label", label);
      toggleBtn.setAttribute("title", label);
    }
  }

  applyTheme(readStored());

  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      var cur = readStored();
      var rendered = resolveEffective(cur);
      var target = rendered === "dark" ? "light" : "dark";
      var sysPref = media && media.matches ? "dark" : "light";
      if (target === sysPref) {
        persist(null);
        applyTheme(null);
      } else {
        persist(target);
        applyTheme(target);
      }
    });
  }

  if (media && typeof media.addEventListener === "function") {
    media.addEventListener("change", function () {
      if (!readStored()) applyTheme(null);
    });
  }

  window.addEventListener("storage", function (ev) {
    if (ev.key === STORAGE_KEY) {
      applyTheme(readStored());
    }
  });

  // 9-dot app switcher keyboard & outside-click controller
  var switchers = document.querySelectorAll("[data-eval-switcher]");
  for (var i = 0; i < switchers.length; i++) {
    (function (container) {
      var btn = container.querySelector(".opl-switcher__btn");
      var panel = container.querySelector(".opl-switcher__panel");
      if (!btn || !panel) return;
      var links = Array.prototype.slice.call(panel.querySelectorAll("a[href]"));

      function closePanel(restoreFocus) {
        if (panel.hidden) return;
        panel.hidden = true;
        btn.setAttribute("aria-expanded", "false");
        if (restoreFocus) btn.focus();
      }

      function openPanel(focusFirst) {
        panel.hidden = false;
        btn.setAttribute("aria-expanded", "true");
        if (focusFirst && links.length) links[0].focus();
      }

      btn.addEventListener("click", function (ev) {
        ev.stopPropagation();
        if (panel.hidden) openPanel(false);
        else closePanel(false);
      });

      btn.addEventListener("keydown", function (ev) {
        if (ev.key === "ArrowDown" || ev.key === "Enter" || ev.key === " ") {
          if (panel.hidden) {
            ev.preventDefault();
            openPanel(true);
          }
        } else if (ev.key === "Escape") {
          closePanel(true);
        }
      });

      panel.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape") {
          ev.preventDefault();
          closePanel(true);
          return;
        }
        var idx = links.indexOf(document.activeElement);
        if (idx === -1) return;
        var next = -1;
        if (ev.key === "ArrowRight") next = (idx + 1) % links.length;
        else if (ev.key === "ArrowLeft") next = (idx - 1 + links.length) % links.length;
        else if (ev.key === "ArrowDown") next = Math.min(links.length - 1, idx + 2);
        else if (ev.key === "ArrowUp") next = Math.max(0, idx - 2);
        if (next >= 0 && next !== idx) {
          ev.preventDefault();
          links[next].focus();
        }
      });

      document.addEventListener("pointerdown", function (ev) {
        if (!panel.hidden && ev.target instanceof Node && !container.contains(ev.target)) {
          closePanel(false);
        }
      });
    })(switchers[i]);
  }
})();
""".strip()

CORE_JS = """
(function () {
  "use strict";
  const cfgEl = document.getElementById("eval-boot-config");
  if (!cfgEl) return;
  const CFG = JSON.parse(cfgEl.textContent);
  const SLUG = CFG.slug;
  const BASE = "/" + SLUG;
  const LS_PREFIX = "eval:" + SLUG + ":";

  function lsGet(key) {
    try { return window.localStorage.getItem(LS_PREFIX + key); } catch (_) { return null; }
  }
  function lsSet(key, val) {
    try { window.localStorage.setItem(LS_PREFIX + key, val); } catch (_) {}
  }
  function lsDel(key) {
    try { window.localStorage.removeItem(LS_PREFIX + key); } catch (_) {}
  }

  function showMsg(el, kind, text) {
    if (!el) return;
    el.className = "status-msg " + kind;
    el.textContent = text;
  }

  // Login view handler
  const loginForm = document.getElementById("eval-login-form");
  if (loginForm) {
    loginForm.addEventListener("submit", async function (ev) {
      ev.preventDefault();
      const msgEl = document.getElementById("login-msg");
      const code = (document.getElementById("short-code-input").value || "").trim();
      if (!code) {
        showMsg(msgEl, "err", "请输入项目专属短口令或使用邀请链接打开。");
        return;
      }
      try {
        const res = await fetch(BASE + "/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ short_code: code })
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          showMsg(msgEl, "err", data.detail || "口令无效或已停用。");
          return;
        }
        window.location.href = BASE + "/";
      } catch (e) {
        showMsg(msgEl, "err", "网络请求失败，请重试。");
      }
    });
    return;
  }

  // Rater grading workspace handler
  const appRoot = document.getElementById("eval-workspace");
  if (!appRoot) return;

  let STATE = null;
  let currentIdx = 0;
  let activeStartMs = Date.now();
  let accumulatedActiveMs = 0;

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      accumulatedActiveMs += Math.max(0, Date.now() - activeStartMs);
    } else {
      activeStartMs = Date.now();
    }
  });

  function resetCaseTimer() {
    accumulatedActiveMs = 0;
    activeStartMs = Date.now();
  }

  function currentDwellMs() {
    const live = document.hidden ? 0 : Math.max(0, Date.now() - activeStartMs);
    return Math.max(50, accumulatedActiveMs + live);
  }

  const logoutBtn = document.getElementById("logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", async function () {
      await fetch(BASE + "/auth/logout", { method: "POST", credentials: "same-origin" });
      window.location.href = BASE + "/";
    });
  }

  function escapeHtml(s) {
    const div = document.createElement("div");
    div.textContent = s == null ? "" : String(s);
    return div.innerHTML;
  }

  async function notifyCaseOpen(caseId) {
    try {
      await fetch(BASE + "/api/cases/" + encodeURIComponent(caseId) + "/open", {
        method: "POST",
        credentials: "same-origin"
      });
    } catch (_) {}
  }

  function loadDraftOrSaved(caseItem) {
    const rawDraft = lsGet("draft:" + caseItem.case_id);
    if (rawDraft) {
      try { return JSON.parse(rawDraft); } catch (_) {}
    }
    return caseItem.saved_responses ? JSON.parse(JSON.stringify(caseItem.saved_responses)) : {};
  }

  function collectSingleControl(q, namePrefix, textId) {
    if (q.type === "single_choice" || q.type === "pairwise" || q.type === "likert") {
      const checked = document.querySelector('input[name="' + namePrefix + '"]:checked');
      if (checked) {
        return q.type === "likert" ? parseInt(checked.value, 10) : checked.value;
      }
      return null;
    }
    if (q.type === "multi_choice") {
      const nodes = document.querySelectorAll('input[name="' + namePrefix + '"]:checked');
      return Array.from(nodes).map(function (n) { return n.value; });
    }
    if (q.type === "text") {
      const ta = document.getElementById(textId);
      return ta ? ta.value : "";
    }
    return null;
  }

  function collectFormResponses(rubric, caseItem) {
    const out = {};
    const arms = (caseItem && caseItem.display_outputs) || [];
    for (const q of rubric.questions) {
      if (q.scope === "per_arm") {
        const armMap = {};
        for (const arm of arms) {
          armMap[arm.slot_id] = collectSingleControl(
            q,
            "q_" + q.id + "__" + arm.slot_id,
            "q_text_" + q.id + "__" + arm.slot_id
          );
        }
        out[q.id] = armMap;
      } else if (q.type === "ranking") {
        const selects = document.querySelectorAll('select[data-rank-q="' + q.id + '"]');
        const vals = Array.from(selects).map(function (s) { return s.value; }).filter(Boolean);
        out[q.id] = vals;
      } else {
        out[q.id] = collectSingleControl(q, "q_" + q.id, "q_text_" + q.id);
      }
    }
    return out;
  }

  function evalScalarClause(op, expected, actual) {
    if (op === "is_answered") {
      let answered = false;
      if (Array.isArray(actual)) answered = actual.length > 0;
      else if (typeof actual === "string") answered = actual.trim().length > 0;
      else answered = actual !== null && actual !== undefined;
      return answered === Boolean(expected);
    }
    if (op === "equals") return actual === expected;
    if (op === "not_equals") return actual !== expected;
    if (op === "in") return Array.isArray(expected) && expected.indexOf(actual) >= 0;
    if (op === "not_in") return Array.isArray(expected) && expected.indexOf(actual) < 0;
    if (op === "contains") return Array.isArray(actual) && actual.indexOf(expected) >= 0;
    if (op === "contains_any") {
      return Array.isArray(actual) && Array.isArray(expected) && expected.some(function (x) { return actual.indexOf(x) >= 0; });
    }
    if (op === "lt" || op === "lte" || op === "gt" || op === "gte") {
      if (typeof actual !== "number" || Number.isNaN(actual)) return false;
      if (op === "lt") return actual < expected;
      if (op === "lte") return actual <= expected;
      if (op === "gt") return actual > expected;
      return actual >= expected;
    }
    return false;
  }

  function evaluateCondition(cond, answersMap, slotKey) {
    if (!cond) return true;
    if (Array.isArray(cond.any)) {
      return cond.any.some(function (item) { return evaluateCondition(item, answersMap, slotKey); });
    }
    if (Array.isArray(cond.all)) {
      return cond.all.every(function (item) { return evaluateCondition(item, answersMap, slotKey); });
    }
    const qid = cond.question;
    const keys = Object.keys(cond).filter(function (k) { return k !== "question" && k !== "match"; });
    if (!keys.length) return false;
    const op = keys[0];
    const expected = cond[op];
    const actual = answersMap[qid];
    if (actual && typeof actual === "object" && !Array.isArray(actual)) {
      if (slotKey && Object.prototype.hasOwnProperty.call(actual, slotKey)) {
        return evalScalarClause(op, expected, actual[slotKey]);
      }
      const vals = Object.keys(actual).map(function (k) { return actual[k]; });
      if (!vals.length) return false;
      if (cond.match === "all_arms") {
        return vals.every(function (v) { return evalScalarClause(op, expected, v); });
      }
      return vals.some(function (v) { return evalScalarClause(op, expected, v); });
    }
    return evalScalarClause(op, expected, actual);
  }

  function isShortOptionSet(opts) {
    if (!Array.isArray(opts) || opts.length < 2 || opts.length > 6) return false;
    return opts.every(function (o) { return String(o.label || o.value || "").length <= 12; });
  }

  function sameOptionSignature(a, b) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
    for (let i = 0; i < a.length; i++) {
      if (a[i].value !== b[i].value || a[i].label !== b[i].label) return false;
    }
    return true;
  }

  function canMatrixRow(q) {
    return q.scope === "case" && q.type === "single_choice" && q.layout !== "list" && isShortOptionSet(q.options);
  }

  function renderDialogueHtml(messages) {
    if (!Array.isArray(messages) || !messages.length) return "";
    return '<div class="dialogue-thread">' + messages.map(function (m) {
      const role = escapeHtml(m.role || "user");
      const roleLabel = escapeHtml(m.role_label || m.role || "");
      const body = m.content_html || "";
      return '<div class="dialogue-turn dialogue-turn--' + role + '">' +
        '<div class="dialogue-role">' + roleLabel + "</div>" +
        '<div class="md-body">' + body + "</div></div>";
    }).join("") + "</div>";
  }

  function renderMetadataChips(meta) {
    if (!meta || typeof meta !== "object") return "";
    const keys = Object.keys(meta);
    if (!keys.length) return "";
    return '<div class="case-meta-chips">' + keys.map(function (k) {
      return '<span class="meta-chip"><strong>' + escapeHtml(k) + "</strong>" + escapeHtml(meta[k]) + "</span>";
    }).join("") + "</div>";
  }

  function renderLikertBar(nameAttr, val, q) {
    const items = [];
    for (let score = q.min; score <= q.max; score++) {
      const ck = val !== null && val !== undefined && val !== "" && Number(val) === score ? " checked" : "";
      items.push(
        '<label class="likert-cell"><input type="radio" name="' + escapeHtml(nameAttr) +
        '" value="' + score + '"' + ck + "><span>" + score + "</span></label>"
      );
    }
    return '<div class="likert-bar">' + items.join("") + "</div>";
  }

  function renderOptionBar(nameAttr, val, q) {
    return '<div class="per-arm-opt-bar">' + q.options.map(function (opt) {
      const ck = val === opt.value ? " checked" : "";
      return '<label class="opt-pill"><input type="radio" name="' + escapeHtml(nameAttr) +
        '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
    }).join("") + "</div>";
  }

  function renderLikertAnchors(q) {
    if (!q.anchors) return "";
    const keys = Object.keys(q.anchors).sort(function (a, b) { return Number(a) - Number(b); });
    if (!keys.length) return "";
    return '<div class="likert-anchors">' + keys.map(function (k) {
      return "<span>" + escapeHtml(k) + " " + escapeHtml(q.anchors[k]) + "</span>";
    }).join("") + "</div>";
  }

  function renderOptionMatrixHtml(groupQuestions, draft, prevGroup) {
    const opts = groupQuestions[0].options;
    const grp = groupQuestions[0].group || "";
    const groupHead = (grp && grp !== prevGroup) ? '<div class="q-group-head">' + escapeHtml(grp) + "</div>" : "";
    const thead = "<thead><tr><th>评估维度</th>" + opts.map(function (opt) {
      return "<th>" + escapeHtml(opt.label) + "</th>";
    }).join("") + "</tr></thead>";
    const tbodyRows = groupQuestions.map(function (q) {
      const val = draft[q.id];
      const reqMark = q.required ? '<span class="req">*</span>' : "";
      const help = q.help_text ? '<div class="muted" style="font-size:0.75rem;margin-top:2px">' + escapeHtml(q.help_text) + "</div>" : "";
      const cells = opts.map(function (opt) {
        const ck = val === opt.value ? " checked" : "";
        return '<td><label class="opt-matrix-cell"><input type="radio" name="q_' + escapeHtml(q.id) +
          '" value="' + escapeHtml(opt.value) + '"' + ck + ' aria-label="' + escapeHtml(q.prompt + "：" + opt.label) + '">' +
          '<span class="opt-matrix-mobile-lbl">' + escapeHtml(opt.label) + "</span></label></td>";
      }).join("");
      return '<tr class="q-matrix-row" data-qid="' + escapeHtml(q.id) + '" data-qtype="single_choice" data-scope="case">' +
        '<th scope="row">' + escapeHtml(q.prompt) + reqMark + help + "</th>" + cells + "</tr>";
    }).join("");
    return groupHead + '<div class="opt-matrix-wrap" tabindex="0" role="region" aria-label="' + escapeHtml(grp || "多维选项矩阵") + '">' +
      '<table class="opt-matrix-table">' + thead + "<tbody>" + tbodyRows + "</tbody></table></div>";
  }

  function renderQuestionHtml(q, caseItem, draft, prevGroup) {
    const val = draft[q.id];
    const reqMark = q.required ? '<span class="req">*</span>' : "";
    const help = q.help_text ? '<div class="muted">' + escapeHtml(q.help_text) + "</div>" : "";
    const grp = q.group || "";
    const groupHead = (grp && grp !== prevGroup) ? '<div class="q-group-head">' + escapeHtml(grp) + "</div>" : "";
    let body = "";

    if (q.scope === "per_arm") {
      const armDraft = (val && typeof val === "object" && !Array.isArray(val)) ? val : {};
      if (q.type === "likert") {
        body = '<div class="per-arm-matrix">' + caseItem.display_outputs.map(function (arm) {
          return '<div class="per-arm-row" data-arm-slot="' + escapeHtml(arm.slot_id) + '"><div class="per-arm-label">' + escapeHtml(arm.label) +
            "</div>" + renderLikertBar("q_" + q.id + "__" + arm.slot_id, armDraft[arm.slot_id], q) + "</div>";
        }).join("") + renderLikertAnchors(q) + "</div>";
      } else if (q.type === "single_choice" && q.layout !== "list" && isShortOptionSet(q.options) && q.options.length <= 5) {
        body = '<div class="per-arm-matrix">' + caseItem.display_outputs.map(function (arm) {
          return '<div class="per-arm-row" data-arm-slot="' + escapeHtml(arm.slot_id) + '"><div class="per-arm-label">' + escapeHtml(arm.label) +
            "</div>" + renderOptionBar("q_" + q.id + "__" + arm.slot_id, armDraft[arm.slot_id], q) + "</div>";
        }).join("") + "</div>";
      } else {
        body = caseItem.display_outputs.map(function (arm) {
          const av = armDraft[arm.slot_id];
          const nameAttr = "q_" + q.id + "__" + arm.slot_id;
          let inner = "";
          if (q.type === "single_choice") {
            inner = '<div class="opt-list">' + q.options.map(function (opt) {
              const ck = av === opt.value ? " checked" : "";
              return '<label class="opt-item"><input type="radio" name="' + escapeHtml(nameAttr) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
            }).join("") + "</div>";
          } else if (q.type === "multi_choice") {
            const arr = Array.isArray(av) ? av : [];
            inner = '<div class="opt-list">' + q.options.map(function (opt) {
              const ck = arr.indexOf(opt.value) >= 0 ? " checked" : "";
              return '<label class="opt-item"><input type="checkbox" name="' + escapeHtml(nameAttr) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
            }).join("") + "</div>";
          } else if (q.type === "text") {
            const txt = typeof av === "string" ? av : "";
            inner = '<div style="margin-top:6px"><textarea id="q_text_' + escapeHtml(q.id + "__" + arm.slot_id) + '" placeholder="' + escapeHtml(q.placeholder || "请输入该方案的评估意见...") + '">' + escapeHtml(txt) + "</textarea></div>";
          }
          return '<div class="per-arm-sub" data-arm-slot="' + escapeHtml(arm.slot_id) + '"><div class="per-arm-sub__title">' + escapeHtml(arm.label) + "</div>" + inner + "</div>";
        }).join("");
      }
      return groupHead + '<div class="q-block" data-qid="' + escapeHtml(q.id) + '" data-qtype="' + escapeHtml(q.type) + '" data-scope="per_arm"><div class="q-title">' + escapeHtml(q.prompt) + reqMark + "</div>" + help + body + "</div>";
    }

    if (q.type === "single_choice") {
      if (q.layout === "matrix" && isShortOptionSet(q.options) && q.options.length <= 5) {
        body = '<div style="margin-top:10px">' + renderOptionBar("q_" + q.id, val, q) + "</div>";
      } else {
        body = '<div class="opt-list">' + q.options.map(function (opt) {
          const ck = val === opt.value ? " checked" : "";
          return '<label class="opt-item"><input type="radio" name="q_' + escapeHtml(q.id) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
        }).join("") + "</div>";
      }
    } else if (q.type === "multi_choice") {
      const arr = Array.isArray(val) ? val : [];
      body = '<div class="opt-list">' + q.options.map(function (opt) {
        const ck = arr.indexOf(opt.value) >= 0 ? " checked" : "";
        return '<label class="opt-item"><input type="checkbox" name="q_' + escapeHtml(q.id) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
      }).join("") + "</div>";
    } else if (q.type === "likert") {
      body = '<div class="likert-wrap">' + renderLikertBar("q_" + q.id, val, q) + renderLikertAnchors(q) + "</div>";
    } else if (q.type === "pairwise") {
      const opts = caseItem.display_outputs.map(function (arm) {
        return { value: arm.slot_id, label: arm.label + " 更优" };
      });
      if (q.allow_tie) {
        opts.push({ value: "tie", label: "难分高下 / 平局 (Tie)" });
      }
      body = '<div class="opt-list">' + opts.map(function (opt) {
        const ck = val === opt.value ? " checked" : "";
        return '<label class="opt-item"><input type="radio" name="q_' + escapeHtml(q.id) + '" value="' + escapeHtml(opt.value) + '"' + ck + "><span>" + escapeHtml(opt.label) + "</span></label>";
      }).join("") + "</div>";
    } else if (q.type === "ranking") {
      const cur = Array.isArray(val) ? val : [];
      const rows = caseItem.display_outputs.map(function (_, rankIdx) {
        const selectedVal = cur[rankIdx] || "";
        const optionsHtml = '<option value="">请选择第 ' + (rankIdx + 1) + ' 名...</option>' +
          caseItem.display_outputs.map(function (arm) {
            const sel = selectedVal === arm.slot_id ? " selected" : "";
            return '<option value="' + escapeHtml(arm.slot_id) + '"' + sel + ">" + escapeHtml(arm.label) + "</option>";
          }).join("");
        return '<div class="rank-row"><span class="rank-label">第 ' + (rankIdx + 1) + ' 名</span><select data-rank-q="' + escapeHtml(q.id) + '">' + optionsHtml + "</select></div>";
      });
      body = '<div style="margin-top:10px">' + rows.join("") + "</div>";
    } else if (q.type === "text") {
      const txt = typeof val === "string" ? val : "";
      body = '<div style="margin-top:10px"><textarea id="q_text_' + escapeHtml(q.id) + '" placeholder="' + escapeHtml(q.placeholder || "请输入临床判断依据或修改建议...") + '">' + escapeHtml(txt) + "</textarea></div>";
    }

    return groupHead + '<div class="q-block" data-qid="' + escapeHtml(q.id) + '" data-qtype="' + escapeHtml(q.type) + '" data-scope="case"><div class="q-title">' + escapeHtml(q.prompt) + reqMark + "</div>" + help + body + "</div>";
  }

  function applyConditionalRules(rubric, caseItem) {
    const formEl = document.getElementById("case-grade-form");
    if (!formEl) return;
    const answers = collectFormResponses(rubric, caseItem);

    function setDisabled(container, disabled) {
      container.querySelectorAll("input, select, textarea").forEach(function (el) {
        el.disabled = disabled;
      });
    }

    function updateRequiredBadge(container, isCondReq) {
      const titleEl = container.querySelector(".q-title, th[scope='row']");
      if (!titleEl) return;
      let badge = titleEl.querySelector(".cond-req-badge");
      if (isCondReq) {
        if (!badge) {
          badge = document.createElement("span");
          badge.className = "cond-req-badge";
          badge.textContent = "已触发必填";
          titleEl.appendChild(badge);
        }
      } else if (badge) {
        badge.remove();
      }
    }

    for (const q of rubric.questions) {
      const qNode = formEl.querySelector('[data-qid="' + q.id + '"]');
      if (!qNode) continue;

      if (q.scope === "per_arm") {
        let anyVisible = false;
        let anyCondReq = false;
        for (const arm of caseItem.display_outputs) {
          const armNode = qNode.querySelector('[data-arm-slot="' + arm.slot_id + '"]');
          const vis = evaluateCondition(q.show_if, answers, arm.slot_id);
          if (armNode) {
            armNode.classList.toggle("is-cond-hidden", !vis);
            setDisabled(armNode, !vis);
          }
          if (vis) {
            anyVisible = true;
            if (!q.required && q.required_if && evaluateCondition(q.required_if, answers, arm.slot_id)) {
              anyCondReq = true;
            }
          }
        }
        qNode.classList.toggle("is-cond-hidden", !anyVisible);
        qNode.classList.toggle("is-cond-required", anyCondReq);
        updateRequiredBadge(qNode, anyCondReq);
      } else {
        const vis = evaluateCondition(q.show_if, answers, null);
        qNode.classList.toggle("is-cond-hidden", !vis);
        setDisabled(qNode, !vis);
        const condReq = vis && !q.required && q.required_if && evaluateCondition(q.required_if, answers, null);
        qNode.classList.toggle("is-cond-required", Boolean(condReq));
        updateRequiredBadge(qNode, Boolean(condReq));
      }
    }
  }

  function renderMediaGallery(items) {
    if (!Array.isArray(items) || !items.length) return "";
    const cards = items.map(function (m) {
      const label = escapeHtml(m.label || m.key || "附件");
      if (m.status !== "ok" || !m.url) {
        const hint = m.status === "unconfigured" ? "媒体存储未配置" : "媒体链接不可用";
        return '<div class="media-card"><div class="media-placeholder">' + hint + "：" + label + "</div></div>";
      }
      const urlEsc = escapeHtml(m.url);
      if (m.kind === "image") {
        return '<div class="media-card">' +
          '<button type="button" class="media-thumb-btn" data-zoom-src="' + urlEsc + '" data-zoom-label="' + label + '" aria-label="放大查看 ' + label + '">' +
            '<img class="media-thumb" src="' + urlEsc + '" alt="' + label + '" loading="lazy" referrerpolicy="no-referrer">' +
          "</button>" +
          '<div class="media-caption">' + label + "</div></div>";
      }
      if (m.kind === "video") {
        return '<div class="media-card">' +
          '<video class="media-video" controls playsinline preload="metadata" referrerpolicy="no-referrer" src="' + urlEsc + '"></video>' +
          '<div class="media-caption">' + label + "</div></div>";
      }
      return '<div class="media-card"><div class="media-caption"><a href="' + urlEsc + '" target="_blank" rel="noopener noreferrer">打开附件：' + label + "</a></div></div>";
    }).join("");
    return '<div class="media-grid">' + cards + "</div>";
  }

  function ensureLightbox() {
    let dlg = document.getElementById("eval-lightbox");
    if (dlg) return dlg;
    dlg = document.createElement("dialog");
    dlg.id = "eval-lightbox";
    dlg.className = "eval-lightbox";
    dlg.setAttribute("closedby", "any");
    dlg.setAttribute("aria-labelledby", "eval-lightbox-title");
    dlg.innerHTML =
      '<div class="eval-lightbox-bar">' +
        '<span id="eval-lightbox-title" class="eval-lightbox-title"></span>' +
        '<div class="eval-lightbox-tools">' +
          '<button type="button" id="eval-lightbox-zoom" class="btn btn--sm btn--outline eval-lightbox-tool" aria-pressed="false">2× 放大</button>' +
          '<button type="button" id="eval-lightbox-contrast" class="btn btn--sm btn--outline eval-lightbox-tool" aria-pressed="false">高对比</button>' +
          '<button type="button" id="eval-lightbox-invert" class="btn btn--sm btn--outline eval-lightbox-tool" aria-pressed="false">负片反相</button>' +
          '<button type="button" id="eval-lightbox-close" class="btn btn--sm btn--outline eval-lightbox-close">关闭</button>' +
        "</div>" +
      "</div>" +
      '<div class="eval-lightbox-stage"><img id="eval-lightbox-img" class="eval-lightbox-img" alt="" referrerpolicy="no-referrer"></div>';
    document.body.appendChild(dlg);
    const imgEl = document.getElementById("eval-lightbox-img");
    function bindToggle(btnId, clsName) {
      const b = document.getElementById(btnId);
      if (!b) return;
      b.addEventListener("click", function () {
        const on = imgEl.classList.toggle(clsName);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }
    bindToggle("eval-lightbox-zoom", "is-zoomed");
    bindToggle("eval-lightbox-contrast", "is-high-contrast");
    bindToggle("eval-lightbox-invert", "is-inverted");
    imgEl.addEventListener("click", function () {
      if (imgEl.classList.contains("is-zoomed")) {
        imgEl.classList.remove("is-zoomed");
        const zb = document.getElementById("eval-lightbox-zoom");
        if (zb) zb.setAttribute("aria-pressed", "false");
      }
    });
    document.getElementById("eval-lightbox-close").addEventListener("click", function () { dlg.close(); });
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      dlg.addEventListener("click", function (event) {
        if (event.target !== dlg) return;
        const rect = dlg.getBoundingClientRect();
        const isDialogContent = (
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width
        );
        if (isDialogContent) return;
        dlg.close();
      });
    }
    return dlg;
  }

  function renderCurrentCase() {
    if (!STATE || !STATE.cases.length) {
      appRoot.innerHTML = '<div class="card"><p class="muted" style="margin:0">暂无待评测病例。</p></div>';
      return;
    }
    const c = STATE.cases[currentIdx];
    resetCaseTimer();
    notifyCaseOpen(c.case_id);
    lsSet("last_case_id", c.case_id);

    const total = STATE.cases.length;
    const doneCount = STATE.cases.filter(function (x) { return x.completed; }).length;
    const pct = Math.round((doneCount / total) * 100);
    const hairlineEl = document.getElementById("wb-hairline-fill");
    if (hairlineEl) hairlineEl.style.width = pct + "%";
    const pillsHtml = STATE.cases.map(function (item, idx) {
      const cls = ["pill"];
      if (item.completed) cls.push("done");
      if (idx === currentIdx) cls.push("active");
      return '<button type="button" class="' + cls.join(" ") + '" data-case-idx="' + idx + '">' +
        escapeHtml(item.case_id) + (item.completed ? " ✓" : "") + "</button>";
    }).join("");

    const stimCfg = (STATE.rubric && STATE.rubric.stimulus) || {};
    const showMeta = stimCfg.show_metadata !== false;
    const metaHtml = showMeta ? renderMetadataChips(c.metadata) : "";
    const hasCaseDialogue = Array.isArray(c.messages_html) && c.messages_html.length > 0 && (stimCfg.mode === "dialogue" || !c.prompt_md);
    const promptBody = hasCaseDialogue
      ? renderDialogueHtml(c.messages_html)
      : ('<div class="case-prompt-box md-body">' + (c.prompt_html ? c.prompt_html : escapeHtml(c.prompt_md)) + "</div>" +
          (Array.isArray(c.messages_html) && c.messages_html.length ? renderDialogueHtml(c.messages_html) : ""));
    const caseMediaHtml = renderMediaGallery(c.media_items);

    let refHtml = "";
    if (c.reference_html && stimCfg.reference_visibility !== "hidden") {
      const openAttr = stimCfg.reference_visibility === "always" ? " open" : "";
      refHtml = '<details class="ref-disclosure"' + openAttr + ">" +
        "<summary>参考标准答案 / 指南依据</summary>" +
        '<div class="ref-disclosure__body md-body">' + c.reference_html + "</div></details>";
    }

    const armsHtml = c.display_outputs.map(function (arm) {
      const armBody = (Array.isArray(arm.messages_html) && arm.messages_html.length)
        ? renderDialogueHtml(arm.messages_html)
        : ('<div class="md-body">' + (arm.content_html ? arm.content_html : escapeHtml(arm.content_md)) + "</div>");
      return '<div class="arm-box"><div class="arm-header">' + escapeHtml(arm.label) +
        "</div>" + armBody + renderMediaGallery(arm.media_items) + "</div>";
    }).join("");

    const draft = loadDraftOrSaved(c);
    let lastGroup = "";
    const qParts = [];
    const qs = STATE.rubric.questions;
    let qi = 0;
    while (qi < qs.length) {
      const q = qs[qi];
      if (canMatrixRow(q)) {
        const batch = [q];
        let qj = qi + 1;
        while (
          qj < qs.length &&
          canMatrixRow(qs[qj]) &&
          (qs[qj].group || "") === (q.group || "") &&
          sameOptionSignature(qs[qj].options, q.options)
        ) {
          batch.push(qs[qj]);
          qj++;
        }
        if (batch.length >= 2) {
          qParts.push(renderOptionMatrixHtml(batch, draft, lastGroup));
          lastGroup = q.group || "";
          qi = qj;
          continue;
        }
      }
      qParts.push(renderQuestionHtml(q, c, draft, lastGroup));
      lastGroup = q.group || "";
      qi++;
    }
    const questionsHtml = qParts.join("");

    const singleArmClass = c.display_outputs.length === 1 ? ' style="grid-template-columns:1fr"' : "";

    const hasSavedDraft = Boolean(lsGet("draft:" + c.case_id));
    const initialDraftLabel = hasSavedDraft ? "本地草稿已恢复 · 实时自动保存" : "草稿实时自动保存";
    appRoot.innerHTML =
      '<div class="card wb-overview-card">' +
        '<div class="progress-row">' +
          '<div class="progress-summary">评测进度 ' + doneCount + " / " + total + "</div>" +
          '<div class="muted">' +
            (doneCount === total ? "全部病例已完成，可点击任意病例复核修改" : ("量表 " + escapeHtml(STATE.rubric.rubric_version) + ' · 支持随时关闭续评<span class="kb-hint-text"> · 按 ? 查看快捷键</span>')) +
          "</div>" +
        "</div>" +
        '<div class="progress-track" role="progressbar" aria-valuenow="' + doneCount + '" aria-valuemin="0" aria-valuemax="' + total + '" aria-label="评测完成进度">' +
          '<div class="progress-fill" style="width:' + pct + '%"></div>' +
        "</div>" +
        '<div class="case-pills">' + pillsHtml + "</div>" +
      "</div>" +
      '<div class="wb-split">' +
        '<section class="wb-case-pane card" style="margin-bottom:0">' +
          '<div class="case-head">' +
            "<h2>病例 " + escapeHtml(c.case_id) + "</h2>" +
            (c.completed ? '<span class="case-status">已提交，可修改重提</span>' : "") +
          "</div>" +
          metaHtml +
          promptBody +
          caseMediaHtml +
          refHtml +
          '<div class="arms-grid"' + singleArmClass + ">" + armsHtml + "</div>" +
        "</section>" +
        '<form id="case-grade-form" class="wb-rubric-pane card" style="margin-bottom:0">' +
          '<div class="wb-rubric-body">' +
            "<h2>专家评分表</h2>" +
            questionsHtml +
          "</div>" +
          '<div class="wb-rubric-footer">' +
            '<div class="form-actions">' +
              '<button type="submit" class="btn btn--cta btn--lg">保存并进入下一例</button>' +
              (currentIdx > 0 ? '<button type="button" id="prev-case-btn" class="btn btn--outline btn--lg">上一例</button>' : "") +
              (currentIdx + 1 < total ? '<button type="button" id="next-case-btn" class="btn btn--outline btn--lg">下一例</button>' : "") +
            "</div>" +
            '<div class="wb-rubric-meta">' +
              '<span id="draft-save-stamp" class="draft-save-stamp">' + initialDraftLabel + "</span>" +
              '<div id="grade-msg" class="status-msg"></div>' +
            "</div>" +
          "</div>" +
        "</form>" +
      "</div>";

    appRoot.querySelectorAll("[data-zoom-src]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const dlg = ensureLightbox();
        document.getElementById("eval-lightbox-title").textContent = btn.getAttribute("data-zoom-label") || "";
        const img = document.getElementById("eval-lightbox-img");
        img.classList.remove("is-zoomed", "is-high-contrast", "is-inverted");
        ["eval-lightbox-zoom", "eval-lightbox-contrast", "eval-lightbox-invert"].forEach(function (tid) {
          const tb = document.getElementById(tid);
          if (tb) tb.setAttribute("aria-pressed", "false");
        });
        img.src = btn.getAttribute("data-zoom-src") || "";
        img.alt = btn.getAttribute("data-zoom-label") || "";
        if (typeof dlg.showModal === "function") dlg.showModal();
      });
    });

    appRoot.querySelectorAll("[data-case-idx]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        currentIdx = parseInt(btn.getAttribute("data-case-idx"), 10);
        renderCurrentCase();
      });
    });
    const prevBtn = document.getElementById("prev-case-btn");
    if (prevBtn) prevBtn.addEventListener("click", function () { currentIdx--; renderCurrentCase(); });
    const nextBtn = document.getElementById("next-case-btn");
    if (nextBtn) nextBtn.addEventListener("click", function () { currentIdx++; renderCurrentCase(); });

    const formEl = document.getElementById("case-grade-form");
    function persistDraftAndStamp() {
      applyConditionalRules(STATE.rubric, c);
      lsSet("draft:" + c.case_id, JSON.stringify(collectFormResponses(STATE.rubric, c)));
      const stampEl = document.getElementById("draft-save-stamp");
      if (stampEl) {
        const now = new Date();
        const hh = String(now.getHours()).padStart(2, "0");
        const mm = String(now.getMinutes()).padStart(2, "0");
        const ss = String(now.getSeconds()).padStart(2, "0");
        stampEl.textContent = "本地草稿已保存 " + hh + ":" + mm + ":" + ss;
      }
    }
    applyConditionalRules(STATE.rubric, c);
    formEl.addEventListener("change", persistDraftAndStamp);
    formEl.addEventListener("input", persistDraftAndStamp);
    formEl.addEventListener("submit", async function (ev) {
      ev.preventDefault();
      const msgEl = document.getElementById("grade-msg");
      const responses = collectFormResponses(STATE.rubric, c);
      const durationMs = currentDwellMs();
      try {
        const res = await fetch(BASE + "/api/cases/" + encodeURIComponent(c.case_id) + "/submit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ responses: responses, duration_ms: durationMs })
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          showMsg(msgEl, "err", data.detail || "提交校验未通过，请检查必填项。");
          return;
        }
        lsDel("draft:" + c.case_id);
        c.completed = true;
        c.saved_responses = responses;
        showMsg(msgEl, "ok", "已保存！");
        const nextPending = STATE.cases.findIndex(function (item, i) { return i > currentIdx && !item.completed; });
        if (nextPending >= 0) {
          currentIdx = nextPending;
        } else if (currentIdx + 1 < total) {
          currentIdx += 1;
        }
        renderCurrentCase();
      } catch (e) {
        showMsg(msgEl, "err", "网络异常，草稿已保存在本地，请稍后重试。");
      }
    });
  }

  function ensureShortcutDialog() {
    let dlg = document.getElementById("eval-kb-dialog");
    if (dlg) return dlg;
    dlg = document.createElement("dialog");
    dlg.id = "eval-kb-dialog";
    dlg.className = "kb-help-dlg";
    dlg.setAttribute("closedby", "any");
    dlg.setAttribute("aria-labelledby", "eval-kb-title");
    dlg.innerHTML =
      '<h3 id="eval-kb-title" style="margin:0">评分键盘快捷键</h3>' +
      '<div class="kb-list">' +
        '<div class="kb-row"><span>为当前未答量表 / 单选打分</span><span><span class="kbd">1</span> – <span class="kbd">9</span></span></div>' +
        '<div class="kb-row"><span>保存并跳到下一未评病例</span><span><span class="kbd">Ctrl/⌘</span> + <span class="kbd">Enter</span></span></div>' +
        '<div class="kb-row"><span>切换上一例 / 下一例</span><span><span class="kbd">Alt</span> + <span class="kbd">←</span> / <span class="kbd">→</span></span></div>' +
        '<div class="kb-row"><span>切换沉浸盲评模式</span><span><span class="kbd">F</span></span></div>' +
        '<div class="kb-row"><span>打开 / 关闭此帮助窗口</span><span><span class="kbd">?</span></span></div>' +
      "</div>" +
      '<button type="button" id="eval-kb-close" class="btn btn--sm btn--cta" style="width:100%">知道了</button>';
    document.body.appendChild(dlg);
    document.getElementById("eval-kb-close").addEventListener("click", function () { dlg.close(); });
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      dlg.addEventListener("click", function (ev) {
        if (ev.target !== dlg) return;
        const rect = dlg.getBoundingClientRect();
        const inside = rect.top <= ev.clientY && ev.clientY <= rect.top + rect.height && rect.left <= ev.clientX && ev.clientX <= rect.left + rect.width;
        if (!inside) dlg.close();
      });
    }
    return dlg;
  }

  const wbPageEl = document.querySelector(".eval-page--workbench");
  const focusModeBtn = document.getElementById("focus-mode-btn");
  function setFocusMode(active) {
    if (!wbPageEl) return;
    if (active) wbPageEl.setAttribute("data-focus-mode", "1");
    else wbPageEl.removeAttribute("data-focus-mode");
    if (focusModeBtn) {
      focusModeBtn.setAttribute("aria-pressed", active ? "true" : "false");
      focusModeBtn.textContent = active ? "退出沉浸" : "沉浸盲评";
    }
    if (active) lsSet("focus_mode", "1");
    else lsDel("focus_mode");
  }
  if (focusModeBtn && wbPageEl) {
    if (lsGet("focus_mode") === "1") setFocusMode(true);
    focusModeBtn.addEventListener("click", function () {
      setFocusMode(wbPageEl.getAttribute("data-focus-mode") !== "1");
    });
  }

  const helpBtn = document.getElementById("shortcut-help-btn");
  if (helpBtn) {
    helpBtn.addEventListener("click", function () {
      const dlg = ensureShortcutDialog();
      if (typeof dlg.showModal === "function") dlg.showModal();
    });
  }

  let kbFocusRadioGroup = null;
  function findActiveRadioGroups() {
    const groups = [];
    const seen = new Set();
    const formEl = document.getElementById("case-grade-form");
    if (!formEl) return groups;
    formEl.querySelectorAll('input[type="radio"]').forEach(function (inp) {
      if (inp.disabled || inp.closest(".is-cond-hidden")) return;
      if (!seen.has(inp.name)) {
        seen.add(inp.name);
        groups.push(inp.name);
      }
    });
    return groups;
  }

  function highlightGroup(name) {
    appRoot.querySelectorAll(".is-kb-focus").forEach(function (el) { el.classList.remove("is-kb-focus"); });
    if (!name) return;
    const inp = document.querySelector('input[type="radio"][name="' + name + '"]');
    if (!inp) return;
    const armTarget = inp.closest(".q-matrix-row, .per-arm-row, .per-arm-sub");
    if (armTarget) {
      armTarget.classList.add("is-kb-focus");
      return;
    }
    const block = inp.closest(".q-block");
    if (block) block.classList.add("is-kb-focus");
  }

  document.addEventListener("keydown", function (ev) {
    if (!STATE || !STATE.cases.length) return;
    const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : "";
    const isTyping = tag === "input" && ev.target.type !== "radio" && ev.target.type !== "checkbox" || tag === "textarea" || tag === "select";

    if ((ev.metaKey || ev.ctrlKey) && ev.key === "Enter") {
      const formEl = document.getElementById("case-grade-form");
      if (formEl) {
        ev.preventDefault();
        if (typeof formEl.requestSubmit === "function") formEl.requestSubmit();
        else formEl.dispatchEvent(new Event("submit", { cancelable: true }));
      }
      return;
    }

    if (isTyping) return;

    if (ev.key === "?") {
      ev.preventDefault();
      const dlg = ensureShortcutDialog();
      if (dlg.open) dlg.close();
      else if (typeof dlg.showModal === "function") dlg.showModal();
      return;
    }

    if ((ev.key === "f" || ev.key === "F") && !ev.metaKey && !ev.ctrlKey && !ev.altKey && focusModeBtn && wbPageEl) {
      ev.preventDefault();
      setFocusMode(wbPageEl.getAttribute("data-focus-mode") !== "1");
      return;
    }

    if ((ev.altKey && ev.key === "ArrowLeft") || ev.key === "[") {
      if (currentIdx > 0) {
        ev.preventDefault();
        currentIdx -= 1;
        kbFocusRadioGroup = null;
        renderCurrentCase();
      }
      return;
    }
    if ((ev.altKey && ev.key === "ArrowRight") || ev.key === "]") {
      if (currentIdx + 1 < STATE.cases.length) {
        ev.preventDefault();
        currentIdx += 1;
        kbFocusRadioGroup = null;
        renderCurrentCase();
      }
      return;
    }

    if (/^[1-9]$/.test(ev.key) && !ev.metaKey && !ev.ctrlKey && !ev.altKey) {
      const groups = findActiveRadioGroups();
      if (!groups.length) return;
      let targetGroup = kbFocusRadioGroup && groups.indexOf(kbFocusRadioGroup) >= 0 ? kbFocusRadioGroup : null;
      if (!targetGroup) {
        targetGroup = groups.find(function (nm) {
          return !document.querySelector('input[type="radio"][name="' + nm + '"]:checked');
        }) || groups[0];
      }
      const radios = document.querySelectorAll('input[type="radio"][name="' + targetGroup + '"]');
      const idxChoice = parseInt(ev.key, 10) - 1;
      if (idxChoice >= 0 && idxChoice < radios.length) {
        ev.preventDefault();
        radios[idxChoice].checked = true;
        radios[idxChoice].dispatchEvent(new Event("change", { bubbles: true }));
        const nextUnanswered = groups.find(function (nm) {
          return !document.querySelector('input[type="radio"][name="' + nm + '"]:checked');
        }) || null;
        kbFocusRadioGroup = nextUnanswered;
        highlightGroup(nextUnanswered);
      }
    }
  });

  async function bootWorkspace() {
    const res = await fetch(BASE + "/api/state", { credentials: "same-origin" });
    if (!res.ok) {
      window.location.reload();
      return;
    }
    STATE = await res.json();
    if (CFG.initial_case_id) {
      const targetIdx = STATE.cases.findIndex(function (x) { return x.case_id === CFG.initial_case_id; });
      if (targetIdx >= 0) {
        currentIdx = targetIdx;
        renderCurrentCase();
        return;
      }
    }
    const firstPending = STATE.cases.findIndex(function (x) { return !x.completed; });
    currentIdx = firstPending >= 0 ? firstPending : 0;
    renderCurrentCase();
  }

  bootWorkspace();
})();
""".strip()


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
