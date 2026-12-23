"""Short-video anti-duplication engine (sliding window = 10 videos) and state manager."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import DEFAULT_HOTLINE_MODE, HISTORY_PATH, SHORT_DEDUP_WINDOW


def load_history(path: Path = HISTORY_PATH) -> dict[str, Any]:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("next_slot_index", 0)
        data.setdefault("last_post_at", "")
        data.setdefault("posts_log", [])
        data.setdefault("short_video_history", [])
        data.setdefault("normal_video_history", [])
        data.setdefault("image_post_history", [])
        return data
    return {
        "next_slot_index": 0,
        "last_post_at": "",
        "posts_log": [],
        "short_video_history": [],
        "normal_video_history": [],
        "image_post_history": [],
    }


def save_history(history: dict[str, Any], path: Path = HISTORY_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


def filter_shorts_by_hotline(
    short_videos: list[dict[str, Any]],
    hotline_mode: str = DEFAULT_HOTLINE_MODE,
) -> list[dict[str, Any]]:
    if hotline_mode == "no_hotline":
        return [v for v in short_videos if v.get("hotline_variant") in ("no_hotline", "unspecified")]
    if hotline_mode == "with_hotline":
        return [v for v in short_videos if v.get("hotline_variant") in ("with_hotline", "unspecified")]
    return list(short_videos)


def get_recent_window(history: dict[str, Any], window: int = SHORT_DEDUP_WINDOW) -> tuple[set[str], set[str]]:
    """Return sets of file IDs and normalized script keys from the last `window` uploaded shorts."""
    recent = history.get("short_video_history", [])[-window:]
    recent_ids = {item["id"] for item in recent if item.get("id")}
    recent_scripts = {item["script_key"] for item in recent if item.get("script_key")}
    return recent_ids, recent_scripts


def is_short_duplicate(
    video: dict[str, Any],
    history: dict[str, Any],
    window: int = SHORT_DEDUP_WINDOW,
) -> tuple[bool, str]:
    """Check if `video` collides with any of the last `window` uploaded short videos."""
    recent_ids, recent_scripts = get_recent_window(history, window=window)
    if video["id"] in recent_ids:
        return True, f"Trung file ID voi {window} video short gan nhat"
    script_key = video.get("script_key")
    if script_key and script_key in recent_scripts:
        return True, f"Trung kich ban '{script_key}' (ban co/khong hotline) trong {window} video short gan nhat"
    return False, ""


def select_next_short_video(
    short_videos: list[dict[str, Any]],
    history: dict[str, Any],
    candidate_id: str | None = None,
    hotline_mode: str = DEFAULT_HOTLINE_MODE,
    window: int = SHORT_DEDUP_WINDOW,
) -> dict[str, Any]:
    """Select the next short video to upload straight away, enforcing the 10-video dedup window.

    - If `candidate_id` is provided and NOT in the last `window` uploads, use it.
    - If `candidate_id` IS duplicate within the last `window` uploads, automatically switch
      to an eligible non-duplicate video and report the swap.
    - Once `window` (10) other videos have been uploaded, previously uploaded videos become
      eligible again in least-recently-used order.
    """
    pool = filter_shorts_by_hotline(short_videos, hotline_mode=hotline_mode)
    if not pool:
        raise ValueError(f"Khong co short video nao phu hop voi che do hotline='{hotline_mode}'.")

    swapped_from: dict[str, Any] | None = None
    swap_reason = ""

    if candidate_id:
        candidate = next((v for v in pool if v["id"] == candidate_id), None)
        if candidate is not None:
            dup, reason = is_short_duplicate(candidate, history, window=window)
            if not dup:
                return {
                    "selected": candidate,
                    "swapped": False,
                    "swapped_from": None,
                    "reason": "Video de xuat hop le (khong trung trong 10 video gan nhat).",
                    "window_size": window,
                }
            swapped_from = candidate
            swap_reason = reason

    # Build upload counts & last-uploaded index so we prioritize never-uploaded, then oldest-uploaded
    short_hist = history.get("short_video_history", [])
    last_pos: dict[str, int] = {}
    upload_count: dict[str, int] = {}
    for idx, rec in enumerate(short_hist):
        vid_id = rec.get("id")
        if vid_id:
            last_pos[vid_id] = idx
            upload_count[vid_id] = upload_count.get(vid_id, 0) + 1

    eligible: list[dict[str, Any]] = []
    for vid in pool:
        dup, _ = is_short_duplicate(vid, history, window=window)
        if not dup:
            eligible.append(vid)

    if not eligible:
        raise RuntimeError(
            f"Kho short video co {len(pool)} video, nho hon cua so chong trung lap ({window}). "
            "Hay giam SHORT_DEDUP_WINDOW hoac bo sung them short video."
        )

    # Sort eligible: never uploaded first (-1), then least recently uploaded, then fewest uploads
    eligible.sort(
        key=lambda v: (
            upload_count.get(v["id"], 0) > 0,
            last_pos.get(v["id"], -1),
            upload_count.get(v["id"], 0),
            v["name"].lower(),
        )
    )
    chosen = eligible[0]
    was_reused = upload_count.get(chosen["id"], 0) > 0

    if swapped_from:
        reason = (
            f"Da tu dong doi video vi '{swapped_from['name']}' bi trung ({swap_reason}) "
            f"-> chuyen sang '{chosen['name']}'."
        )
    elif was_reused:
        reason = (
            f"Video da qua chu ky >= {window} video khac, duoc phep tai su dung ma khong tinh trung lap."
        )
    else:
        reason = "Chon video chua tung dang trong kho short."

    return {
        "selected": chosen,
        "swapped": swapped_from is not None,
        "swapped_from": swapped_from,
        "reused_after_window": was_reused,
        "reason": reason,
        "window_size": window,
        "eligible_count": len(eligible),
    }


def record_short_upload(
    video: dict[str, Any],
    history: dict[str, Any],
    destination: str = "pending",
    post_url: str = "",
) -> None:
    history.setdefault("short_video_history", []).append(
        {
            "id": video["id"],
            "name": video["name"],
            "script_key": video.get("script_key", ""),
            "hotline_variant": video.get("hotline_variant", "unspecified"),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "destination": destination,
            "post_url": post_url,
        }
    )
