# Security Policy

## Reporting a Vulnerability

Please report security vulnerabilities privately through GitHub Security Advisories for this repository rather than opening a public issue. Include reproduction steps, affected component (`opl-eval-core`, `opl-eval-agent`, `opl-eval-ctl`, or deployment templates), and potential impact.

## Security & Data Boundaries

- **Zero PHI in Evaluation Payloads**: Only thoroughly de-identified clinical data (free of patient names, IDs, dates of birth, phone numbers, image corner watermarks, and DICOM identity headers) may enter any cloud evaluation instance.
- **Physical Credential Isolation**: Per-project HMAC deploy tokens (`/etc/opl-eval/deploy-tokens/`, `0700 root:root`) are read solely by the host-side `opl-eval-agent` and must never be mounted into `opl-eval-core` or any Track B container.
- **Subpath Session Isolation**: Every evaluation track must issue project-scoped cookies named `eval_<slug>_sid` with `Path=/<slug>; HttpOnly; Secure; SameSite=Lax` and strip Magic Link tokens via `303 See Other` with `Referrer-Policy: no-referrer`.
- **Immutable Container Digests**: Track B deployments require allowlisted image digests (`<allowed_image>@sha256:<64hex>`) and reject mutable tags, cross-project routes, and stale HMAC timestamps (`±60s` replay window).
- **Zero-Disclosure Public Repository**: Never commit private domains, host IPs, project registries, real rater rosters (`raters.csv`), admin/deploy tokens, SQLite databases, or cloud credentials.
