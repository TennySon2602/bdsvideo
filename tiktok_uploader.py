"""TikTok Publisher supporting Zernio (formerly Late) and Upload-Post audited APIs.

Default provider: Zernio (https://api.zernio.com/v1) — offers a Free Tier and audited
TikTok Direct Post (PUBLIC_TO_EVERYONE) for both Videos and Photo Carousels.
Optional provider: Upload-Post (https://api.upload-post.com/api).
"""

from __future__ import annotations

import mimetypes
import os
from pathlib import Path
from typing import Any

import requests
from PIL import Image

ZERNIO_BASE = "https://api.zernio.com/v1"
UPLOAD_POST_BASE = "https://api.upload-post.com/api"
LOCAL_ENV_PATH = Path(__file__).resolve().parent / ".env"


def _load_local_env() -> None:
    if not LOCAL_ENV_PATH.exists():
        return
    for raw in LOCAL_ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        val = v.strip().strip("\"'")
        if val:
            os.environ.setdefault(k.strip(), val)


def detect_tiktok_provider() -> tuple[str, str]:
    """Return (provider_name, api_key). Prefers Zernio, falls back to Upload-Post."""
    _load_local_env()
    zernio_key = (os.environ.get("ZERNIO_API_KEY") or "").strip()
    if zernio_key:
        return "zernio", zernio_key
    up_key = (os.environ.get("UPLOAD_POST_API_KEY") or "").strip()
    if up_key:
        return "upload_post", up_key
    return "", ""


def ensure_tiktok_jpeg(img_path: Path, max_dim: int = 1920) -> Path:
    """TikTok Photo Carousels only accept JPEG/WebP (NOT PNG). Convert & optimize to JPEG."""
    out_path = img_path.with_name(f"{img_path.stem}_tt.jpg")
    with Image.open(img_path) as im:
        im = im.convert("RGB")
        im.thumbnail((max_dim, max_dim))
        im.save(out_path, format="JPEG", quality=88, optimize=True)
    return out_path


# ---------------------------------------------------------------------------
# ZERNIO (formerly Late) PROVIDER — https://docs.zernio.com
# ---------------------------------------------------------------------------

def _zernio_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


def zernio_find_tiktok_account(api_key: str) -> dict[str, Any]:
    """Find the connected TikTok accountId in Zernio (or use ZERNIO_TIKTOK_ACCOUNT_ID env)."""
    _load_local_env()
    explicit_id = (os.environ.get("ZERNIO_TIKTOK_ACCOUNT_ID") or "").strip()
    if explicit_id:
        return {"accountId": explicit_id, "source": "env"}

    headers = _zernio_headers(api_key)
    for endpoint in ("/accounts", "/profiles"):
        r = requests.get(f"{ZERNIO_BASE}{endpoint}", headers=headers, timeout=20)
        if not r.ok:
            continue
        payload = r.json()
        # Handle either {"accounts": [...]} or {"profiles": [...]} or raw list
        items: list[dict[str, Any]] = []
        if isinstance(payload, list):
            items = payload
        elif isinstance(payload, dict):
            for key in ("accounts", "data", "profiles"):
                val = payload.get(key)
                if isinstance(val, list):
                    items.extend(val)

        for item in items:
            plat = str(item.get("platform", "")).lower()
            if plat == "tiktok":
                acc_id = item.get("_id") or item.get("id") or item.get("accountId")
                if acc_id:
                    return {
                        "accountId": str(acc_id),
                        "username": item.get("username") or item.get("displayName") or "",
                        "source": endpoint,
                    }
            # Nested accounts inside a profile object
            for sub in item.get("accounts") or []:
                if str(sub.get("platform", "")).lower() == "tiktok":
                    acc_id = sub.get("_id") or sub.get("id") or sub.get("accountId")
                    if acc_id:
                        return {
                            "accountId": str(acc_id),
                            "username": sub.get("username") or sub.get("displayName") or "",
                            "source": endpoint,
                        }

    raise RuntimeError(
        "Chua tim thay tai khoan TikTok nao duoc ket noi trong Zernio. "
        "Hay dang nhap https://zernio.com -> Connect TikTok (hoac dat ZERNIO_TIKTOK_ACCOUNT_ID)."
    )


def zernio_upload_media(api_key: str, file_path: Path, content_type: str | None = None) -> str:
    """Upload a local video/image to Zernio storage via presigned URL and return `publicUrl`."""
    if not content_type:
        guessed, _ = mimetypes.guess_type(str(file_path))
        content_type = guessed or "application/octet-stream"

    presign = requests.post(
        f"{ZERNIO_BASE}/media/presign",
        headers=_zernio_headers(api_key),
        json={"filename": file_path.name, "contentType": content_type},
        timeout=30,
    )
    if not presign.ok:
        raise RuntimeError(f"Zernio presign failed ({presign.status_code}): {presign.text}")
    pdata = presign.json()
    upload_url = pdata.get("uploadUrl")
    public_url = pdata.get("publicUrl")
    if not upload_url or not public_url:
        raise RuntimeError(f"Unexpected Zernio presign response: {pdata}")

    with open(file_path, "rb") as f:
        put_res = requests.put(
            upload_url,
            headers={"Content-Type": content_type},
            data=f,
            timeout=600,
        )
    if not put_res.ok:
        raise RuntimeError(f"Zernio media PUT failed ({put_res.status_code}): {put_res.text[:400]}")
    return str(public_url)


def zernio_publish_tiktok(
    api_key: str,
    caption: str,
    media_items: list[dict[str, str]],
    privacy_level: str = "PUBLIC_TO_EVERYONE",
    is_draft: bool = False,
) -> dict[str, Any]:
    """Publish a TikTok Video or Photo Carousel via Zernio POST /v1/posts."""
    acc = zernio_find_tiktok_account(api_key)
    account_id = acc["accountId"]

    tt_settings: dict[str, Any] = {
        "privacy_level": privacy_level,
        "allow_comment": True,
        "allow_duet": True,
        "allow_stitch": True,
        "content_preview_confirmed": True,
        "express_consent_given": True,
    }
    if is_draft:
        tt_settings["draft"] = True

    body = {
        "content": caption[:2200],
        "mediaItems": media_items,
        "platforms": [{"platform": "tiktok", "accountId": account_id}],
        "tiktokSettings": tt_settings,
        "publishNow": True,
    }
    res = requests.post(
        f"{ZERNIO_BASE}/posts",
        headers=_zernio_headers(api_key),
        json=body,
        timeout=120,
    )
    data = res.json() if res.text else {}
    if not res.ok:
        raise RuntimeError(f"Zernio TikTok publish failed ({res.status_code}): {data}")

    post_obj = data.get("post") if isinstance(data, dict) else data
    post_id = (post_obj or {}).get("_id") or (post_obj or {}).get("id") or data.get("id") or ""
    return {
        "provider": "zernio",
        "account_id": account_id,
        "post_id": str(post_id),
        "status": (post_obj or {}).get("status", "published"),
        "raw": data,
        "success": True,
    }


# ---------------------------------------------------------------------------
# UPLOAD-POST PROVIDER (OPTIONAL FALLBACK) — https://upload-post.com
# ---------------------------------------------------------------------------

def upload_post_publish_video(
    api_key: str,
    video_path: Path,
    caption: str,
    user_profile: str,
    privacy_level: str = "PUBLIC_TO_EVERYONE",
) -> dict[str, Any]:
    with open(video_path, "rb") as f:
        res = requests.post(
            f"{UPLOAD_POST_BASE}/upload",
            headers={"Authorization": f"Apikey {api_key}"},
            data={
                "user": user_profile,
                "platform[]": "tiktok",
                "title": caption[:2200],
                "privacy_level": privacy_level,
            },
            files={"video": (video_path.name, f, "video/mp4")},
            timeout=600,
        )
    data = res.json() if res.text else {}
    if not res.ok:
        raise RuntimeError(f"Upload-Post TikTok video failed ({res.status_code}): {data}")
    return {"provider": "upload_post", "raw": data, "success": True}


def upload_post_publish_photos(
    api_key: str,
    image_paths: list[Path],
    caption: str,
    user_profile: str,
    privacy_level: str = "PUBLIC_TO_EVERYONE",
) -> dict[str, Any]:
    files = []
    opened = []
    try:
        for p in image_paths:
            fh = open(p, "rb")
            opened.append(fh)
            files.append(("photos[]", (p.name, fh, "image/jpeg")))
        res = requests.post(
            f"{UPLOAD_POST_BASE}/upload_photos",
            headers={"Authorization": f"Apikey {api_key}"},
            data={
                "user": user_profile,
                "platform[]": "tiktok",
                "title": caption[:2200],
                "privacy_level": privacy_level,
            },
            files=files,
            timeout=300,
        )
    finally:
        for fh in opened:
            fh.close()
    data = res.json() if res.text else {}
    if not res.ok:
        raise RuntimeError(f"Upload-Post TikTok photos failed ({res.status_code}): {data}")
    return {"provider": "upload_post", "raw": data, "success": True}


# ---------------------------------------------------------------------------
# UNIFIED PUBLIC FUNCTIONS
# ---------------------------------------------------------------------------

def check_tiktok_connection() -> dict[str, Any]:
    provider, api_key = detect_tiktok_provider()
    if not provider:
        return {
            "connected": False,
            "reason": "Chua cai dat ZERNIO_API_KEY (hoac UPLOAD_POST_API_KEY).",
        }
    if provider == "zernio":
        acc = zernio_find_tiktok_account(api_key)
        return {"connected": True, "provider": "zernio", **acc}
    user_profile = os.environ.get("UPLOAD_POST_USER", "lynntimes-bds")
    return {"connected": True, "provider": "upload_post", "user": user_profile}


def upload_tiktok_video(
    file_path: Path | str,
    caption: str,
    privacy_level: str = "PUBLIC_TO_EVERYONE",
) -> dict[str, Any]:
    provider, api_key = detect_tiktok_provider()
    if not provider:
        raise RuntimeError("Thieu ZERNIO_API_KEY hoac UPLOAD_POST_API_KEY.")

    vid_path = Path(file_path)
    if not vid_path.exists():
        raise FileNotFoundError(f"Khong tim thay video: {vid_path}")

    if provider == "zernio":
        ct = "video/quicktime" if vid_path.suffix.lower() == ".mov" else "video/mp4"
        public_url = zernio_upload_media(api_key, vid_path, content_type=ct)
        return zernio_publish_tiktok(
            api_key,
            caption=caption,
            media_items=[{"type": "video", "url": public_url}],
            privacy_level=privacy_level,
        )

    user_profile = os.environ.get("UPLOAD_POST_USER", "lynntimes-bds")
    return upload_post_publish_video(api_key, vid_path, caption, user_profile, privacy_level=privacy_level)


def upload_tiktok_photo_carousel(
    image_paths: list[Path | str],
    caption: str,
    privacy_level: str = "PUBLIC_TO_EVERYONE",
) -> dict[str, Any]:
    provider, api_key = detect_tiktok_provider()
    if not provider:
        raise RuntimeError("Thieu ZERNIO_API_KEY hoac UPLOAD_POST_API_KEY.")
    if not image_paths:
        raise ValueError("Danh sach anh dang trong.")

    jpeg_paths: list[Path] = []
    try:
        for p in image_paths:
            jpeg_paths.append(ensure_tiktok_jpeg(Path(p)))

        if provider == "zernio":
            media_items = []
            for jp in jpeg_paths:
                pub_url = zernio_upload_media(api_key, jp, content_type="image/jpeg")
                media_items.append({"type": "image", "url": pub_url})
            return zernio_publish_tiktok(
                api_key,
                caption=caption,
                media_items=media_items,
                privacy_level=privacy_level,
            )

        user_profile = os.environ.get("UPLOAD_POST_USER", "lynntimes-bds")
        return upload_post_publish_photos(api_key, jpeg_paths, caption, user_profile, privacy_level=privacy_level)
    finally:
        for jp in jpeg_paths:
            if jp.exists():
                jp.unlink()
