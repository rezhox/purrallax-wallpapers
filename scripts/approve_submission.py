#!/usr/bin/env python3
"""
Parses a GitHub Issue Form submission for Purrallax Community Wallpapers,
validates HTTPS URL + magic bytes + size cap + non-executable format,
generates a crisp 640x400 thumbnail JPEG, computes SHA-256 checksums,
stages release assets, and updates index.json atomically.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ALLOWED_KINDS = {"static", "parallax", "video"}
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".ppm"}
ALLOWED_DEPTH_EXTS = {".pgm", ".png"}
ALLOWED_VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov"}
BLOCKED_EXTS = {".sh", ".so", ".dll", ".exe", ".js", ".mjs", ".py", ".wasm", ".bat", ".ps1"}
MAX_MEDIA_BYTES = 200 * 1024 * 1024
MAX_DEPTH_BYTES = 25 * 1024 * 1024
URL_RE = re.compile(r"https://[^\s)\"'>]+")


def parse_issue_sections(body: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current = None
    buf: list[str] = []
    for line in (body or "").splitlines():
        if line.startswith("### "):
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current = line[4:].strip().lower()
            buf = []
        else:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()
    return sections


def extract_first_url(text: str) -> str | None:
    if not text or text.strip().lower() == "_no response_":
        return None
    m = URL_RE.search(text)
    return m.group(0) if m else None


def is_safe_https_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in ("localhost", "localhost.localdomain"):
        return False
    # Block literal private/loopback/link-local IPs (SSRF guard)
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    except ValueError:
        pass
    return True


def detect_magic(data: bytes) -> str:
    if len(data) < 12:
        return "unknown"
    if data[:4] == b"\x7fELF" or data[:2] == b"MZ" or data[:4] == b"\x00asm":
        return "executable"
    if data[:2] == b"#!":
        return "executable"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:2] == b"P6":
        return "ppm"
    if data[:2] == b"P5":
        return "pgm"
    if data[4:8] == b"ftyp":
        return "mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm_mkv"
    return "unknown"


def guess_ext_from_url_and_magic(url: str, magic: str, fallback: str) -> str:
    path_ext = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if path_ext in BLOCKED_EXTS:
        raise ValueError(f"Blocked executable extension: {path_ext}")
    magic_map = {
        "png": ".png",
        "jpeg": ".jpg",
        "webp": ".webp",
        "ppm": ".ppm",
        "pgm": ".pgm",
        "mp4": ".mp4",
        "webm_mkv": path_ext if path_ext in (".webm", ".mkv") else ".webm",
    }
    return magic_map.get(magic, path_ext or fallback)


def validate_bytes(data: bytes, kind: str, role: str) -> str:
    if not data:
        raise ValueError(f"{role} is empty")
    limit = MAX_DEPTH_BYTES if role == "depth" else MAX_MEDIA_BYTES
    if len(data) > limit:
        raise ValueError(f"{role} exceeds {limit} bytes")
    magic = detect_magic(data)
    if magic == "executable":
        raise ValueError(f"{role} rejected: executable binary detected")
    if role == "depth":
        if magic not in ("pgm", "png"):
            raise ValueError(f"depth map must be PGM or PNG (got {magic})")
    elif kind == "video":
        if magic not in ("mp4", "webm_mkv"):
            raise ValueError(f"video must be MP4/WebM/MKV (got {magic})")
    else:
        if magic not in ("png", "jpeg", "webp", "ppm"):
            raise ValueError(f"{kind} media must be PNG/JPEG/WebP/PPM (got {magic})")
    return magic


def download_https(url: str, max_bytes: int) -> bytes:
    if not is_safe_https_url(url):
        raise ValueError(f"Unsafe or non-HTTPS URL: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "Purrallax-Approval-Bot/1.0"})
    token = os.environ.get("GH_TOKEN")
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if token and host in ("github.com", "api.github.com"):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=60) as resp:
        chunks = []
        total = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError("Download exceeded size cap")
            chunks.append(chunk)
        return b"".join(chunks)


def make_thumbnail(media_path: Path, thumb_path: Path, kind: str, aspect: str = "landscape") -> None:
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    if aspect == "portrait":
        tw, th = 360, 640
    elif aspect == "square":
        tw, th = 512, 512
    else:
        tw, th = 640, 400
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(media_path)]
    if kind == "video":
        cmd += ["-ss", "00:00:00.5"]
    cmd += [
        "-frames:v", "1",
        "-vf", f"scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th}",
        "-q:v", "4",
        str(thumb_path),
    ]
    subprocess.run(cmd, check=True, timeout=60)


def probe_media(media_path: Path, kind: str) -> dict:
    meta = {"width": None, "height": None, "fps": None, "aspect": "landscape"}
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,avg_frame_rate,r_frame_rate",
                "-of", "json", str(media_path),
            ],
            timeout=15,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        streams = json.loads(out).get("streams", [])
        if streams:
            s = streams[0]
            w = int(s.get("width") or 0) or None
            h = int(s.get("height") or 0) or None
            meta["width"] = w
            meta["height"] = h
            if w and h:
                ratio = w / h
                if ratio >= 1.15:
                    meta["aspect"] = "landscape"
                elif ratio <= 0.87:
                    meta["aspect"] = "portrait"
                else:
                    meta["aspect"] = "square"
            if kind == "video":
                fr = s.get("avg_frame_rate") or s.get("r_frame_rate") or ""
                if "/" in fr:
                    n, d = fr.split("/", 1)
                    if float(d) > 0:
                        meta["fps"] = round(float(n) / float(d))
    except Exception:
        pass
    return meta


def make_preview_sprite(media_path: Path, sprite_path: Path, kind: str, frames: int = 12, fw: int | None = None, fh: int | None = None, aspect: str = "landscape") -> bool:
    if kind != "video":
        return False
    if fw is None or fh is None:
        if aspect == "portrait":
            fw, fh = 225, 400
        elif aspect == "square":
            fw, fh = 320, 320
        else:
            fw, fh = 384, 240
    sprite_path.parent.mkdir(parents=True, exist_ok=True)
    dur = 0.0
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)],
            timeout=15, stderr=subprocess.DEVNULL, text=True,
        ).strip()
        dur = float(out) if out else 0.0
    except Exception:
        dur = 0.0
    fps = (frames / dur) if dur > 0.5 else 2.0
    vf = f"fps={fps:.4f},scale={fw}:{fh}:force_original_aspect_ratio=increase,crop={fw}:{fh},tile={frames}x1"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(media_path), "-frames:v", "1", "-vf", vf, "-q:v", "6", str(sprite_path)]
    try:
        subprocess.run(cmd, check=True, timeout=60)
        return sprite_path.is_file()
    except Exception:
        return False


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_entry(
    *,
    title: str,
    author: str,
    kind: str,
    media_bytes: bytes,
    media_url_src: str,
    depth_bytes: bytes | None,
    depth_url_src: str | None,
    repo: str,
    index_path: Path,
    thumbs_dir: Path,
    out_dir: Path,
    entry_id: str | None = None,
) -> dict:
    title = title.strip()[:80]
    author = re.sub(r"[^A-Za-z0-9._-]", "", author.strip())[:40] or "anonymous"
    kind = kind.strip().lower()
    if not title:
        raise ValueError("Title is required")
    if kind not in ALLOWED_KINDS:
        raise ValueError(f"Invalid kind: {kind}")

    media_magic = validate_bytes(media_bytes, kind, "media")
    media_ext = guess_ext_from_url_and_magic(media_url_src, media_magic, ".mp4" if kind == "video" else ".png")
    if kind == "parallax" and (depth_bytes is None or depth_url_src is None):
        raise ValueError("Parallax submission requires a depth map (.pgm or .png)")

    depth_ext = None
    if depth_bytes is not None and depth_url_src is not None:
        depth_magic = validate_bytes(depth_bytes, kind, "depth")
        depth_ext = guess_ext_from_url_and_magic(depth_url_src, depth_magic, ".pgm")

    wid = entry_id or f"{re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')[:28]}-{sha256_hex(media_bytes)[:8]}"
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    media_asset = f"{wid}{media_ext}"
    media_file = assets_dir / media_asset
    media_file.write_bytes(media_bytes)

    probed = probe_media(media_file, kind)
    thumb_rel = f"thumbs/{wid}.jpg"
    make_thumbnail(media_file, thumbs_dir / f"{wid}.jpg", kind, aspect=probed["aspect"])
    preview_rel = f"thumbs/{wid}-preview.jpg"
    has_preview = make_preview_sprite(media_file, thumbs_dir / f"{wid}-preview.jpg", kind, aspect=probed["aspect"])

    release_base = f"https://github.com/{repo}/releases/download/wallpapers"
    raw_base = f"https://raw.githubusercontent.com/{repo}/main"

    entry: dict = {
        "id": wid,
        "title": title,
        "author": author,
        "kind": kind,
        "width": probed["width"],
        "height": probed["height"],
        "fps": probed["fps"],
        "aspect": probed["aspect"],
        "upvotes": 0,
        "media_filename": media_asset,
        "media_url": f"{release_base}/{media_asset}",
        "media_size": len(media_bytes),
        "media_sha256": sha256_hex(media_bytes),
        "depth_filename": None,
        "depth_url": None,
        "depth_sha256": None,
        "thumb_url": f"{raw_base}/{thumb_rel}",
        "preview_url": f"{raw_base}/{preview_rel}" if has_preview else None,
        "preview_frames": 12 if has_preview else 0,
        "created_at": int(time.time()),
    }

    if depth_bytes is not None and depth_ext is not None:
        depth_asset = f"{wid}-depth{depth_ext}"
        (assets_dir / depth_asset).write_bytes(depth_bytes)
        entry["depth_filename"] = depth_asset
        entry["depth_url"] = f"{release_base}/{depth_asset}"
        entry["depth_sha256"] = sha256_hex(depth_bytes)

    index_data = {"version": 1, "wallpapers": []}
    if index_path.is_file():
        index_data = json.loads(index_path.read_text("utf-8"))
    wallpapers = [w for w in index_data.get("wallpapers", []) if w.get("id") != wid]
    wallpapers.insert(0, entry)
    index_data["version"] = 1
    index_data["wallpapers"] = wallpapers

    tmp = index_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(index_data, indent=2) + "\n", "utf-8")
    tmp.replace(index_path)

    (out_dir / "entry.json").write_text(json.dumps(entry, indent=2) + "\n", "utf-8")
    return entry


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue-number", required=True)
    ap.add_argument("--author", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    body = os.environ.get("ISSUE_BODY", "")
    sections = parse_issue_sections(body)
    title = sections.get("title", "")
    kind = sections.get("type", "").lower()
    media_url = extract_first_url(sections.get("wallpaper file", ""))
    depth_url = extract_first_url(sections.get("depth map (parallax only)", ""))

    if not media_url:
        raise SystemExit("error: no HTTPS attachment URL found under 'Wallpaper file'")

    media_bytes = download_https(media_url, MAX_MEDIA_BYTES)
    depth_bytes = download_https(depth_url, MAX_DEPTH_BYTES) if depth_url else None

    entry = build_entry(
        title=title,
        author=args.author,
        kind=kind,
        media_bytes=media_bytes,
        media_url_src=media_url,
        depth_bytes=depth_bytes,
        depth_url_src=depth_url,
        repo=args.repo,
        index_path=Path("index.json"),
        thumbs_dir=Path("thumbs"),
        out_dir=Path(args.out_dir),
    )
    print(f"staged {entry['id']} ({entry['kind']}, {entry['media_size']} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
