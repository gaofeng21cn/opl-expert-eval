"""End-to-end tests for deploy/backup.sh (online SQLite hot-backup + PRAGMA quick_check + AES-256-CBC round-trip)
and deploy/opl-eval-telemetry.py (host push payload & 26h/36h backup staleness alerts).
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import pathlib
import sqlite3
import subprocess
import tarfile
import time

_REPO = pathlib.Path(__file__).resolve().parent.parent
_TEL_PATH = _REPO / "deploy" / "opl-eval-telemetry.py"
_TEL_LOADER = importlib.machinery.SourceFileLoader("opl_eval_tel_mod", str(_TEL_PATH))
_TEL_SPEC = importlib.util.spec_from_loader("opl_eval_tel_mod", _TEL_LOADER)
assert _TEL_SPEC is not None
tel_mod = importlib.util.module_from_spec(_TEL_SPEC)
_TEL_LOADER.exec_module(tel_mod)


def test_backup_sh_encrypt_and_decrypt_restore_roundtrip(tmp_path: pathlib.Path) -> None:
    data_root = tmp_path / "data"
    etc_dir = tmp_path / "etc"
    state_root = tmp_path / "state"
    out_dir = tmp_path / "offsite"
    (data_root / "core" / "sample-survey").mkdir(parents=True)
    etc_dir.mkdir(parents=True)

    db_path = data_root / "core" / "sample-survey" / "eval.sqlite"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("CREATE TABLE submissions(id INTEGER PRIMARY KEY, val TEXT);")
    conn.execute("INSERT INTO submissions(val) VALUES ('CASE_0001_VERIFIED');")
    conn.commit()
    conn.close()

    (etc_dir / "registry.json").write_text('{"schema":"opl_eval_registry.v1","projects":[]}\n', encoding="utf-8")
    key_file = etc_dir / "backup.key"
    key_file.write_text("offline-test-passphrase-never-committed\n", encoding="utf-8")
    os.chmod(key_file, 0o600)

    env = dict(os.environ)
    env.update(
        {
            "EVAL_DATA_ROOT": str(data_root),
            "EVAL_ETC_DIR": str(etc_dir),
            "EVAL_STATE_ROOT": str(state_root),
            "EVAL_BACKUP_KEY_FILE": str(key_file),
            "EVAL_BACKUP_DEST": str(out_dir),
        }
    )
    proc = subprocess.run(
        ["bash", str(_REPO / "deploy" / "backup.sh")],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    receipt = json.loads(proc.stdout.strip())
    assert receipt["ok"] is True
    assert receipt["quick_check"] == "ok"
    assert receipt["sqlite_checked"] == 1

    enc_path = pathlib.Path(receipt["gcs_uri"])
    assert enc_path.is_file()

    dec_tar = tmp_path / "decrypted.tar.gz"
    subprocess.run(
        [
            "openssl",
            "enc",
            "-d",
            "-aes-256-cbc",
            "-pbkdf2",
            "-iter",
            "200000",
            "-md",
            "sha256",
            "-pass",
            f"file:{key_file}",
            "-in",
            str(enc_path),
            "-out",
            str(dec_tar),
        ],
        check=True,
        timeout=15,
    )
    extract_dir = tmp_path / "restored"
    with tarfile.open(dec_tar, "r:gz") as tf:
        tf.extractall(extract_dir, filter="data")

    restored_dbs = list(extract_dir.rglob("eval.sqlite"))
    assert len(restored_dbs) >= 1
    rconn = sqlite3.connect(str(restored_dbs[0]))
    assert rconn.execute("PRAGMA quick_check;").fetchone()[0] == "ok"
    assert rconn.execute("SELECT val FROM submissions").fetchone()[0] == "CASE_0001_VERIFIED"
    rconn.close()


def test_telemetry_payload_and_backup_staleness_alerts(tmp_path: pathlib.Path) -> None:
    reg_file = tmp_path / "registry.json"
    reg_file.write_text(
        json.dumps(
            {
                "schema": "opl_eval_registry.v1",
                "projects": [
                    {
                        "slug": "sample-survey",
                        "track": "survey",
                        "status": "active",
                    },
                    {
                        "slug": "sample-app",
                        "track": "app",
                        "port": 18101,
                        "status": "active",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    state_root = tmp_path / "state"
    (state_root / "health").mkdir(parents=True)
    (state_root / "health" / "last-backup-ok.json").write_text(
        json.dumps({"ts": "2026-12-24T00:00:00Z", "epoch_sec": int(time.time()) - 60}),
        encoding="utf-8",
    )

    snap = tel_mod.build_snapshot(
        host_id="eval-host-01",
        region="ap-east",
        registry_path=reg_file,
        state_root=state_root,
        probe_runner=lambda name, url: (name, {"ok": True, "code": 200, "ms": 3}),
    )
    assert snap["hostId"] == "eval-host-01"
    assert snap["region"] == "ap-east"
    assert set(snap["probes"].keys()) == {
        "opl-eval-core",
        "opl-eval-agent",
        "project:sample-survey",
        "project:sample-app",
    }
    assert snap["backup"]["present"] is True

    (state_root / "health" / "last-backup-ok.json").write_text(
        json.dumps({"ts": "2026-12-22T00:00:00Z", "epoch_sec": int(time.time()) - int(37 * 3600)}),
        encoding="utf-8",
    )
    snap_stale = tel_mod.build_snapshot(
        host_id="eval-host-01",
        region="ap-east",
        registry_path=reg_file,
        state_root=state_root,
        probe_runner=lambda name, url: (name, {"ok": True, "code": 200, "ms": 3}),
    )
    assert "backup:stale_36h" in snap_stale["alerts"]
    assert snap_stale["verdict"] == "ALERT"


def test_collect_containers_skips_stats_when_stopped_and_collects_when_running(monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_stopped(argv: list[str], timeout_sec: float) -> tuple[int, str, str]:
        calls.append(argv)
        if argv[:2] == ["docker", "ps"]:
            return 0, "stopped-box\texited\n", ""
        if argv[:2] == ["docker", "inspect"]:
            return (
                0,
                json.dumps([{"Name": "/stopped-box", "State": {"Running": False}, "RestartCount": 1}]),
                "",
            )
        raise AssertionError(f"unexpected call: {argv}")

    monkeypatch.setattr(tel_mod, "run_bounded", fake_stopped)
    stopped = tel_mod.collect_containers()
    assert stopped["stopped-box"]["running"] is False
    assert stopped["stopped-box"]["restarts"] == 1
    assert not any(c[:2] == ["docker", "stats"] for c in calls)

    calls.clear()

    def fake_running(argv: list[str], timeout_sec: float) -> tuple[int, str, str]:
        calls.append(argv)
        if argv[:2] == ["docker", "ps"]:
            return 0, "web\trunning\n", ""
        if argv[:2] == ["docker", "inspect"]:
            return (
                0,
                json.dumps(
                    [{"Name": "/web", "State": {"Running": True, "Health": {"Status": "healthy"}}, "RestartCount": 0}]
                ),
                "",
            )
        if argv[:2] == ["docker", "stats"]:
            return 0, json.dumps({"Name": "web", "MemUsage": "128MiB / 512MiB", "CPUPerc": "2.5%"}), ""
        raise AssertionError(f"unexpected call: {argv}")

    monkeypatch.setattr(tel_mod, "run_bounded", fake_running)
    running = tel_mod.collect_containers()
    assert running["web"]["running"] is True
    assert running["web"]["health"] == "healthy"
    assert running["web"]["memMib"] == 128.0
    assert running["web"]["memLimitMib"] == 512.0
    assert running["web"]["cpuPct"] == 2.5
    assert any(c[:2] == ["docker", "stats"] for c in calls)
