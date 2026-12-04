#!/usr/bin/env python3
"""Benchmark streaming per Qwen4-35B-A3B su Gufo 0.40.0: Short, Cold 4K, Warm Prefix Cache, Visione e Parallelo."""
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
    comp_toks = usage.get("completion_tokens") or timings.get("predicted_n") or chunks
    prompt_toks = usage.get("prompt_tokens") or timings.get("prompt_n") or 0
    cache_n = timings.get("cache_n", 0)
    pp_tps = timings.get("prompt_per_second") or ((prompt_toks - cache_n) / max(ttft, 0.001))
    tg_tps = timings.get("predicted_per_second") or (comp_toks / max(gen_time, 0.001))
    return {
        "prompt_tokens": prompt_toks,
        "cache_n": cache_n,
        "completion_tokens": comp_toks,
        "ttft_s": ttft,
        "total_s": t1 - t0,
        "pp_tps": pp_tps,
        "tg_tps": tg_tps,
    }


def main():
    parser = argparse.ArgumentParser(description="Benchmark Qwen4-35B-A3B su Gufo 0.40.0")
    parser.add_argument("--vision", action="store_true", help="Include test visione multimodale")
    parser.add_argument("--parallel", type=int, default=1, help="Esegue test aggiuntivo con N richieste parallele")
    args = parser.parse_args()

    print(f"Benchmark verso {API} (modello: {MODEL})\n")

    res_short = stream_chat([{"role": "user", "content": "Scrivi una funzione Python ricorsiva per Fibonacci con memoization."}], max_tokens=192)
    print(f"[1] Short         : prompt={res_short['prompt_tokens']} tok | gen={res_short['completion_tokens']} tok | TTFT={res_short['ttft_s']:.2f}s | PP={res_short['pp_tps']:.1f} t/s | Decode={res_short['tg_tps']:.1f} t/s")

    prefix = f"[ID:{uuid.uuid4()}] " + (FILLER * 110)
    res_cold = stream_chat([{"role": "user", "content": prefix + "\nRiassumi in 3 punti chiave quanto sopra."}], max_tokens=160)
    print(f"[2] Cold ~4K      : prompt={res_cold['prompt_tokens']} tok | gen={res_cold['completion_tokens']} tok | TTFT={res_cold['ttft_s']:.2f}s | PP={res_cold['pp_tps']:.1f} t/s | Decode={res_cold['tg_tps']:.1f} t/s")

    res_warm = stream_chat([{"role": "user", "content": prefix + "\nOra elenca solo i componenti hardware citati."}], max_tokens=160)
    print(f"[3] Warm Prefix   : prompt={res_warm['prompt_tokens']} tok (cache={res_warm['cache_n']}) | gen={res_warm['completion_tokens']} tok | TTFT={res_warm['ttft_s']:.2f}s | Decode={res_warm['tg_tps']:.1f} t/s")

    if args.parallel > 1:
        t0 = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as ex:
            futs = [
                ex.submit(
                    stream_chat,
                    [{"role": "user", "content": f"[PAR:{uuid.uuid4()}-{i}] " + (FILLER * 110) + "\nElenca 5 punti tecnici."}],
                    160,
                )
                for i in range(args.parallel)
            ]
            res_p = [f.result() for f in futs]
        wall = time.perf_counter() - t0
        agg_tg = sum(r["tg_tps"] for r in res_p)
        avg_tg = agg_tg / len(res_p)
        print(f"[4] Parallel x{args.parallel}  : avg_decode={avg_tg:.1f} t/s | agg_decode={agg_tg:.1f} t/s | wall={wall:.2f}s")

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
        print(f"[5] Vision (PNG)  : prompt={res_vis['prompt_tokens']} tok | gen={res_vis['completion_tokens']} tok | TTFT={res_vis['ttft_s']:.2f}s | Decode={res_vis['tg_tps']:.1f} t/s")


if __name__ == "__main__":
    main()
