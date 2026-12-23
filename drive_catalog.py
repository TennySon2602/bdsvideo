"""Scan Google Drive folders via gdrive CLI with polite rate-limit handling."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import (
    CATALOG_PATH,
    DRIVE_FOLDERS,
    IMAGE_EXTENSIONS,
    IMAGE_MIMES,
    SHORT_VIDEO_FOLDER_KEYWORDS,
    VIDEO_EXTENSIONS,
    VIDEO_MIME_PREFIX,
)


def run_gdrive_ls(folder_id: str, max_retries: int = 6) -> list[dict[str, Any]]:
    """Run `gdrive readonly ls <folder_id> --max 200 --json` with retry/backoff on 403 rate limits."""
    gdrive_bin = shutil.which("gdrive") or "gdrive"
    cmd = [gdrive_bin, "readonly", "ls", folder_id, "--max", "200", "--json"]
    delay = 3.0
    for attempt in range(1, max_retries + 1):
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode == 0:
            raw = proc.stdout.strip()
            if not raw:
                return []
            data = json.loads(raw)
            if isinstance(data, dict) and "files" in data:
                return data["files"]
            if isinstance(data, list):
                return data
            return []

        err = (proc.stderr or "") + (proc.stdout or "")
        if "RATE_LIMIT_EXCEEDED" in err or "rateLimitExceeded" in err or "403" in err:
            wait_s = delay * attempt
            print(f"  [rate-limit] folder {folder_id}, retrying in {wait_s:.0f}s (attempt {attempt}/{max_retries})...")
            time.sleep(wait_s)
            continue
        raise RuntimeError(f"gdrive ls failed for {folder_id}: {err.strip()}")

    raise RuntimeError(f"gdrive ls exhausted retries for {folder_id}")


def detect_hotline_variant(name: str, folder_path: str) -> str:
    """Classify whether a short video includes a hotline or not (NFC-normalized)."""
    combined = unicodedata.normalize("NFC", f"{folder_path} {name}").lower()
    no_patterns = [
        "không hotline",
        "khong hotline",
        "ko hotline",
        "ko có hotline",
        "không có hotline",
        "no_hotline",
        "no hotline",
    ]
    if any(p in combined for p in no_patterns):
        return "no_hotline"
    if "hotline" in combined:
        return "with_hotline"
    return "unspecified"


def extract_script_key(name: str) -> str:
    """Normalize short video filename to identify the underlying creative/script (ignoring hotline suffix)."""
    stem = unicodedata.normalize("NFC", Path(name).stem).lower()
    stem = re.sub(r"^copy of\s+", "", stem)
    stem = re.sub(r"[\s_-]*\(?\s*(có|co|không|khong|ko|no)[\s_-]*(có[\s_-]*)?hotline\s*\)?", "", stem)
    stem = re.sub(r"[\s_-]*hotline(\(\d+\))?", "", stem)
    stem = re.sub(r"[\s_-]+v\d+$", "", stem)
    stem = re.sub(r"\s+", " ", stem).strip(" -_()")
    return stem or unicodedata.normalize("NFC", Path(name).stem).lower()


def is_short_video_path(folder_path: str) -> bool:
    low = folder_path.lower()
    return any(k in low for k in SHORT_VIDEO_FOLDER_KEYWORDS)


def scan_folder_recursive(
    folder_id: str,
    root_label: str,
    kind: str,
    rel_path: str = "",
    pace_seconds: float = 0.6,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Recursively list files in a Drive folder, separating valid media from skipped items."""
    time.sleep(pace_seconds)
    entries = run_gdrive_ls(folder_id)
    valid: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    current_path = f"{root_label}/{rel_path}".rstrip("/") if rel_path else root_label

    for item in entries:
        fid = item.get("id")
        name = item.get("name", "")
        mime = item.get("mimeType") or item.get("type") or ""
        size = int(item.get("size") or 0)
        ext = Path(name).suffix.lower()

        if mime == "application/vnd.google-apps.folder" or mime == "folder":
            if name.strip().lower() in ("_sources", "sources"):
                continue
            sub_rel = f"{rel_path}/{name}".lstrip("/")
            print(f"  Scanning [{root_label}] -> {sub_rel}", flush=True)
            sub_valid, sub_skipped = scan_folder_recursive(
                fid, root_label, kind, sub_rel, pace_seconds=pace_seconds
            )
            valid.extend(sub_valid)
            skipped.extend(sub_skipped)
            continue

        record = {
            "id": fid,
            "name": name,
            "mime_type": mime,
            "size_bytes": size,
            "folder_path": current_path,
            "subfolder": rel_path,
            "drive_url": f"https://drive.google.com/file/d/{fid}/view",
            "direct_download_url": f"https://drive.google.com/uc?export=download&id={fid}",
        }

        if kind == "video":
            is_vid = mime.startswith(VIDEO_MIME_PREFIX) or (
                ext in VIDEO_EXTENSIONS and not mime.startswith("audio/")
            )
            # Some Drive videos lack extension (e.g., "Copy of Lynn Times ... _sale 9")
            if is_vid:
                vid_type = "short_video" if is_short_video_path(current_path) else "normal_video"
                record["media_type"] = vid_type
                if vid_type == "short_video":
                    record["hotline_variant"] = detect_hotline_variant(name, current_path)
                    record["script_key"] = extract_script_key(name)
                valid.append(record)
            else:
                record["skip_reason"] = f"non-video ({mime or ext})"
                skipped.append(record)
        else:
            is_img = mime in IMAGE_MIMES or (ext in IMAGE_EXTENSIONS and "photoshop" not in mime)
            if is_img:
                record["media_type"] = f"image_{kind}"
                valid.append(record)
            else:
                record["skip_reason"] = f"non-web-image ({mime or ext})"
                skipped.append(record)

    return valid, skipped


def build_catalog() -> dict[str, Any]:
    """Scan all configured Drive media folders and save data/drive_catalog.json."""
    print("=== Scanning Video - TVC ===")
    videos, skipped_v = scan_folder_recursive(
        DRIVE_FOLDERS["video_tvc"]["id"],
        DRIVE_FOLDERS["video_tvc"]["label"],
        kind="video",
    )

    print("=== Scanning 3. Mặt bằng ===")
    mat_bang, skipped_mb = scan_folder_recursive(
        DRIVE_FOLDERS["mat_bang"]["id"],
        DRIVE_FOLDERS["mat_bang"]["label"],
        kind="mat_bang",
    )

    print("=== Scanning 2. Phối cảnh dự án ===")
    phoi_canh, skipped_pc = scan_folder_recursive(
        DRIVE_FOLDERS["phoi_canh"]["id"],
        DRIVE_FOLDERS["phoi_canh"]["label"],
        kind="phoi_canh",
    )

    short_videos = [v for v in videos if v["media_type"] == "short_video"]
    normal_videos = [v for v in videos if v["media_type"] == "normal_video"]

    catalog = {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "short_videos": len(short_videos),
            "normal_videos": len(normal_videos),
            "images_mat_bang": len(mat_bang),
            "images_phoi_canh": len(phoi_canh),
            "skipped_non_media": len(skipped_v) + len(skipped_mb) + len(skipped_pc),
        },
        "short_videos": short_videos,
        "normal_videos": normal_videos,
        "images_mat_bang": mat_bang,
        "images_phoi_canh": phoi_canh,
        "skipped": skipped_v + skipped_mb + skipped_pc,
    }

    CATALOG_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nCatalog saved to:", CATALOG_PATH)
    print("Summary:", json.dumps(catalog["summary"], ensure_ascii=False))
    return catalog


if __name__ == "__main__":
    build_catalog()
