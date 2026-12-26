<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/opl-expert-eval-logo-dark.webp" />
    <source media="(prefers-color-scheme: light)" srcset="assets/branding/opl-expert-eval-logo.webp" />
    <img src="assets/branding/opl-expert-eval-logo.webp" alt="OPL Expert Eval logo" width="132" decoding="async" />
  </picture>
</p>

<p align="center"><strong>English</strong> | <a href="./README.zh-CN.md">简体中文</a></p>

<h1 align="center">OPL Expert Eval</h1>

<p align="center"><strong>Lightweight, subpath-isolated dual-track clinical AI expert blind evaluation engine and restricted HMAC deploy agent for 2C2G hosts.</strong></p>

**OPL Expert Eval** helps clinical AI research groups run multiple isolated blind-evaluation cohorts under a single domain (`https://eval.example.org/<slug>/`) with zero heavy PaaS overhead and zero on-host image builds. Invited physicians open a Magic Link directly on mobile or desktop without registering accounts, while project maintainers ship either 3-file declarative surveys (**Track A**) or hardened custom containers (**Track B**).

Built as the open-source evaluation engine in the **One Person Lab** tooling family alongside [`opl-status`](https://github.com/gaofeng21cn/opl-status), [`opl-ops-portal`](https://github.com/gaofeng21cn/opl-ops-portal), and [`opl-mirror`](https://github.com/gaofeng21cn/opl-mirror), `opl-expert-eval` keeps **zero instance domains, private registries, or credentials** in source code.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/opl-expert-eval-overview-dark.webp" />
    <source media="(prefers-color-scheme: light)" srcset="assets/branding/opl-expert-eval-overview.webp" />
    <img src="assets/branding/opl-expert-eval-overview.webp" alt="OPL Expert Eval Dual-Track Architecture Overview" width="100%" decoding="async" loading="lazy" />
  </picture>
</p>

## Why OPL Expert Eval?

Multi-project clinical expert grading on modest cloud hardware exposes an awkward gap between consumer survey tools and heavy ML annotation stacks:

- **Heavy annotation platforms (Label Studio / Argilla / Formbricks)** require PostgreSQL, Redis, or large frontend builds consuming 1–2 GiB RAM before the first study launches, and assume one global account directory per domain rather than strictly isolated multi-cohort subpaths.
- **Generic PaaS control planes (Coolify / Dokploy / K8s)** add 800 MiB–1.5 GiB of resident memory overhead on a **2 vCPU / 2 GiB RAM** host and encourage risky on-host image builds.

`opl-expert-eval` bridges that gap with a single shared `< 45 MiB` RSS survey engine for the common 80% of blind questionnaires and a hardened, digest-locked container rail for the remaining 20% of bespoke readers or third-party open-source tools.

## Key Capabilities

- **Dual-Repository Separation (Engine vs. Private Ops)**: Keep all runtime code in this Apache-2.0 repository and store live `projects/registry.json`, Caddy site fragments, environment files, and brand assets inside a separate private operations repository.
- **Track A Shared Survey Core (`opl-eval-core`, `127.0.0.1:8800`)**:
  - 3-file project definitions (`rubric.yaml`, `cases.jsonl`, `raters.csv`) with zero extra container memory per study.
  - Deterministic `HMAC-SHA256` A/B arm randomization (stable across refreshes and breakpoint resumes, balanced across raters), plus optional `assignment` (`mode: subset`, `raters_per_case`, `stratify_by_group`, `randomize_case_order`, `sentinel_case_ids`) for balanced cross-rater allocation.
  - 6 question types (`single_choice`, `multi_choice`, `likert`, `pairwise`, `ranking`, `text`) backed by a declarative built-in module registry (`GET /_core/capabilities`), 3 zero-code presets (`preset: single_model_option_rubric | ab_blind_multidim | clinical_safety_audit`), shared option sets rendered as responsive compact matrices (`option_sets` / `options_ref` / `layout: matrix`), conditional visibility and dynamic required comments (`show_if` / `required_if`), plus multi-turn dialogue bubbles (`messages`), metadata chips (`metadata`), and 3-state reference disclosures (`reference_md`).
  - Native `scope: per_arm` multi-dimensional scoring, `group` section headers, compact horizontal Likert/option bars, wide-screen sticky dual-pane workspace, keyboard shortcuts (`1–9`, `Ctrl/⌘+Enter`, `Alt+←/→`, `?`), and active foreground dwell-time tracking (`duration_ms`).
  - Zero-dependency safe Markdown rendering (GFM tables with alignment and strict XSS escaping) plus optional Tencent Cloud COS XML v5 presigned image/video galleries (`projects/<slug>/` prefix confinement) and light-dismiss `<dialog>` zoom lightbox.
  - Per-project SQLite WAL databases (`WAL` + `synchronous=NORMAL` + `busy_timeout=5000` + `foreign_keys=ON`), hashed 12-hour `admin_sessions` with logout revocation, flattened `<qid>__<arm_id>` CSV exports, and built-in zero-dependency analytics (`opl-eval-analyze` CLI, admin summary dashboard & `/admin/report.json` with Krippendorff's α, QC dwell/straight-lining alerts, and disagreement review queues).
- **Track B Hardened Custom Containers (`opl-eval-app-<slug>`, `127.0.0.1:18100-18199`)**: Mount any custom app (FastAPI, Flask, Next.js, Vite, Gradio, Streamlit) or third-party viewer via `EVAL_BASE_PATH=/<slug>`, running as non-root `1000:1000` with `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, and isolated `0750` `/data` volumes.
- **Strict Subpath & Credential Isolation**:
  - Modular Caddy v2 (`/etc/caddy/sites.d/*.caddy`) with full path pass-through (no prefix stripping), fail-closed `caddy validate` staging, and canonical `308` trailing-slash redirects.
  - `Path=/<slug>` `HttpOnly; Secure; SameSite=Lax` cookies named `eval_<slug>_sid`, `eval:<slug>:*` browser storage keys, and `303 See Other` Magic Link URL cleansing (`Referrer-Policy: no-referrer`).
  - Physical split between `/etc/opl-eval/deploy-tokens/` (`0700 root:root`, agent-only, **never** mounted into `opl-eval-core`) and `/etc/opl-eval/admin-tokens/` (`0710 root:1000`, read-only in core).
- **Restricted HMAC Deploy Agent (`opl-eval-agent`, `127.0.0.1:8801`)**: Bounded per-IP/per-slug token-bucket rate limiting (`429`), `±60s` replay protection, `<allowed_image>@sha256:<64hex>` allowlist validation, non-blocking single-flight locking (`409 Conflict`), and `< 30s` `/healthz` polling with automatic rollback to the previous healthy digest.
- **Fail-Open Brand Overlay & Dual-Theme UI**: Pure neutral Porcelain/Obsidian surfaces with precision sky-cobalt accent (`#0369a1` / `#38bdf8`), FOUC-free system/light/dark toggle, brand-consistent form controls, and optional `/etc/opl-eval/brand` overlay (`brand.json` + exact 4-file icon allowlist) with optional 9-dot app switcher and cross-subdomain theme cookie sync.

## Dual-Track Architecture Matrix

| Dimension | Track A (`opl-eval-core`) | Track B (`opl-eval-app-<slug>`) |
| --- | --- | --- |
| **Best For** | ~80% clinical questionnaire, Likert, pairwise A/B, and table/image blind ratings | ~20% interactive DICOM/ROI readers, custom UIs, or third-party engines |
| **Author Input** | `rubric.yaml`, `cases.jsonl`, `raters.csv` (no code or Docker build) | `Dockerfile` + app reading `EVAL_BASE_PATH=/<slug>`, pushed to GHCR `@sha256` |
| **Memory Footprint** | Shared `< 45 MiB` RSS for 10–20 studies | Default `256m` / `0.5 vCPU` per container |
| **Persistence** | `/srv/opl-eval/data/core/<slug>/eval.sqlite` (SQLite WAL) | `/srv/opl-eval/data/apps/<slug>:/data` (`1000:1000`, `0750`) |
| **Rollback & Backup** | Git-synced specs + online SQLite AES-256 encrypted backup | Digest-pinned image roll + `< 30s` auto-rollback + online SQLite backup |

## 2-Minute Local Quickstart

```bash
# 1. Install in editable mode with dev dependencies (Python 3.11+)
pip install -e ".[dev]"

# 2. Run unit & adversarial regression tests
pytest -v

# 3. Preview locally with an example registry and optional brand overlay
export EVAL_REGISTRY_PATH=./projects/registry.example.json
export EVAL_DATA_ROOT=./var/data
export EVAL_ADMIN_TOKENS_DIR=./var/admin-tokens
export EVAL_BRAND_DIR=./var/brand          # optional fail-open overlay
export EVAL_COOKIE_SECURE=0                # local HTTP only
uvicorn opl_eval_core.app:app --host 127.0.0.1 --port 8800
```

Open `http://127.0.0.1:8800/` to inspect the root portal (only projects with `"public_listing": true` appear; private cohorts stay hidden).

## Instance Overlay & Isolation Matrix

| Host Path | Mount / Owner | Purpose |
| --- | --- | --- |
| `/etc/opl-eval/registry.json` | Read-only in core & agent | Declarative project catalog (`slug`, `track`, `allowed_image`, `port`, `expires_on`). |
| `/etc/opl-eval/brand/` | Read-only in core (`0755`) | Optional `brand.json` + allowlisted `icon-light.webp`, `icon-dark.webp`, `apple-touch-icon.png`, `og-card.png` served via `/_core/brand/*`. |
| `/etc/opl-eval/admin-tokens/` | Read-only in core (`0710 root:1000`) | Track A admin tokens (`<slug>.admin.token`) for hashed session login and exports. |
| `/etc/opl-eval/deploy-tokens/` | Host agent only (`0700 root:root`) | Per-project HMAC-SHA256 deploy secrets; never mounted into containers. |
| `/etc/opl-eval/core-capabilities/` | Read-only in core (`0710 root:1000`) | Optional per-project `<slug>.env` credentials for COS XML v5 presigned media URLs. |
| `/etc/opl-eval/routes.d/*.caddy` | Generated by `opl-eval-ctl` | Atomic, `caddy validate`-gated subpath reverse-proxy route fragments. |

## Repository Layout

```text
opl-expert-eval/
├── opl-eval-core/         # Track A shared engine (FastAPI, SQLite WAL, branding, safe Markdown, COS v5 media)
├── opl-eval-agent/        # Restricted HMAC-SHA256 deploy agent (rate limit, single-flight lock, rollback)
├── opl-eval-ctl           # Declarative reconcile, token rotation, and lifecycle CLI
├── deploy/                # Example Caddyfile, systemd units, host hardening, backup & telemetry scripts
├── projects/              # Sanitized registry.example.json template
├── assets/branding/       # Official light/dark Liquid Glass logos & architecture overview diagrams
└── tests/                 # Unit, concurrency, rollback, Markdown/media, and brand allowlist tests
```

## Verification & Zero-Disclosure Gate

```bash
uv run --extra dev pytest -v
```

Before pushing to a public fork or upstream branch, verify that no private domains, host IPs, organization names, bucket prefixes, or credentials exist in tracked files.

## Security & License

Please report vulnerabilities privately via GitHub Security Advisories. See [SECURITY.md](SECURITY.md) for data and token isolation boundaries.

Licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE) for attribution.
