# OPL Expert Eval (`opl-expert-eval`)

Lightweight, subpath-isolated dual-track clinical AI expert blind evaluation engine designed for **2 vCPU / 2 GiB RAM** cloud hosts with zero heavy PaaS overhead and zero on-host image builds.

## Architecture

1. **Dual-Repository Separation (Open-Source Engine vs. Private Instance Config)**:
   - **Engine Repository (`opl-expert-eval`, Apache-2.0)**: Generic runtime components (`opl-eval-core/`, `opl-eval-agent/`, `opl-eval-ctl`, `deploy/*.example`, `deploy/systemd/`, and `tests/`). Contains zero instance domain names, project registries, port tables, or cloud bucket names.
   - **Private Instance Operations Repository**: Holds your lab's live `projects/registry.json`, `/etc/caddy/sites.d/eval.caddy`, and `/etc/opl-eval/*.env` overrides.
2. **Subpath Isolation & Dual-Track Runtime**:
   - **Modular Caddy v2 (`/etc/caddy/sites.d/*.caddy`)**: Full path pass-through (`/<slug>/*` without prefix stripping), fail-closed `caddy validate` staging before reload, and canonical `308` trailing-slash redirects.
   - **Track A (`opl-eval-core`, `127.0.0.1:8800`)**: Shared FastAPI + Vanilla-JS responsive blind survey engine (`< 45 MiB` RSS) supporting 3-file project definitions (`rubric.yaml`, `cases.jsonl`, `raters.csv`), deterministic HMAC arm randomization, 6 question types, zero-dependency safe Markdown rendering (including GFM pipe tables and strict XSS escaping), Tencent Cloud COS XML v5 presigned image/video galleries with zoom lightbox, Magic Link `303` URL cleansing (`Referrer-Policy: no-referrer`), `Path=/<slug>` `HttpOnly` session cookies, per-project SQLite WAL databases, hashed SQLite `admin_sessions` with 12-hour expiry and logout revocation, and `opl_eval_export.v1` JSONL exports.
   - **Track A Media Presigning (Optional COS Direct Egress)**: Configure per-project credentials in `/etc/opl-eval/core-capabilities/<slug>.env` (`EVAL_COS_BUCKET`, `EVAL_COS_REGION`, `EVAL_COS_SECRET_ID`, `EVAL_COS_SECRET_KEY`, optional `EVAL_COS_PREFIX` defaulting to `projects/<slug>/`, `EVAL_COS_HOST`, `EVAL_COS_TTL_SEC`, `EVAL_COS_SESSION_TOKEN`) or process-level `EVAL_COS_*` env vars. Both case-level and arm-level `media_keys` are supported; relative keys are strictly confined under `projects/<slug>/` and fail open cleanly when unconfigured.
   - **Track B (`opl-eval-app-<slug>`, `127.0.0.1:18100-18199`)**: Custom L0-compliant containers running as non-root `1000:1000` with `--read-only` rootfs, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, and isolated `0750` `/srv/opl-eval/data/apps/<slug>:/data` volumes.
3. **Physical Credential Separation & Restricted Deploy Agent (`opl-eval-agent`, `127.0.0.1:8801`)**:
   - `/etc/opl-eval/deploy-tokens/` (`0700 root:root`): Per-project HMAC-SHA256 deploy keys read strictly by `opl-eval-agent` on the host and **never** mounted into `opl-eval-core`.
   - `/etc/opl-eval/admin-tokens/` (`0710 root:1000`): Per-project Track A admin tokens (`0640 root:1000`) mounted read-only into `opl-eval-core`.
   - Bounded per-IP/per-slug token-bucket rate limiting (`429 Too Many Requests` on burst), `±60s` replay window, `<allowed_image>@sha256:<64hex>` allowlist enforcement, non-blocking per-slug single-flight lock (`409 Conflict`), and `< 30s` `/healthz` polling with automatic rollback to the previous healthy digest.

## Running Tests

```bash
pip install -e ".[dev]"
pytest -v
```

## License

Apache License 2.0 (`LICENSE`).
