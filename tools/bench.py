#!/usr/bin/env python3
"""Benchmark streaming per Qwen4-35B-A3B su Gufo 0.40.0: Short, Cold 2K/4K, Warm Prefix, Parallelo e Visione."""
import argparse
import base64
import concurrent.futures
import json
import os
import struct
import time
import urllib.request
import uuid
import zlib

API = os.environ.get("GUFO_API", f"http://127.0.0.1:{os.environ.get('GUFO_API_PORT', '8738')}")
MODEL = os.environ.get("GUFO_MODEL_ALIAS", "Qwen4-35B-A3B")
HEADERS = {"Content-Type": "application/json"}

FILLER = (
    "Su architettura AMD Strix Halo (Ryzen AI MAX+ 395, gfx1151), CPU Zen 5 e GPU RDNA 3.5 "
    "condividono 128 GB di memoria unificata LPDDR5X a 256 bit. Gufo 0.40.0 esegue Qwen4-35B-A3B "
    "con MTP integrato, flash attention e prompt cache RAM+NVMe. "
)


def make_test_png_b64(width=64, height=64, rgb=(220, 40, 40)):
    """Genera una PNG RGB valida in memoria usando solo stdlib."""
    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    row = b"\x00" + bytes(rgb) * width
    raw = row * height
    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return base64.b64encode(png).decode("ascii")


def stream_chat(messages, max_tokens=256, temperature=0.0):
    body = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    req = urllib.request.Request(
        f"{API}/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers=HEADERS,
    )
    t0 = time.perf_counter()
    first_tok = None
    chunks = 0
    usage = {}
    timings = {}
    with urllib.request.urlopen(req, timeout=600) as resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="ignore").strip()
            if not line.startswith("data: "):
                continue
            payload = line[6:]
            if payload == "[DONE]":
                break
            data = json.loads(payload)
            if data.get("usage"):
                usage = data["usage"]
            if data.get("timings"):
                timings = data["timings"]
            for ch in data.get("choices", []):
                delta = ch.get("delta", {})
                if delta.get("content") or delta.get("reasoning_content"):
                    if first_tok is None:
                        first_tok = time.perf_counter()
                    chunks += 1
    t1 = time.perf_counter()
    ttft = (first_tok - t0) if first_tok else (t1 - t0)
    gen_time = (t1 - first_tok) if first_tok else 0.001

    prompt_n = timings.get("prompt_n") or usage.get("prompt_tokens") or 0
    cache_n = timings.get("cache_n") or usage.get("cached_tokens") or 0
    pred_n = timings.get("predicted_n") or usage.get("completion_tokens") or chunks
    pp_tps = (
        timings.get("prompt_per_second")
        or usage.get("prompt_tokens_per_second")
        or (max(prompt_n - cache_n, 0) / max(ttft, 0.001))
    )
    tg_tps = (
        timings.get("predicted_per_second")
        or usage.get("completion_tokens_per_second")
        or (pred_n / max(gen_time, 0.001))
    )
    return {
        "prompt_tokens": prompt_n,
        "cache_n": cache_n,
        "prompt_ms": timings.get("prompt_ms", ttft * 1000.0),
        "completion_tokens": pred_n,
        "ttft_s": ttft,
        "total_s": t1 - t0,
        "pp_tps": pp_tps,
        "tg_tps": tg_tps,
        "draft_acc": timings.get("draft_n_accepted") or usage.get("draft_tokens_accepted") or 0,
        "draft_n": timings.get("draft_n") or usage.get("draft_tokens") or 0,
    }


def fmt_row(label, r):
    mtp = f" | MTP={r['draft_acc']}/{r['draft_n']}" if r["draft_n"] else ""
    cache = f" (cache={r['cache_n']})" if r["cache_n"] else ""
    return (
        f"{label:<16}: prompt={r['prompt_tokens']} tok{cache} | gen={r['completion_tokens']} tok | "
        f"TTFT={r['ttft_s']:.2f}s | Prefill={r['pp_tps']:.1f} t/s | Decode={r['tg_tps']:.1f} t/s{mtp}"
    )


def main():
    parser = argparse.ArgumentParser(description="Benchmark Qwen4-35B-A3B su Gufo 0.40.0")
    parser.add_argument("--vision", action="store_true", help="Include test visione multimodale")
    parser.add_argument("--parallel", type=int, default=1, help="Esegue test aggiuntivo con N richieste parallele")
    args = parser.parse_args()

    print(f"Benchmark verso {API} (modello: {MODEL})\n")

    res_short = stream_chat([{"role": "user", "content": "Scrivi una funzione Python ricorsiva per Fibonacci con memoization."}], max_tokens=192)
    print(fmt_row("[1] Short", res_short))

    # ~2K token cold (confrontabile con `gufo bench -p 2048`)
    p2k = f"[2K:{uuid.uuid4()}] " + (FILLER * 42) + "\nRiassumi in 3 punti chiave quanto sopra."
    res_2k = stream_chat([{"role": "user", "content": p2k}], max_tokens=128)
    print(fmt_row("[2] Cold ~2K", res_2k))

    # ~4K token cold + warm prefix
    prefix = f"[4K:{uuid.uuid4()}] " + (FILLER * 88)
    res_cold = stream_chat([{"role": "user", "content": prefix + "\nRiassumi in 3 punti chiave quanto sopra."}], max_tokens=160)
    print(fmt_row("[3] Cold ~4K", res_cold))

    res_warm = stream_chat([{"role": "user", "content": prefix + "\nOra elenca solo i componenti hardware citati."}], max_tokens=160)
    print(fmt_row("[4] Warm Prefix", res_warm))

    if args.parallel > 1:
        t0 = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as ex:
            futs = [
                ex.submit(
                    stream_chat,
                    [{"role": "user", "content": f"[PAR:{uuid.uuid4()}-{i}] " + (FILLER * 88) + "\nElenca 5 punti tecnici."}],
                    160,
                )
                for i in range(args.parallel)
            ]
            res_p = [f.result() for f in futs]
        wall = time.perf_counter() - t0
        agg_pp = sum(r["pp_tps"] for r in res_p) / len(res_p)
        agg_tg = sum(r["tg_tps"] for r in res_p)
        avg_tg = agg_tg / len(res_p)
        print(f"[5] Parallel x{args.parallel:<2}: avg_Prefill={agg_pp:.1f} t/s | avg_Decode={avg_tg:.1f} t/s | agg_Decode={agg_tg:.1f} t/s | wall={wall:.2f}s")

    if args.vision:
        b64 = make_test_png_b64()
        res_vis = stream_chat([
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    {"type": "text", "text": "Di che colore e questo quadrato? Rispondi brevemente."},
                ],
            }
        ], max_tokens=96)
        print(fmt_row("[6] Vision PNG", res_vis))


if __name__ == "__main__":
    main()
