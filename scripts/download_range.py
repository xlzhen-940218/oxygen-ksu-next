#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Download a large file with parallel, resumable HTTP Range requests.

Uses curl for transfers (so HTTPS_PROXY, redirects and retries behave the same
as in the rest of the build script). Verifies exact size and SHA-256. If the
server does not support Range requests, falls back to a single stream.

Each range part is retried and resumed from the number of bytes already on
disk, which copes with flaky connections that close mid-transfer (curl exit 18).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor


class RangeNotSupported(RuntimeError):
    pass


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_file(path: str, size: int, sha256: str) -> bool:
    return (
        os.path.isfile(path)
        and os.path.getsize(path) == size
        and sha256_file(path).lower() == sha256.lower()
    )


def range_supported(url: str) -> bool:
    """Cheap HEAD request with Range: 0-0 must come back as 206."""
    try:
        proc = subprocess.run(
            ["curl", "-sSIL", "--max-time", "30", "-r", "0-0", url],
            capture_output=True,
            text=True,
            timeout=45,
        )
    except Exception:
        return False
    if proc.returncode != 0:
        return False
    text = proc.stdout.lower()
    return " 206" in text and "content-range" in text


def run_curl(args: list[str]) -> None:
    proc = subprocess.run(
        [
            "curl",
            "-fL",
            "--retry",
            "5",
            "--retry-delay",
            "2",
            "--connect-timeout",
            "20",
            *args,
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"curl failed with exit {proc.returncode}: {proc.stderr.strip()[-400:]}"
        )


def fallback_single(url: str, dest: str, size: int, sha256: str) -> None:
    """Single stream with resume (-C <offset>); used when Range is unavailable."""
    tmp = dest + ".single.tmp"
    if os.path.exists(tmp) and os.path.getsize(tmp) > size:
        os.remove(tmp)
    print("[download] using a single stream (resumable on disconnect)...", flush=True)

    zero_progress = 0
    last_error = "no attempt made"
    for attempt in range(1, 21):
        have = os.path.getsize(tmp) if os.path.isfile(tmp) else 0
        if have == size:
            break
        proc = subprocess.run(
            [
                "curl",
                "-sS",
                "-L",
                "--connect-timeout",
                "20",
                "--max-time",
                "3600",
                "-C",
                str(have),
                "-o",
                tmp,
                "-w",
                "%{http_code}",
                url,
            ],
            capture_output=True,
            text=True,
        )
        new_have = os.path.getsize(tmp) if os.path.isfile(tmp) else 0
        if proc.returncode == 0 and new_have == size:
            break
        last_error = (
            f"attempt {attempt}: curl exit={proc.returncode} "
            f"http={proc.stdout.strip() or '?'} have={new_have}/{size}"
        )
        if new_have > size:
            os.remove(tmp)
            zero_progress = 0
        elif new_have <= have:
            zero_progress += 1
            # A server that cannot resume returns exit 33; restart once from 0.
            if zero_progress >= 2 and have > 0:
                print("[download] no progress; restarting stream from byte 0", flush=True)
                os.remove(tmp)
                zero_progress = 0
        else:
            zero_progress = 0
        time.sleep(min(2 * attempt, 10))
    else:
        raise RuntimeError(f"single-stream download failed: {last_error}")

    if not os.path.isfile(tmp) or os.path.getsize(tmp) != size:
        raise RuntimeError(f"single-stream download incomplete: {last_error}")
    got = sha256_file(tmp)
    if got.lower() != sha256.lower():
        os.remove(tmp)
        raise RuntimeError(f"sha256 mismatch: got {got}, expected {sha256}")
    os.replace(tmp, dest)


def fetch_part(url: str, tmpdir: str, index: int, start: int, end: int) -> str:
    """Fetch [start, end] inclusive; retry and resume on partial transfers."""
    want = end - start + 1
    part = os.path.join(tmpdir, f"part{index:02d}")
    last_error = "no attempt made"

    for attempt in range(1, 13):
        have = os.path.getsize(part) if os.path.isfile(part) else 0
        if have == want:
            return part
        if have > want:
            raise RangeNotSupported(f"part {index} is larger than requested range")

        req_start = start + have
        chunk = part + ".chunk"
        if os.path.exists(chunk):
            os.remove(chunk)

        proc = subprocess.run(
            [
                "curl",
                "-sS",
                "-L",
                "--connect-timeout",
                "20",
                "--max-time",
                "900",
                "-r",
                f"{req_start}-{end}",
                "-o",
                chunk,
                "-w",
                "%{http_code}",
                url,
            ],
            capture_output=True,
            text=True,
        )
        got = os.path.getsize(chunk) if os.path.isfile(chunk) else 0
        http_code = proc.stdout.strip()

        # A 200 response to a Range request means the server sent the whole
        # file from byte 0.  Using --max-time / -r should normally prevent
        # this on our URLs, but detect it defensively and let the caller fall
        # back to a single stream.
        if http_code == "200" and got > want - have:
            if os.path.exists(chunk):
                os.remove(chunk)
            raise RangeNotSupported("server ignored Range and returned HTTP 200")

        if got:
            if got > want - have:
                if os.path.exists(chunk):
                    os.remove(chunk)
                raise RangeNotSupported("server sent more bytes than the requested range")
            with open(part, "ab") as out, open(chunk, "rb") as f:
                shutil.copyfileobj(f, out, 1 << 20)
        if os.path.exists(chunk):
            os.remove(chunk)

        have = os.path.getsize(part) if os.path.isfile(part) else 0
        if have == want:
            if attempt > 1:
                print(
                    f"[download] part {index:02d} resumed after {attempt} attempt(s)",
                    flush=True,
                )
            return part

        last_error = (
            f"attempt {attempt}: curl exit={proc.returncode} "
            f"http={http_code or '?'} have={have}/{want}"
        )
        time.sleep(min(2 * attempt, 10))

    raise RuntimeError(f"range part {index} failed: {last_error}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("dest")
    ap.add_argument("--size", type=int, required=True)
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--threads", type=int, default=6)
    args = ap.parse_args()

    dest = os.path.abspath(args.dest)
    if check_file(dest, args.size, args.sha256):
        print(f"[cache] {dest} already present and verified", flush=True)
        return 0

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix=".parts-", dir=os.path.dirname(dest))
    threads = max(1, min(args.threads, 16))
    chunk = (args.size + threads - 1) // threads

    try:
        print(
            f"[download] {args.url}\n           -> {dest} "
            f"({args.size / (1024 * 1024):.1f} MiB, {threads} connections)",
            flush=True,
        )

        if not range_supported(args.url):
            print("[download] server does not advertise Range support", flush=True)
            fallback_single(args.url, dest, args.size, args.sha256)
            print("[download] verified size + sha256", flush=True)
            return 0

        try:
            parts: list[str] = []
            with ThreadPoolExecutor(max_workers=threads) as pool:
                jobs = []
                for i in range(threads):
                    start = i * chunk
                    if start >= args.size:
                        break
                    end = min(args.size - 1, start + chunk - 1)
                    jobs.append(pool.submit(fetch_part, args.url, tmpdir, i, start, end))
                for job in jobs:
                    parts.append(job.result())

            tmp = dest + ".tmp"
            with open(tmp, "wb") as out:
                for part in parts:
                    with open(part, "rb") as f:
                        shutil.copyfileobj(f, out, 1 << 20)
            if os.path.getsize(tmp) != args.size:
                raise RuntimeError("combined size mismatch")
            got = sha256_file(tmp)
            if got.lower() != args.sha256.lower():
                raise RuntimeError(f"sha256 mismatch: got {got}, expected {args.sha256}")
            os.replace(tmp, dest)
            print("[download] verified size + sha256", flush=True)
        except Exception as exc:  # noqa: BLE001 - fall back for any range issue
            print(f"[download] parallel range transfer failed ({exc})", flush=True)
            fallback_single(args.url, dest, args.size, args.sha256)
            print("[download] verified size + sha256", flush=True)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
