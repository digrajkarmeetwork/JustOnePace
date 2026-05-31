#!/usr/bin/env python3
"""
fetch_icloud_album.py — Download photos/videos from a *public iCloud Shared Album*.

This uses Apple's public "shared streams" web API. It needs ONLY the public
share link you create in the Photos app (Shared Album -> Public Website).
It never asks for your Apple ID, password, or a 2FA code.

Usage:
    python3 tools/fetch_icloud_album.py "https://www.icloud.com/sharedalbum/#B0AbCdEf..." \
        --out footage/jumprope --videos-only

The token is the part of the URL after the '#'.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

import requests

BASE62 = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def extract_token(url_or_token: str) -> str:
    """Accept a full share URL or a bare token and return the token."""
    if "#" in url_or_token:
        return url_or_token.split("#", 1)[1].strip()
    # also tolerate .../sharedalbum/TOKEN style
    m = re.search(r"sharedalbum/([A-Za-z0-9]+)", url_or_token)
    if m:
        return m.group(1)
    return url_or_token.strip()


def server_partition(token: str) -> int:
    """Derive the numeric server partition from the album token."""
    if token[0] == "A":
        part = token[1]
    else:
        part = token[1:3]
    n = 0
    for c in part:
        n = n * 62 + BASE62.index(c)
    return n


def base_url(token: str, host: str | None = None) -> str:
    if host is None:
        p = server_partition(token)
        host = f"p{p:02d}-sharedstreams.icloud.com"
    return f"https://{host}/{token}/sharedstreams/"


def _post(url: str, payload: dict) -> requests.Response:
    headers = {
        "Origin": "https://www.icloud.com",
        "Accept": "*/*",
        "Content-Type": "text/plain",
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Safari/605.1.15",
    }
    return requests.post(url, data=json.dumps(payload), headers=headers, timeout=60)


def get_webstream(token: str) -> dict:
    """Fetch the album manifest, following Apple's 330 partition redirect."""
    url = base_url(token) + "webstream"
    resp = _post(url, {"streamCtag": None})
    if resp.status_code == 330:
        host = resp.json().get("X-Apple-MMe-Host")
        if not host:
            raise RuntimeError("330 redirect with no X-Apple-MMe-Host header")
        url = base_url(token, host) + "webstream"
        resp = _post(url, {"streamCtag": None})
    if resp.status_code != 200:
        raise RuntimeError(
            f"webstream failed ({resp.status_code}). Is the album's Public Website "
            f"enabled and the link correct?\n{resp.text[:300]}"
        )
    return {"data": resp.json(), "base": url.rsplit("/", 1)[0] + "/"}


def get_asset_urls(base: str, guids: list[str]) -> dict:
    """Resolve photoGuids -> real download URLs (keyed by derivative checksum)."""
    out = {}
    # Apple limits batch size; chunk to be safe.
    for i in range(0, len(guids), 25):
        chunk = guids[i : i + 25]
        resp = _post(base + "webasseturls", {"photoGuids": chunk})
        if resp.status_code != 200:
            raise RuntimeError(f"webasseturls failed ({resp.status_code}): {resp.text[:200]}")
        j = resp.json()
        items = j.get("items", {})
        locations = j.get("locations", {})
        for checksum, item in items.items():
            loc = locations.get(item["url_location"], {})
            scheme = loc.get("scheme", "https")
            hosts = loc.get("hosts", [])
            if not hosts:
                continue
            out[checksum] = f"{scheme}://{hosts[0]}{item['url_path']}"
    return out


def pick_best_derivative(derivatives: dict) -> tuple[str, dict] | None:
    """Choose the highest-resolution derivative (largest fileSize)."""
    best = None
    for key, d in derivatives.items():
        if not d.get("checksum"):
            continue
        size = int(d.get("fileSize", 0) or 0)
        if best is None or size > best[2]:
            best = (key, d, size)
    if best is None:
        return None
    return best[0], best[1]


def main():
    ap = argparse.ArgumentParser(description="Download a public iCloud Shared Album.")
    ap.add_argument("link", help="iCloud shared album URL or token (part after '#')")
    ap.add_argument("--out", default="footage/icloud", help="output directory")
    ap.add_argument("--videos-only", action="store_true", help="skip still photos")
    ap.add_argument("--list", action="store_true", help="list assets, do not download")
    args = ap.parse_args()

    token = extract_token(args.link)
    print(f"[i] Album token: {token}")
    print(f"[i] Server partition: p{server_partition(token):02d}")

    stream = get_webstream(token)
    photos = stream["data"].get("photos", [])
    base = stream["base"]
    print(f"[i] Album contains {len(photos)} item(s).")

    # Filter
    selected = []
    for p in photos:
        is_video = p.get("mediaAssetType") == "video" or any(
            "video" in (d.get("mimeType", "") or "") for d in p.get("derivatives", {}).values()
        )
        if args.videos_only and not is_video:
            continue
        chosen = pick_best_derivative(p.get("derivatives", {}))
        if not chosen:
            continue
        selected.append((p, is_video, chosen))

    print(f"[i] {len(selected)} item(s) match filter "
          f"({'videos only' if args.videos_only else 'all media'}).")

    if not selected:
        print("[!] Nothing to download. If you expected videos, make sure the album "
              "has finished uploading and the Public Website toggle is ON.")
        return

    guids = [p["photoGuid"] for (p, _, _) in selected]
    url_map = get_asset_urls(base, guids)

    if args.list:
        for idx, (p, is_video, (key, d)) in enumerate(selected, 1):
            kind = "video" if is_video else "photo"
            mb = int(d.get("fileSize", 0) or 0) / 1e6
            print(f"  {idx:>3}. {kind:5} {d.get('width')}x{d.get('height')}  {mb:6.1f} MB")
        return

    os.makedirs(args.out, exist_ok=True)
    # Sort by Apple's batchDateCreated if present so day 1..N stays in order.
    def sort_key(t):
        p = t[0]
        return p.get("dateCreated") or p.get("batchDateCreated") or ""
    selected.sort(key=sort_key)

    n_ok = 0
    for idx, (p, is_video, (key, d)) in enumerate(selected, 1):
        checksum = d["checksum"]
        url = url_map.get(checksum)
        if not url:
            print(f"  [skip] {idx}: no resolved URL")
            continue
        ext = "mov" if is_video else "jpg"
        # readable, sortable filename
        created = (p.get("dateCreated") or "")[:19].replace(":", "-")
        stamp = created or datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
        fname = f"{idx:03d}_{stamp}.{ext}"
        dest = os.path.join(args.out, fname)
        print(f"  [{idx}/{len(selected)}] -> {fname} ...", end="", flush=True)
        with requests.get(url, stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for block in r.iter_content(chunk_size=1 << 20):
                    f.write(block)
        size_mb = os.path.getsize(dest) / 1e6
        print(f" {size_mb:.1f} MB")
        n_ok += 1

    print(f"\n[✓] Downloaded {n_ok} file(s) to {args.out}/")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:  # noqa: BLE001
        print(f"\n[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
