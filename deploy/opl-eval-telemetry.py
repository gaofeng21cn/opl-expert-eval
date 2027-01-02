#!/usr/bin/env python3
"""5-minute host, Docker, active project healthz, and backup freshness telemetry collector for OPL Eval.

Emits structured host, container, loopback probe, and backup freshness metrics to local JSONL and optional HTTP ingest.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import os
import pathlib
import random
import re
import secrets
import subprocess
import time
from typing import Any
import urllib.error
import urllib.request

DEFAULT_REGISTRY_PATH = "/etc/opl-eval/registry.json"
DEFAULT_STATE_ROOT = "/var/lib/opl-eval"
DEFAULT_METRICS_PATH = "/var/log/opl-eval-metrics.jsonl"

BACKUP_DEGRADED_HOURS = 26.0
BACKUP_ALERT_HOURS = 36.0
MEM_WARN_MIB = 350.0
DISK_SWAP_WARN_MIB = 128.0
DISK_FREE_LOW_GIB = 6.0

LOOPBACK_HOST = "127.0.0.1"
HTTP_SCHEME = "http"

_BBR_BW_RE = re.compile(r"bbr:\([^)]*bw:(\d+(?:\.\d+)?)([KMG]?bps)")
_SIZE_UNITS: tuple[tuple[str, float], ...] = (
    ("GiB", 1024.0),
    ("MiB", 1.0),
    ("KiB", 1.0 / 1024.0),
    ("GB", 1000.0**3 / (1024.0**2)),
    ("MB", 1000.0**2 / (1024.0**2)),
    ("kB", 1000.0 / (1024.0**2)),
    ("KB", 1000.0 / (1024.0**2)),
    ("B", 1.0 / (1024.0**2)),
)


def _read_text_optional(path: pathlib.Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def atomic_write_json(path: pathlib.Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}.{secrets.token_hex(4)}")
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def run_bounded(argv: list[str], timeout_sec: float) -> tuple[int, str, str]:
    try:
        proc = subprocess.Popen(
            argv,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        return 127, "", str(exc)
    try:
        out, err = proc.communicate(timeout=timeout_sec)
        return int(proc.returncode or 0), out, err
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, 15)
        except ProcessLookupError:
            pass
        try:
            out, err = proc.communicate(timeout=1.5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, 9)
            except ProcessLookupError:
                pass
            out, err = proc.communicate()
        return 124, out, err


def parse_size_to_mib(raw: str) -> float:
    text = raw.strip()
    for suffix, mult in _SIZE_UNITS:
        if text.endswith(suffix):
            try:
                return round(float(text[: -len(suffix)].strip()) * mult, 2)
            except ValueError:
                return 0.0
    return 0.0


def parse_meminfo(text: str) -> dict[str, float]:
    vals: dict[str, int] = {}
    for line in text.splitlines():
        parts = line.split(":", 1)
        if len(parts) == 2:
            try:
                vals[parts[0].strip()] = int(parts[1].strip().split()[0])
            except ValueError:
                pass
    tot = round(vals.get("MemTotal", 0) / 1024.0, 1)
    avail = round(vals.get("MemAvailable", vals.get("MemFree", 0)) / 1024.0, 1)
    return {
        "memTotalMib": tot,
        "memAvailableMib": avail,
        "memUsedMib": round(max(0.0, tot - avail), 1),
    }


def parse_swaps(text: str) -> dict[str, float]:
    zram_kb = 0
    disk_kb = 0
    for idx, line in enumerate(text.splitlines()):
        if idx == 0 and line.startswith("Filename"):
            continue
        cols = line.split()
        if len(cols) >= 4:
            try:
                used = int(cols[3])
            except ValueError:
                continue
            if "zram" in cols[0]:
                zram_kb += used
            else:
                disk_kb += used
    return {
        "zramUsedMib": round(zram_kb / 1024.0, 1),
        "diskSwapUsedMib": round(disk_kb / 1024.0, 1),
    }


def parse_psi_avg300(path: pathlib.Path) -> float:
    text = _read_text_optional(path)
    if text is None:
        return 0.0
    for line in text.splitlines():
        if line.startswith("some "):
            for tok in line.split():
                if tok.startswith("avg300="):
                    try:
                        return round(float(tok.split("=", 1)[1]), 3)
                    except ValueError:
                        return 0.0
    return 0.0


def detect_iface() -> str:
    text = _read_text_optional(pathlib.Path("/proc/net/route"))
    if text is None:
        return "eth0"
    for line in text.splitlines()[1:]:
        cols = line.split()
        if len(cols) >= 4 and cols[1] == "00000000":
            return cols[0].strip() or "eth0"
    return "eth0"


def collect_network(state_path: pathlib.Path) -> dict[str, Any]:
    iface = detect_iface()
    rx_b, tx_b = 0, 0
    dev_text = _read_text_optional(pathlib.Path("/proc/net/dev"))
    if dev_text is not None:
        for line in dev_text.splitlines():
            if ":" in line:
                name, rest = line.split(":", 1)
                if name.strip() == iface:
                    cols = rest.split()
                    if len(cols) >= 9:
                        rx_b, tx_b = int(cols[0]), int(cols[8])

    out_segs, ret_segs, estab = 0, 0, 0
    snmp_text = _read_text_optional(pathlib.Path("/proc/net/snmp"))
    if snmp_text is not None:
        hdr: list[str] | None = None
        for line in snmp_text.splitlines():
            if line.startswith("Tcp:"):
                cols = line.split()
                if hdr is None:
                    hdr = cols
                else:
                    mp = dict(zip(hdr, cols))
                    out_segs = int(mp.get("OutSegs", 0))
                    ret_segs = int(mp.get("RetransSegs", 0))
                    estab = int(mp.get("CurrEstab", 0))

    rc, ss_out, _ = run_bounded(["ss", "-tinH", "state", "established"], 4.0)
    max_send_q = 0
    congested = 0
    bbr_rates: list[float] = []
    ss_estab = 0
    if rc == 0:
        for raw_ln in ss_out.splitlines():
            if not raw_ln.strip():
                continue
            if not raw_ln[0].isspace():
                cols = raw_ln.split()
                if len(cols) >= 4:
                    ss_estab += 1
                    try:
                        sq = int(cols[1])
                        max_send_q = max(max_send_q, sq)
                        if sq >= 1_048_576:
                            congested += 1
                    except ValueError:
                        pass
            else:
                m = _BBR_BW_RE.search(raw_ln)
                if m:
                    val, unit = float(m.group(1)), m.group(2).lower()
                    mult = 0.001 if unit == "kbps" else (1.0 if unit == "mbps" else (1000.0 if unit == "gbps" else 1e-6))
                    bbr_rates.append(round(val * mult, 2))

    now_ts = time.time()
    prev: dict[str, Any] = {}
    prev_text = _read_text_optional(state_path)
    if prev_text is not None:
        try:
            prev = json.loads(prev_text)
        except Exception:
            prev = {}

    rx_mbps: float | None = None
    tx_mbps: float | None = None
    retrans_pct: float | None = None
    if isinstance(prev.get("ts"), (int, float)):
        dt_s = now_ts - float(prev["ts"])
        if 10.0 <= dt_s <= 3600.0:
            prx, ptx = int(prev.get("rxBytes", 0)), int(prev.get("txBytes", 0))
            drx = rx_b - prx if rx_b >= prx else rx_b
            dtx = tx_b - ptx if tx_b >= ptx else tx_b
            rx_mbps = round((drx * 8.0) / dt_s / 1_000_000.0, 2)
            tx_mbps = round((dtx * 8.0) / dt_s / 1_000_000.0, 2)
            pout, pret = int(prev.get("tcpOutSegs", 0)), int(prev.get("tcpRetransSegs", 0))
            dout = out_segs - pout if out_segs >= pout else out_segs
            dret = ret_segs - pret if ret_segs >= pret else ret_segs
            if dout >= 100:
                retrans_pct = round((dret / dout) * 100.0, 2)
            elif dret < 20:
                retrans_pct = 0.0

    atomic_write_json(
        state_path,
        {
            "ts": now_ts,
            "rxBytes": rx_b,
            "txBytes": tx_b,
            "tcpOutSegs": out_segs,
            "tcpRetransSegs": ret_segs,
        },
    )

    return {
        "iface": iface,
        "rxBytes": rx_b,
        "txBytes": tx_b,
        "rxMbps": rx_mbps,
        "txMbps": tx_mbps,
        "tcpOutSegs": out_segs,
        "tcpRetransSegs": ret_segs,
        "tcpRetransPct": retrans_pct,
        "tcpEstab": max(estab, ss_estab),
        "maxSendQBytes": max_send_q,
        "congestedSockets": congested,
        "minBbrBwMbps": min(bbr_rates) if bbr_rates else None,
    }


def collect_containers() -> dict[str, dict[str, Any]]:
    containers: dict[str, dict[str, Any]] = {}
    rc, ps_raw, _ = run_bounded(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.State}}"], 5.0)
    if rc != 0:
        return containers
    names: list[str] = []
    has_running = False
    for line in ps_raw.splitlines():
        row = line.strip()
        if not row:
            continue
        if "\t" in row:
            cname, cstate = row.split("\t", 1)
            cname = cname.strip()
            if cstate.strip().lower() in {"running", "restarting"}:
                has_running = True
        else:
            cname = row
            has_running = True
        if cname:
            names.append(cname)
    if not names:
        return containers

    # Run docker inspect and docker stats concurrently; skip stats when no container is running.
    if has_running:
        with ThreadPoolExecutor(max_workers=2) as pool:
            insp_fut = pool.submit(run_bounded, ["docker", "inspect", *names], 6.0)
            stats_fut = pool.submit(
                run_bounded, ["docker", "stats", "--no-stream", "--format", "{{json .}}"], 8.0
            )
            rc_i, insp_raw, _ = insp_fut.result()
            rc_s, stats_raw, _ = stats_fut.result()
    else:
        rc_i, insp_raw, _ = run_bounded(["docker", "inspect", *names], 6.0)
        rc_s, stats_raw = 1, ""

    if rc_i == 0:
        try:
            for item in json.loads(insp_raw):
                cname = str(item.get("Name", "")).lstrip("/")
                st = item.get("State") or {}
                hlth = (st.get("Health") or {}).get("Status", "none")
                containers[cname] = {
                    "running": bool(st.get("Running", False)),
                    "health": str(hlth),
                    "restarts": int(item.get("RestartCount", 0)),
                    "oomKilled": bool(st.get("OOMKilled", False)),
                    "memMib": 0.0,
                    "memLimitMib": 0.0,
                    "cpuPct": 0.0,
                }
        except Exception:
            pass

    if rc_s == 0:
        for ln in stats_raw.splitlines():
            if not ln.strip():
                continue
            try:
                row = json.loads(ln)
            except Exception:
                continue
            cname = str(row.get("Name") or "").strip()
            if cname not in containers:
                continue
            usage = str(row.get("MemUsage") or "")
            if "/" in usage:
                u_part, l_part = usage.split("/", 1)
                containers[cname]["memMib"] = parse_size_to_mib(u_part)
                containers[cname]["memLimitMib"] = parse_size_to_mib(l_part)
            try:
                containers[cname]["cpuPct"] = round(float(str(row.get("CPUPerc") or "0%").rstrip("%")), 2)
            except ValueError:
                pass
    return containers


def loopback_url(port: int, path: str) -> str:
    return f"{HTTP_SCHEME}://{LOOPBACK_HOST}:{port}{path}"


def probe_http(name: str, url: str) -> tuple[str, dict[str, Any]]:
    started = time.monotonic()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "opl-eval-telemetry/1.0"})
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            ms = int(round((time.monotonic() - started) * 1000))
            return name, {"ok": 200 <= resp.status < 400, "code": resp.status, "ms": ms}
    except urllib.error.HTTPError as he:
        ms = int(round((time.monotonic() - started) * 1000))
        return name, {"ok": False, "code": he.code, "ms": ms}
    except Exception:
        ms = int(round((time.monotonic() - started) * 1000))
        return name, {"ok": False, "code": 0, "ms": ms}


def build_probe_targets(registry_path: pathlib.Path, core_port: int = 8800, agent_port: int = 8801) -> list[tuple[str, str]]:
    targets: list[tuple[str, str]] = [
        ("opl-eval-core", loopback_url(core_port, "/healthz")),
        ("opl-eval-agent", loopback_url(agent_port, "/_ops/healthz")),
    ]
    if registry_path.is_file():
        try:
            doc = json.loads(registry_path.read_text(encoding="utf-8"))
            for p in doc.get("projects") or []:
                if not isinstance(p, dict) or p.get("status") != "active":
                    continue
                slug = str(p.get("slug") or "")
                if not slug:
                    continue
                port = core_port if p.get("track") == "survey" else int(p.get("port") or core_port)
                targets.append((f"project:{slug}", loopback_url(port, f"/{slug}/healthz")))
        except Exception:
            pass
    return targets


def check_backup_freshness(state_root: pathlib.Path, now: dt.datetime) -> tuple[dict[str, Any], dict[str, str]]:
    alerts: dict[str, str] = {}
    health_dir = state_root / "health"
    alert_file = health_dir / "backup-alert.json"
    ok_file = health_dir / "last-backup-ok.json"

    if alert_file.is_file():
        try:
            aobj = json.loads(alert_file.read_text(encoding="utf-8"))
            alerts["backup:failed"] = f"Last backup run failed: {aobj.get('error', 'unknown')}"
        except Exception:
            alerts["backup:failed"] = "Last backup run failed"

    if not ok_file.is_file():
        return {"present": False, "ageHours": None}, alerts

    try:
        meta = json.loads(ok_file.read_text(encoding="utf-8"))
        epoch = float(meta.get("epoch_sec", 0))
        age_h = round(max(0.0, (now.timestamp() - epoch) / 3600.0), 2)
        if age_h >= BACKUP_ALERT_HOURS:
            alerts["backup:stale_36h"] = f"Offsite backup stale ({age_h}h >= {BACKUP_ALERT_HOURS}h)"
        elif age_h >= BACKUP_DEGRADED_HOURS:
            alerts["backup:stale_26h"] = f"Offsite backup delayed ({age_h}h >= {BACKUP_DEGRADED_HOURS}h)"
        return {
            "present": True,
            "lastOkTs": meta.get("ts"),
            "ageHours": age_h,
            "gcsUri": meta.get("gcs_uri"),
            "sizeBytes": meta.get("size_bytes"),
        }, alerts
    except Exception:
        return {"present": False, "ageHours": None}, alerts


def build_snapshot(
    *,
    host_id: str = "opl-eval-host",
    region: str = "default",
    registry_path: pathlib.Path = pathlib.Path(DEFAULT_REGISTRY_PATH),
    state_root: pathlib.Path = pathlib.Path(DEFAULT_STATE_ROOT),
    probe_runner: Any = None,
) -> dict[str, Any]:
    now = utc_now()
    ts = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    load1, load5, load15 = os.getloadavg()
    meminfo_text = _read_text_optional(pathlib.Path("/proc/meminfo"))
    mem = (
        parse_meminfo(meminfo_text)
        if meminfo_text is not None
        else {"memTotalMib": 2048.0, "memAvailableMib": 1500.0, "memUsedMib": 548.0}
    )
    swaps_text = _read_text_optional(pathlib.Path("/proc/swaps"))
    swaps = (
        parse_swaps(swaps_text)
        if swaps_text is not None
        else {"zramUsedMib": 0.0, "diskSwapUsedMib": 0.0}
    )
    psi_mem = parse_psi_avg300(pathlib.Path("/proc/pressure/memory"))

    stv = os.statvfs("/")
    tot_b = stv.f_blocks * stv.f_frsize
    free_b = stv.f_bavail * stv.f_frsize
    used_pct = round(((tot_b - free_b) / tot_b) * 100.0, 1) if tot_b > 0 else 0.0
    disk_free_gib = round(free_b / (1024.0**3), 2)

    targets = build_probe_targets(registry_path)
    eff_probe = probe_runner if probe_runner is not None else probe_http
    probes: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        net_fut = pool.submit(collect_network, state_root / "health" / "net-state.json")
        containers_fut = pool.submit(collect_containers)
        probe_futs = [pool.submit(eff_probe, name, url) for name, url in targets]
        net = net_fut.result()
        containers = containers_fut.result()
        for fut in probe_futs:
            name, res = fut.result()
            probes[name] = res

    backup_info, alerts = check_backup_freshness(state_root, now)

    if mem["memAvailableMib"] < MEM_WARN_MIB:
        alerts["host:mem_low"] = f"MemAvailable {mem['memAvailableMib']} MiB < {MEM_WARN_MIB} MiB"
    if swaps["diskSwapUsedMib"] > DISK_SWAP_WARN_MIB:
        alerts["host:disk_swap"] = f"Disk swap {swaps['diskSwapUsedMib']} MiB > {DISK_SWAP_WARN_MIB} MiB"
    if disk_free_gib < DISK_FREE_LOW_GIB:
        alerts["host:disk_low"] = f"Root disk free {disk_free_gib} GiB < {DISK_FREE_LOW_GIB} GiB"

    for cname, cinfo in containers.items():
        if cinfo.get("oomKilled"):
            alerts[f"container:{cname}:oom"] = f"Container {cname} OOMKilled=true"
        if not cinfo.get("running"):
            alerts[f"container:{cname}:down"] = f"Container {cname} is not running"

    for pname, pres in probes.items():
        if not pres.get("ok"):
            alerts[f"probe:{pname}"] = f"Health probe {pname} failed (code={pres.get('code')})"

    return {
        "hostId": host_id,
        "region": region,
        "collectedAt": ts,
        "verdict": "ALERT" if alerts else "OK",
        "host": {
            "load1": round(load1, 2),
            "load5": round(load5, 2),
            "load15": round(load15, 2),
            **mem,
            **swaps,
            "psiMemoryAvg300": psi_mem,
            "diskFreeGib": disk_free_gib,
            "diskUsedPct": used_pct,
            "eth0RxBytes": net["rxBytes"],
            "eth0TxBytes": net["txBytes"],
        },
        "network": net,
        "containers": containers,
        "probes": probes,
        "backup": backup_info,
        "alerts": alerts,
    }


def push_snapshot(payload: dict[str, Any], url: str, token: str) -> bool:
    if not url or not token:
        return False
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    for attempt in (1, 2):
        try:
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {token}",
                    "User-Agent": "opl-eval-telemetry/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15.0) as resp:
                return 200 <= resp.status < 300
        except Exception:
            if attempt == 1:
                time.sleep(0.8 + random.uniform(0.0, 0.3))
                continue
            return False
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-id", default=os.environ.get("OPL_EVAL_HOST_ID", "opl-eval-host"))
    parser.add_argument("--region", default=os.environ.get("OPL_EVAL_REGION", "default"))
    parser.add_argument("--registry", default=os.environ.get("EVAL_REGISTRY_PATH", DEFAULT_REGISTRY_PATH))
    parser.add_argument("--state-root", default=os.environ.get("EVAL_STATE_ROOT", DEFAULT_STATE_ROOT))
    parser.add_argument("--metrics-path", default=os.environ.get("EVAL_METRICS_PATH", DEFAULT_METRICS_PATH))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    payload = build_snapshot(
        host_id=args.host_id,
        region=args.region,
        registry_path=pathlib.Path(args.registry),
        state_root=pathlib.Path(args.state_root),
    )

    mpath = pathlib.Path(args.metrics_path)
    try:
        mpath.parent.mkdir(parents=True, exist_ok=True)
        with mpath.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
    except OSError:
        pass

    pushed = False
    if not args.dry_run:
        url = os.environ.get("OPL_STATUS_PUSH_URL", "").strip()
        token = os.environ.get("OPL_STATUS_PUSH_TOKEN", "").strip()
        pushed = push_snapshot(payload, url, token)

    print(
        json.dumps(
            {
                "ok": payload["verdict"] == "OK",
                "hostId": payload["hostId"],
                "verdict": payload["verdict"],
                "memAvailableMib": payload["host"]["memAvailableMib"],
                "probesOk": sum(1 for v in payload["probes"].values() if v.get("ok")),
                "probesTotal": len(payload["probes"]),
                "alerts": len(payload["alerts"]),
                "statusPushed": pushed,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
