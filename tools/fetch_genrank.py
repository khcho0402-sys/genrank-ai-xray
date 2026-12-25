#!/usr/bin/env python3
"""GenRank API v2 fetch helper with on-disk cache.

Usage:
    python3 tools/fetch_genrank.py <out_name> <path> [key=value ...] [--force]

Example:
    python3 tools/fetch_genrank.py categories_q_보충제 /categories language=ko q=보충제

Saves the JSON body to data/raw/<out_name>.json and appends a row to
data/raw/_manifest.jsonl with the quota headers returned by the API.
The API key is read from $GENRANK_API_KEY and never written to disk.
"""
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://www.genrank.com/api/v2"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)
    out_name, path = args[0], args[1]
    params = {}
    for a in args[2:]:
        k, _, v = a.partition("=")
        params[k] = v
    os.makedirs(RAW, exist_ok=True)
    out_path = os.path.join(RAW, out_name + ".json")
    if os.path.exists(out_path) and not force:
        print("CACHED", out_path)
        return
    key = os.environ.get("GENRANK_API_KEY", "")
    if not key:
        print("ERROR: GENRANK_API_KEY missing")
        sys.exit(2)
    qs = urllib.parse.urlencode(params)
    safe_path = urllib.parse.quote(path, safe="/")
    url = f"{BASE}{safe_path}" + (f"?{qs}" if qs else "")
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        "User-Agent": "genrank-xray-demo/0.1 (hackathon dev track)",
    })
    ctx = ssl.create_default_context()
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
            body = r.read()
            status = r.status
            headers = dict(r.headers)
    except urllib.error.HTTPError as e:
        body = e.read()
        status = e.code
        headers = dict(e.headers)
    except Exception as e:  # noqa: BLE001
        print("NETWORK ERROR", repr(e))
        sys.exit(3)
    elapsed = round(time.time() - t0, 2)
    with open(out_path, "wb") as f:
        f.write(body)
    meta = {
        "name": out_name, "path": path, "params": params, "status": status,
        "elapsed_s": elapsed,
        "rate_limit": headers.get("X-RateLimit-Limit"),
        "rate_remaining": headers.get("X-RateLimit-Remaining"),
        "quota_day_limit": headers.get("X-Quota-Limit"),
        "quota_day_remaining": headers.get("X-Quota-Remaining"),
        "quota_month_limit": headers.get("X-Quota-Month-Limit"),
        "quota_month_remaining": headers.get("X-Quota-Month-Remaining"),
        "stale": headers.get("X-GenRank-Stale"),
        "bytes": len(body),
    }
    with open(os.path.join(RAW, "_manifest.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(meta, ensure_ascii=False) + "\n")
    print(json.dumps(meta, ensure_ascii=False))
    if status != 200:
        print(body[:500].decode("utf-8", "replace"))


if __name__ == "__main__":
    main()
