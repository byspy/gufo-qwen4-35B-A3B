#!/usr/bin/env python3
"""Diagnostica memoria, cache RAM/NVMe e sessioni per Qwen4-35B-A3B su Gufo 0.40.0."""
import glob
import json
import os
import subprocess
import urllib.request

GIB = 1024**3


def endpoint(path):
    port = os.environ.get("GUFO_API_PORT", "8738")
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/{path}", timeout=5) as r:
        return json.load(r)


container = os.environ.get("GUFO_CONTAINER_NAME", "qwen4-35b-a3b-gufo")
print(f"=== QWEN4-35B-A3B — GUFO 0.40.0 STRIX HALO STATUS ({container}) ===")

try:
    proc = subprocess.run(["podman", "logs", container], text=True, capture_output=True)
    logs = (proc.stdout or "") + "\n" + (proc.stderr or "")
    interesting = (
        "listening",
        "ready",
        "qwen4",
        "mtp",
        "mmproj",
        "cache",
        "session",
        "context",
        "ram_budget",
        "disk",
        "error",
        "warn",
    )
    matched = [
        line.strip()
        for line in logs.splitlines()
        if any(tok in line.lower() for tok in interesting)
    ]
    if matched:
        print("\nLog rilevanti di Gufo (ultime 25 righe):")
        for line in matched[-25:]:
            print(" ", line)
except Exception as e:
    print(f"  Impossibile leggere i log del container: {e}")

try:
    pid = subprocess.check_output(
        ["podman", "inspect", container, "--format", "{{.State.Pid}}"],
        text=True,
        stderr=subprocess.DEVNULL,
    ).strip()
    if pid and pid != "0":
        with open(f"/proc/{pid}/smaps_rollup", "r", encoding="utf-8") as f:
            stats = {}
            for line in f:
                k, v = line.split(":", 1)
                stats[k.strip()] = int(v.strip().split()[0]) * 1024
        print("\nMemoria processo container:")
        print(f"  RSS: {stats.get('Rss', 0) / GIB:.2f} GiB | PSS: {stats.get('Pss', 0) / GIB:.2f} GiB")
except Exception:
    pass

print("\nMemoria DRM/GPU (Strix Halo UMA):")
for card_dir in sorted(glob.glob("/sys/class/drm/card*/device")):
    vram_used = os.path.join(card_dir, "mem_info_vram_used")
    vram_tot = os.path.join(card_dir, "mem_info_vram_total")
    gtt_used = os.path.join(card_dir, "mem_info_gtt_used")
    gtt_tot = os.path.join(card_dir, "mem_info_gtt_total")
    if os.path.exists(gtt_tot):
        vu = int(open(vram_used).read()) / GIB
        vt = int(open(vram_tot).read()) / GIB
        gu = int(open(gtt_used).read()) / GIB
        gt = int(open(gtt_tot).read()) / GIB
        print(f"  {os.path.basename(os.path.dirname(card_dir))}: VRAM {vu:.2f}/{vt:.2f} GiB | GTT {gu:.2f}/{gt:.2f} GiB")

try:
    slots = endpoint("slots")
    print(f"\nSessioni/Slot attivi ({len(slots)}):")
    for s in slots:
        print(f"  slot {s.get('id')}: n_ctx={s.get('n_ctx')} | is_processing={s.get('is_processing')}")
except Exception as e:
    print(f"\nEndpoint /slots non raggiungibile: {e}")
