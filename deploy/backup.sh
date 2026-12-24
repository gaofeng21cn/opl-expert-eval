#!/usr/bin/env bash
# /opt/opl-eval/backup.sh — Daily low-priority online SQLite hot-backup & AES-256-CBC GCS offsite uploader
# Invoked by opl-eval-backup.timer under: nice -n 19 ionice -c3
set -euo pipefail

# Self-renice if invoked manually so interactive workloads and Caddy/wstunnel stay unaffected
renice -n 19 -p $$ >/dev/null 2>&1 || true
ionice -c 3 -p $$ >/dev/null 2>&1 || true

if [ -f /etc/opl-eval/backup.env ]; then
  set -a
  # shellcheck disable=SC1091
  . /etc/opl-eval/backup.env
  set +a
fi

export EVAL_HOST_ID="${EVAL_HOST_ID:-opl-eval-host}"
export EVAL_DATA_ROOT="${EVAL_DATA_ROOT:-/srv/opl-eval/data}"
export EVAL_ETC_DIR="${EVAL_ETC_DIR:-/etc/opl-eval}"
export EVAL_STATE_ROOT="${EVAL_STATE_ROOT:-/var/lib/opl-eval}"
export EVAL_BACKUP_KEY_FILE="${EVAL_BACKUP_KEY_FILE:-/etc/opl-eval/backup.key}"
export EVAL_GCP_SA_KEY_FILE="${EVAL_GCP_SA_KEY_FILE:-/etc/opl-eval/gcp-backup-writer.json}"
export EVAL_BACKUP_DEST="${EVAL_BACKUP_DEST:-/var/backups/opl-eval}"

exec python3 - <<'PY'
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import pathlib
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def atomic_write_json(path: pathlib.Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}.{secrets.token_hex(4)}")
    data = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def run_cmd(argv: list[str], timeout_sec: float, stdin_bytes: bytes | None = None) -> tuple[int, bytes, bytes]:
    proc = subprocess.Popen(
        argv,
        shell=False,
        stdin=subprocess.PIPE if stdin_bytes is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        out, err = proc.communicate(input=stdin_bytes, timeout=timeout_sec)
        return int(proc.returncode or 0), out, err
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, 15)
        except ProcessLookupError:
            pass
        try:
            out, err = proc.communicate(timeout=2.0)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, 9)
            except ProcessLookupError:
                pass
            out, err = proc.communicate()
        return 124, out, err + b"\n[TIMEOUT]"


def is_sqlite_file(path: pathlib.Path) -> bool:
    if not path.is_file():
        return False
    try:
        with path.open("rb") as f:
            return f.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def hot_backup_and_check(src_db: pathlib.Path, dst_db: pathlib.Path) -> str:
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{src_db}?mode=ro", uri=True, timeout=10.0)
    dst = sqlite3.connect(str(dst_db), timeout=10.0)
    try:
        src.execute("PRAGMA busy_timeout=5000;")
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    chk = sqlite3.connect(f"file:{dst_db}?mode=ro", uri=True, timeout=5.0)
    try:
        rows = chk.execute("PRAGMA quick_check;").fetchall()
        verdict = ";".join(str(r[0]) for r in rows).strip()
    finally:
        chk.close()
    if verdict.lower() != "ok":
        raise RuntimeError(f"PRAGMA quick_check failed for {src_db}: {verdict}")
    return "ok"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def mint_gcs_access_token(sa_file: pathlib.Path, tmp_dir: pathlib.Path) -> str:
    sa = json.loads(sa_file.read_text(encoding="utf-8"))
    now = int(time.time())
    hdr = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    claims = b64url(
        json.dumps(
            {
                "iss": sa["client_email"],
                "scope": "https://www.googleapis.com/auth/devstorage.read_write",
                "aud": sa.get("token_uri", "https://oauth2.googleapis.com/token"),
                "iat": now,
                "exp": now + 3600,
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{hdr}.{claims}".encode("ascii")
    pem_path = tmp_dir / "sa_key.pem"
    fd = os.open(str(pem_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(sa["private_key"].encode("utf-8"))
    try:
        rc, sig_bytes, err = run_cmd(["openssl", "dgst", "-sha256", "-sign", str(pem_path)], 10.0, signing_input)
    finally:
        pem_path.unlink(missing_ok=True)
    if rc != 0:
        raise RuntimeError(f"Failed signing GCP SA JWT: {err.decode('utf-8', 'replace')}")

    jwt_assertion = f"{hdr}.{claims}.{b64url(sig_bytes)}"
    form = urllib.parse.urlencode(
        {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": jwt_assertion}
    ).encode("utf-8")
    req = urllib.request.Request(
        sa.get("token_uri", "https://oauth2.googleapis.com/token"),
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "opl-eval-backup/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15.0) as resp:
        tok_obj = json.loads(resp.read().decode("utf-8"))
    token = str(tok_obj.get("access_token") or "")
    if not token:
        raise RuntimeError("Empty access_token from Google OAuth2")
    return token


def upload_to_gcs(enc_path: pathlib.Path, gs_dest: str, sa_file: pathlib.Path, tmp_dir: pathlib.Path) -> dict:
    without_scheme = gs_dest[len("gs://") :].strip("/")
    if "/" in without_scheme:
        bucket, prefix = without_scheme.split("/", 1)
        object_name = f"{prefix.rstrip('/')}/{enc_path.name}"
    else:
        bucket = without_scheme
        object_name = enc_path.name

    enc_bytes = enc_path.read_bytes()
    expected_size = len(enc_bytes)
    expected_md5 = base64.b64encode(hashlib.md5(enc_bytes).digest()).decode("ascii")
    token = mint_gcs_access_token(sa_file, tmp_dir)

    quoted_name = urllib.parse.quote(object_name, safe="")
    url = f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o?uploadType=media&name={quoted_name}"
    req = urllib.request.Request(
        url,
        data=enc_bytes,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream",
            "Content-Length": str(expected_size),
            "User-Agent": "opl-eval-backup/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120.0) as resp:
        meta = json.loads(resp.read().decode("utf-8"))
        if resp.status not in (200, 201):
            raise RuntimeError(f"Unexpected GCS upload status {resp.status}")

    remote_size = int(meta.get("size", -1))
    remote_md5 = str(meta.get("md5Hash", ""))
    if remote_size != expected_size or remote_md5 != expected_md5:
        raise RuntimeError(
            f"GCS integrity mismatch: size {remote_size}!={expected_size} or md5 {remote_md5}!={expected_md5}"
        )
    return {
        "gcs_uri": f"gs://{bucket}/{object_name}",
        "size_bytes": remote_size,
        "md5_verified": True,
        "generation": str(meta.get("generation", "")),
    }


def main() -> int:
    data_root = pathlib.Path(os.environ["EVAL_DATA_ROOT"])
    etc_dir = pathlib.Path(os.environ["EVAL_ETC_DIR"])
    state_root = pathlib.Path(os.environ["EVAL_STATE_ROOT"])
    key_file = pathlib.Path(os.environ["EVAL_BACKUP_KEY_FILE"])
    sa_file = pathlib.Path(os.environ["EVAL_GCP_SA_KEY_FILE"])
    dest = os.environ["EVAL_BACKUP_DEST"].strip()

    health_dir = state_root / "health"
    ok_marker = health_dir / "last-backup-ok.json"
    alert_marker = health_dir / "backup-alert.json"
    now = utc_now()
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    iso_ts = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        if not key_file.is_file():
            raise RuntimeError(f"Missing encryption key file: {key_file}")

        checked_dbs: list[dict[str, str]] = []
        with tempfile.TemporaryDirectory(prefix="opl-eval-backup-") as tmp:
            tmp_dir = pathlib.Path(tmp)
            stage = tmp_dir / f"opl-eval-backup-{stamp}"
            (stage / "sqlite-snapshots").mkdir(parents=True, exist_ok=True)
            (stage / "data").mkdir(parents=True, exist_ok=True)
            (stage / "etc").mkdir(parents=True, exist_ok=True)

            # 1. Scan all Track A & Track B SQLite databases, perform online .backup + PRAGMA quick_check
            if data_root.is_dir():
                for item in sorted(data_root.rglob("*")):
                    if "media-cache" in item.parts or item.name.endswith(("-wal", "-shm")):
                        continue
                    rel = item.relative_to(data_root)
                    if item.is_dir():
                        (stage / "data" / rel).mkdir(parents=True, exist_ok=True)
                    elif is_sqlite_file(item):
                        snap_dst = stage / "sqlite-snapshots" / rel
                        verdict = hot_backup_and_check(item, snap_dst)
                        shutil.copy2(snap_dst, stage / "data" / rel)
                        checked_dbs.append({"db": str(rel), "quick_check": verdict})
                    elif item.is_file():
                        dst_f = stage / "data" / rel
                        dst_f.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(item, dst_f)

            # 2. Include /etc/opl-eval configs (excluding backup.key and GCP SA key themselves)
            if etc_dir.is_dir():
                for item in sorted(etc_dir.rglob("*")):
                    if item.name in ("backup.key", "gcp-backup-writer.json") or item.name.startswith(".routes.d.staging"):
                        continue
                    rel = item.relative_to(etc_dir)
                    dst_e = stage / "etc" / rel
                    if item.is_dir():
                        dst_e.mkdir(parents=True, exist_ok=True)
                    elif item.is_file():
                        dst_e.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(item, dst_e)

            caddy_main = pathlib.Path("/etc/caddy/Caddyfile")
            if caddy_main.is_file() and os.access(caddy_main, os.R_OK):
                shutil.copy2(caddy_main, stage / "etc" / "host-Caddyfile")
            caddy_sites = pathlib.Path("/etc/caddy/sites.d")
            if caddy_sites.is_dir() and os.access(caddy_sites, os.R_OK):
                shutil.copytree(caddy_sites, stage / "etc" / "caddy-sites.d", dirs_exist_ok=True)

            manifest = {
                "host": os.environ.get("EVAL_HOST_ID", "opl-eval-host"),
                "created_at": iso_ts,
                "sqlite_databases_checked": len(checked_dbs),
                "sqlite_checks": checked_dbs,
                "all_quick_check_ok": True,
            }
            (stage / "backup-manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )

            tar_file = tmp_dir / f"backup-{stamp}.tar.gz"
            with tarfile.open(tar_file, "w:gz") as tf:
                tf.add(stage, arcname=stage.name)

            enc_file = tmp_dir / f"backup-{stamp}.tar.gz.enc"
            rc, _, err = run_cmd(
                [
                    "openssl",
                    "enc",
                    "-aes-256-cbc",
                    "-pbkdf2",
                    "-iter",
                    "200000",
                    "-md",
                    "sha256",
                    "-salt",
                    "-pass",
                    f"file:{key_file}",
                    "-in",
                    str(tar_file),
                    "-out",
                    str(enc_file),
                ],
                120.0,
            )
            if rc != 0:
                raise RuntimeError(f"OpenSSL AES-256-CBC encryption failed: {err.decode('utf-8', 'replace')}")

            enc_sha256 = hashlib.sha256(enc_file.read_bytes()).hexdigest()
            if dest.startswith("gs://"):
                receipt = upload_to_gcs(enc_file, dest, sa_file, tmp_dir)
            else:
                dest_dir = pathlib.Path(dest)
                dest_dir.mkdir(parents=True, exist_ok=True)
                out_file = dest_dir / enc_file.name
                shutil.copy2(enc_file, out_file)
                os.chmod(out_file, 0o600)
                if hashlib.sha256(out_file.read_bytes()).hexdigest() != enc_sha256:
                    raise RuntimeError("Local backup SHA-256 readback mismatch")
                receipt = {"gcs_uri": str(out_file), "size_bytes": out_file.stat().st_size, "md5_verified": True}

        # Advance last-backup-ok watermark ONLY after encryption + upload verification succeed (SM-R3)
        ok_payload = {
            "ok": True,
            "ts": iso_ts,
            "epoch_sec": int(now.timestamp()),
            "quick_check": "ok",
            "sqlite_checked": len(checked_dbs),
            "sqlite_details": checked_dbs,
            "archive_sha256": enc_sha256,
            **receipt,
        }
        atomic_write_json(ok_marker, ok_payload)
        alert_marker.unlink(missing_ok=True)
        print(json.dumps(ok_payload, ensure_ascii=False))
        return 0
    except Exception as exc:
        # Never advance last-backup-ok.json on failure
        err_payload = {"ok": False, "ts": iso_ts, "error": str(exc)}
        atomic_write_json(alert_marker, err_payload)
        print(json.dumps(err_payload, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
PY
