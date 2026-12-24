# AGENTS.md — OPL Expert Eval (Open-Source Engine)

- **Role**: Public Apache-2.0 dual-track clinical AI blind evaluation engine (`opl-eval-core`, `opl-eval-agent`, `opl-eval-ctl`, systemd/Caddy examples, and unit tests). Keep instance registries, domains, brand assets, and deployment secrets strictly in a separate private operations repository.
- **Verification**:
  - `uv run --extra dev pytest -v` (or `pip install -e ".[dev]" && pytest -v`)
  - Zero-disclosure scan before every commit: ensure zero private domains, host IPs, org slugs, cloud bucket names, or credentials appear anywhere in tracked files.
- **Architecture Rules**:
  - Never mount `/etc/opl-eval/deploy-tokens` into `opl-eval-core` or Track B containers.
  - Keep Track B containers non-root (`1000:1000`), `--read-only`, `--cap-drop=ALL`, and isolated `0750` `/data` volumes.
  - Preserve strict subpath isolation (`Path=/<slug>`, `eval_<slug>_sid`, `eval:<slug>:*`, `303` Magic Link cleansing with `Referrer-Policy: no-referrer`).
  - Keep `branding.py` fail-open with exact filename allowlisting (`icon-light.webp`, `icon-dark.webp`, `apple-touch-icon.png`, `og-card.png`).
  - Maintain bilingual parity across `README.md` and `README.zh-CN.md`.
