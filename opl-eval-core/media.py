"""Zero-dependency Tencent Cloud COS XML v5 presigned URL generator with strict prefix isolation.

Design invariants:
- Pure Python standard library (zero heavy cloud SDK bloat, keeps Track A container <45 MiB RSS).
- Per-project credential lookup reads `<core_capabilities_dir>/<slug>.env` first (isolated from host
  deploy-tokens and Track B app capabilities), falling back to process-level `EVAL_COS_*` env vars.
- Strict prefix confinement: relative keys are locked under `projects/<slug>/` (or `EVAL_COS_PREFIX`),
  rejecting `..`, backslashes, control characters, query/fragment injection, and cross-project keys.
- Fail-Open when COS credentials are absent: returns `status="unconfigured"` so `/api/state` keeps serving.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import os
import pathlib
import posixpath
import time
from typing import Any
import urllib.parse

IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".bmp"})
VIDEO_EXTS = frozenset({".mp4", ".webm", ".mov"})


@dataclass(frozen=True)
class COSConfig:
    bucket: str
    region: str
    secret_id: str
    secret_key: str
    prefix: str
    host: str
    ttl_sec: int = 900
    session_token: str | None = None


def _parse_env_file(path: pathlib.Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        if s.startswith("export "):
            s = s[len("export ") :].strip()
        k, v = s.split("=", 1)
        key = k.strip()
        val = v.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            out[key] = val
    return out


def _normalize_prefix(raw_prefix: str, slug: str) -> str:
    cleaned = (raw_prefix or f"projects/{slug}/").strip().lstrip("/")
    if not cleaned:
        cleaned = f"projects/{slug}/"
    if not cleaned.endswith("/"):
        cleaned += "/"
    return cleaned


def load_cos_config(
    slug: str,
    *,
    core_capabilities_dir: pathlib.Path | None = None,
) -> COSConfig | None:
    """Load per-project COS credentials from isolated core-capabilities file or EVAL_COS_* env vars."""
    merged: dict[str, str] = {}
    for k in (
        "EVAL_COS_BUCKET",
        "EVAL_COS_REGION",
        "EVAL_COS_SECRET_ID",
        "EVAL_COS_SECRET_KEY",
        "EVAL_COS_PREFIX",
        "EVAL_COS_HOST",
        "EVAL_COS_TTL_SEC",
        "EVAL_COS_SESSION_TOKEN",
    ):
        val = os.environ.get(k)
        if val:
            merged[k] = val

    if core_capabilities_dir is not None:
        env_file = core_capabilities_dir / f"{slug}.env"
        if env_file.is_file():
            file_vals = _parse_env_file(env_file)
            merged.update(file_vals)

    bucket = merged.get("EVAL_COS_BUCKET", "").strip()
    region = merged.get("EVAL_COS_REGION", "").strip()
    secret_id = merged.get("EVAL_COS_SECRET_ID", "").strip()
    secret_key = merged.get("EVAL_COS_SECRET_KEY", "").strip()
    if not (bucket and region and secret_id and secret_key):
        return None

    host = merged.get("EVAL_COS_HOST", "").strip() or f"{bucket}.cos.{region}.myqcloud.com"
    prefix = _normalize_prefix(merged.get("EVAL_COS_PREFIX", ""), slug)
    raw_ttl = merged.get("EVAL_COS_TTL_SEC", "900").strip()
    try:
        ttl_sec = int(raw_ttl)
    except ValueError:
        ttl_sec = 900
    ttl_sec = max(60, min(ttl_sec, 3600))
    session_token = merged.get("EVAL_COS_SESSION_TOKEN", "").strip() or None

    return COSConfig(
        bucket=bucket,
        region=region,
        secret_id=secret_id,
        secret_key=secret_key,
        prefix=prefix,
        host=host,
        ttl_sec=ttl_sec,
        session_token=session_token,
    )


def _infer_media_kind(ref: str) -> str:
    parsed = urllib.parse.urlsplit(ref)
    target = parsed.path if parsed.scheme else ref
    ext = posixpath.splitext(target)[1].lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    return "file"


def _extract_label(ref: str) -> str:
    parsed = urllib.parse.urlsplit(ref)
    target = parsed.path if parsed.scheme else ref
    name = posixpath.basename(target.rstrip("/"))
    return urllib.parse.unquote(name) if name else ref


def _rfc3986_quote(value: str, safe: str = "") -> str:
    return urllib.parse.quote(value, safe=safe)


def presign_cos_get_url(
    config: COSConfig,
    object_key: str,
    *,
    now_sec: int | None = None,
) -> str:
    """Compute Tencent Cloud COS XML v5 pre-signed GET URL per official spec.

    Reference:
    - KeyTime = "<start>;<end>"
    - SignKey = HMAC-SHA1(SecretKey, KeyTime).hexdigest()
    - HttpString = "get\\n<decoded UriPathname>\\n<HttpParameters>\\n<HttpHeaders>\\n"
    - StringToSign = "sha1\\n<KeyTime>\\n<SHA1(HttpString)>\\n"
    - Signature = HMAC-SHA1(SignKey, StringToSign).hexdigest()
    """
    now = int(time.time()) if now_sec is None else int(now_sec)
    start_ts = now - 60
    end_ts = now + config.ttl_sec
    key_time = f"{start_ts};{end_ts}"

    uri_pathname = "/" + object_key.lstrip("/")
    sign_key = hmac.new(
        config.secret_key.encode("utf-8"),
        key_time.encode("utf-8"),
        hashlib.sha1,
    ).hexdigest()

    headers_map = {"host": config.host}
    header_keys = sorted(headers_map.keys())
    http_headers = "&".join(
        f"{_rfc3986_quote(k.lower())}={_rfc3986_quote(headers_map[k])}" for k in header_keys
    )
    q_header_list = ";".join(k.lower() for k in header_keys)

    params_map: dict[str, str] = {}
    if config.session_token:
        params_map["x-cos-security-token"] = config.session_token
    param_keys = sorted(params_map.keys())
    http_params = "&".join(
        f"{_rfc3986_quote(k.lower())}={_rfc3986_quote(params_map[k])}" for k in param_keys
    )
    q_url_param_list = ";".join(k.lower() for k in param_keys)

    http_string = f"get\n{uri_pathname}\n{http_params}\n{http_headers}\n"
    http_sha1 = hashlib.sha1(http_string.encode("utf-8")).hexdigest()
    string_to_sign = f"sha1\n{key_time}\n{http_sha1}\n"
    signature = hmac.new(
        sign_key.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha1,
    ).hexdigest()

    query_parts = [
        ("q-sign-algorithm", "sha1"),
        ("q-ak", config.secret_id),
        ("q-sign-time", key_time),
        ("q-key-time", key_time),
        ("q-header-list", q_header_list),
        ("q-url-param-list", q_url_param_list),
        ("q-signature", signature),
    ]
    if config.session_token:
        query_parts.append(("x-cos-security-token", config.session_token))

    encoded_path = _rfc3986_quote(uri_pathname, safe="/")
    query_str = "&".join(f"{k}={_rfc3986_quote(v)}" for k, v in query_parts)
    return f"https://{config.host}{encoded_path}?{query_str}"


def _is_unsafe_raw_ref(raw_ref: str) -> bool:
    if not raw_ref or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_ref):
        return True
    if "\\" in raw_ref:
        return True
    return False


def _validate_and_confine_key(raw_key: str, allowed_prefix: str) -> str | None:
    if _is_unsafe_raw_ref(raw_key) or "?" in raw_key or "#" in raw_key:
        return None
    stripped = raw_key.lstrip("/")
    if not stripped:
        return None
    # Reject explicit parent traversal segments before or after normalization.
    if any(seg in (".", "..") for seg in stripped.split("/")):
        return None
    if stripped.startswith("projects/") and not stripped.startswith(allowed_prefix):
        return None
    if stripped.startswith(allowed_prefix):
        candidate = stripped
    else:
        candidate = f"{allowed_prefix}{stripped}"
    normalized = posixpath.normpath(candidate)
    if normalized.startswith("../") or normalized == ".." or not normalized.startswith(allowed_prefix):
        return None
    return normalized


def resolve_project_media_items(
    slug: str,
    media_keys: list[str] | None,
    *,
    core_capabilities_dir: pathlib.Path | None = None,
    now_sec: int | None = None,
) -> list[dict[str, Any]]:
    """Resolve case/arm media keys into safe direct HTTPS URLs or COS presigned GET URLs."""
    if not media_keys:
        return []

    cos_cfg = load_cos_config(slug, core_capabilities_dir=core_capabilities_dir)
    default_prefix = cos_cfg.prefix if cos_cfg is not None else _normalize_prefix("", slug)
    items: list[dict[str, Any]] = []

    for raw in media_keys:
        ref = str(raw or "").strip()
        if not ref:
            continue
        kind = _infer_media_kind(ref)
        label = _extract_label(ref)

        if _is_unsafe_raw_ref(ref):
            items.append({"key": ref, "kind": kind, "label": label, "url": None, "status": "invalid_key"})
            continue

        lower = ref.lower()
        if "://" in ref:
            if lower.startswith("https://"):
                parsed = urllib.parse.urlsplit(ref)
                if parsed.netloc and not any(ch.isspace() for ch in ref):
                    items.append({"key": ref, "kind": kind, "label": label, "url": ref, "status": "ok"})
                    continue
            items.append({"key": ref, "kind": kind, "label": label, "url": None, "status": "invalid_key"})
            continue

        if lower.startswith(("javascript:", "data:", "vbscript:", "file:", "http:")):
            items.append({"key": ref, "kind": kind, "label": label, "url": None, "status": "invalid_key"})
            continue

        confined = _validate_and_confine_key(ref, default_prefix)
        if confined is None:
            items.append({"key": ref, "kind": kind, "label": label, "url": None, "status": "invalid_key"})
            continue

        if cos_cfg is None:
            items.append({"key": confined, "kind": kind, "label": label, "url": None, "status": "unconfigured"})
            continue

        url = presign_cos_get_url(cos_cfg, confined, now_sec=now_sec)
        items.append({"key": confined, "kind": kind, "label": label, "url": url, "status": "ok"})

    return items
