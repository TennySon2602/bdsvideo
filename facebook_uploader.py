"""Facebook Page Publisher (Meta Graph API v21.0) for Lynn Times Nam Ha Noi.

Supports all 3 content formats required by the pipeline:
1. Short Videos  -> Facebook Reels (/{page_id}/video_reels, resumable upload, no re-encoding)
2. Normal Videos -> Facebook Page Video (graph-video/{page_id}/videos with promotional title + description)
3. Image Sets    -> Multi-Photo Page Post (/{page_id}/photos unpublished -> /{page_id}/feed attached_media)
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import requests

GRAPH_API_VERSION = "v21.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"
GRAPH_VIDEO_BASE = f"https://graph-video.facebook.com/{GRAPH_API_VERSION}"

# Fallback to shared Meta System User Token from dark_curiosity_automation if local .env omits token
FALLBACK_ENV_PATH = Path(r"C:\Users\ASUS\.gemini\antigravity\scratch\dark_curiosity_automation\.env")
LOCAL_ENV_PATH = Path(__file__).resolve().parent / ".env"


def _load_env_file(path: Path, keys_filter: set[str] | None = None) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip("\"'")
        if keys_filter and k not in keys_filter:
            continue
        if v:
            os.environ.setdefault(k, v)


def load_meta_credentials() -> tuple[str, str]:
    """Return (page_id, raw_token). Reads local .env first; falls back ONLY for the shared token."""
    _load_env_file(LOCAL_ENV_PATH)
    # Never inherit GTA's FB_PAGE_ID by accident! Only allow inheriting the shared System User Token.
    _load_env_file(FALLBACK_ENV_PATH, keys_filter={"FB_PAGE_ACCESS_TOKEN"})

    page_id = os.environ.get("BDS_FB_PAGE_ID") or os.environ.get("FB_PAGE_ID") or ""
    token = os.environ.get("BDS_FB_ACCESS_TOKEN") or os.environ.get("FB_PAGE_ACCESS_TOKEN") or ""
    return page_id.strip(), token.strip()


def list_accessible_pages(raw_token: str | None = None) -> list[dict[str, Any]]:
    """List all Facebook Pages accessible by the System User / User token."""
    _, default_tok = load_meta_credentials()
    tok = raw_token or default_tok
    if not tok:
        raise RuntimeError("Missing FB_PAGE_ACCESS_TOKEN.")
    r = requests.get(
        f"{GRAPH_BASE}/me/accounts",
        params={"fields": "id,name,category,tasks", "access_token": tok},
        timeout=20,
    )
    data = r.json()
    if r.status_code != 200:
        raise RuntimeError(f"Failed to list pages: {data}")
    return data.get("data", [])


def resolve_page_access_token(page_id: str, raw_token: str) -> str:
    """Exchange a Meta System User / User token for the specific Page Access Token."""
    r = requests.get(
        f"{GRAPH_BASE}/{page_id}",
        params={"fields": "access_token,name", "access_token": raw_token},
        timeout=20,
    )
    data = r.json()
    if r.status_code == 200 and data.get("access_token"):
        return data["access_token"]
    # If raw_token is already a Page Access Token, return as-is; otherwise raise clear error
    if r.status_code != 200:
        raise RuntimeError(
            f"Token hien tai khong co quyen truy cap Page ID {page_id}. "
            f"Hay gan Page nay cho System User trong Meta Business Settings. Chi tiet: {data}"
        )
    return raw_token


def upload_facebook_reel(
    file_path: Path | str,
    description: str = "",
    page_id: str | None = None,
    raw_token: str | None = None,
) -> dict[str, Any]:
    """Upload a vertical Short Video straight to Facebook Page Reels without re-encoding."""
    def_page, def_tok = load_meta_credentials()
    page_id = page_id or def_page
    raw_token = raw_token or def_tok
    if not page_id:
        raise ValueError("Chua cau hinh BDS_FB_PAGE_ID trong file .env (tranh up nham sang page cu).")

    token = resolve_page_access_token(page_id, raw_token)
    video_path = Path(file_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Khong tim thay file video: {video_path}")

    file_size = video_path.stat().st_size
    init_url = f"{GRAPH_BASE}/{page_id}/video_reels"

    # Phase 1: Start session
    init_res = requests.post(
        init_url,
        params={"upload_phase": "start", "access_token": token},
        timeout=30,
    )
    init_data = init_res.json()
    if init_res.status_code != 200 or "upload_url" not in init_data:
        raise RuntimeError(f"Khoi tao FB Reel that bai: {init_data}")

    video_id = init_data["video_id"]
    upload_url = init_data["upload_url"]

    # Phase 2: Stream raw bytes
    headers = {
        "Authorization": f"OAuth {token}",
        "offset": "0",
        "file_size": str(file_size),
        "Content-Type": "application/octet-stream",
    }
    with open(video_path, "rb") as f:
        up_res = requests.post(upload_url, headers=headers, data=f, timeout=300)
    if up_res.status_code != 200:
        raise RuntimeError(f"Upload du lieu FB Reel that bai: {up_res.text}")

    # Phase 3: Publish
    finish_params: dict[str, Any] = {
        "upload_phase": "finish",
        "access_token": token,
        "video_id": video_id,
        "video_state": "PUBLISHED",
    }
    if description:
        finish_params["description"] = description

    finish_res = requests.post(init_url, params=finish_params, timeout=60)
    finish_data = finish_res.json()
    if finish_res.status_code != 200 or not finish_data.get("success"):
        raise RuntimeError(f"Hoan tat FB Reel that bai: {finish_data}")

    return {
        "platform": "facebook_reels",
        "page_id": page_id,
        "video_id": video_id,
        "url": f"https://www.facebook.com/reel/{video_id}",
        "success": True,
    }


def upload_facebook_video(
    file_path: Path | str,
    title: str,
    description: str,
    page_id: str | None = None,
    raw_token: str | None = None,
) -> dict[str, Any]:
    """Upload a normal/landscape promotional video to Facebook Page with title + description."""
    def_page, def_tok = load_meta_credentials()
    page_id = page_id or def_page
    raw_token = raw_token or def_tok
    if not page_id:
        raise ValueError("Chua cau hinh BDS_FB_PAGE_ID trong file .env (tranh up nham sang page cu).")

    token = resolve_page_access_token(page_id, raw_token)
    video_path = Path(file_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Khong tim thay file video: {video_path}")

    url = f"{GRAPH_VIDEO_BASE}/{page_id}/videos"
    with open(video_path, "rb") as f:
        res = requests.post(
            url,
            data={
                "access_token": token,
                "title": title,
                "description": description,
            },
            files={"source": (video_path.name, f, "video/mp4")},
            timeout=600,
        )
    data = res.json()
    if res.status_code != 200 or "id" not in data:
        raise RuntimeError(f"Upload FB Video that bai: {data}")

    vid_id = data["id"]
    return {
        "platform": "facebook_video",
        "page_id": page_id,
        "video_id": vid_id,
        "url": f"https://www.facebook.com/{page_id}/videos/{vid_id}",
        "success": True,
    }


def upload_facebook_photo_album(
    image_paths: list[Path | str],
    message: str,
    page_id: str | None = None,
    raw_token: str | None = None,
) -> dict[str, Any]:
    """Upload multiple real-estate images as a single multi-photo Facebook Page post."""
    def_page, def_tok = load_meta_credentials()
    page_id = page_id or def_page
    raw_token = raw_token or def_tok
    if not page_id:
        raise ValueError("Chua cau hinh BDS_FB_PAGE_ID trong file .env (tranh up nham sang page cu).")
    if not image_paths:
        raise ValueError("Danh sach anh dang trong.")

    token = resolve_page_access_token(page_id, raw_token)
    attached_media: list[dict[str, str]] = []

    # Step 1: Upload each image as unpublished photo
    photo_url = f"{GRAPH_BASE}/{page_id}/photos"
    for p in image_paths:
        img_path = Path(p)
        if not img_path.exists():
            raise FileNotFoundError(f"Khong tim thay file anh: {img_path}")
        with open(img_path, "rb") as f:
            r = requests.post(
                photo_url,
                data={"published": "false", "access_token": token},
                files={"source": (img_path.name, f)},
                timeout=120,
            )
        d = r.json()
        if r.status_code != 200 or "id" not in d:
            raise RuntimeError(f"Upload anh '{img_path.name}' that bai: {d}")
        attached_media.append({"media_fbid": d["id"]})

    # Step 2: Create feed post attaching all uploaded photos + brochure caption
    feed_payload: dict[str, Any] = {
        "message": message,
        "access_token": token,
    }
    for idx, media in enumerate(attached_media):
        feed_payload[f"attached_media[{idx}]"] = json.dumps(media)

    feed_res = requests.post(f"{GRAPH_BASE}/{page_id}/feed", data=feed_payload, timeout=60)
    feed_data = feed_res.json()
    if feed_res.status_code != 200 or "id" not in feed_data:
        raise RuntimeError(f"Dang bai viet album anh that bai: {feed_data}")

    post_id = feed_data["id"]
    return {
        "platform": "facebook_photo_album",
        "page_id": page_id,
        "post_id": post_id,
        "photo_count": len(attached_media),
        "url": f"https://www.facebook.com/{post_id}",
        "success": True,
    }


def post_facebook_comment(
    object_id: str,
    message: str,
    page_id: str | None = None,
    raw_token: str | None = None,
    retries: int = 3,
    retry_delay_s: int = 20,
) -> dict[str, Any]:
    """Post a single first comment on a published Facebook Video, Reel, or Photo Album post.

    Requires Meta permission `pages_manage_engagement` on the token.
    Uses retry/backoff because newly published Reels/Videos sometimes need ~20-60s
    before Facebook attaches the commentable node.
    """
    def_page, def_tok = load_meta_credentials()
    page_id = page_id or def_page
    raw_token = raw_token or def_tok
    if not page_id:
        raise ValueError("Chua cau hinh BDS_FB_PAGE_ID.")
    token = resolve_page_access_token(page_id, raw_token)

    targets = [object_id]
    # For videos/reels without underscore, also check the latest Page feed post ID as fallback
    if "_" not in str(object_id):
        try:
            r_latest = requests.get(
                f"{GRAPH_BASE}/{page_id}/posts",
                params={"fields": "id", "limit": 1, "access_token": token},
                timeout=15,
            )
            latest_data = r_latest.json().get("data", [])
            if latest_data and latest_data[0].get("id"):
                targets.append(latest_data[0]["id"])
        except Exception:
            pass

    last_err = None
    for attempt in range(1, retries + 1):
        for target_id in targets:
            res = requests.post(
                f"{GRAPH_BASE}/{target_id}/comments",
                data={"message": message, "access_token": token},
                timeout=30,
            )
            data = res.json()
            if res.status_code == 200 and data.get("id"):
                return {
                    "comment_id": data["id"],
                    "object_id": target_id,
                    "success": True,
                }
            last_err = data
            # Fail fast if token explicitly lacks pages_manage_engagement permission
            if isinstance(data, dict) and data.get("error", {}).get("code") == 200:
                raise RuntimeError(
                    "Token thieu quyen 'pages_manage_engagement' de tu dong binh luan. "
                    f"Chi tiet: {data}"
                )
        if attempt < retries:
            time.sleep(retry_delay_s)

    raise RuntimeError(f"Dang First Comment that bai cho object {object_id}: {last_err}")
