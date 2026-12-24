"""Main Auto-Posting Pipeline for Lynn Times Onsen Retreat Nam Ha Noi.

Facebook Page target: Onsen Fuji - Bất Động Sản Nghỉ Dưỡng & Đô Thị Cao Cấp (BDS_FB_PAGE_ID)

Rotation Order (--mode fb-auto):
  Slot 0: Video bình thường (Facebook Page Video + tiêu đề quảng bá + mô tả)
  Slot 1: Short Video không hotline (Facebook Reels, upload thẳng, chống trùng 10 video gần nhất)
  Slot 2: Album Hình ảnh (Mặt bằng / Phối cảnh + nội dung từ Brochure _view)
  -> Lặp lại luân phiên 0 -> 1 -> 2 -> 0...
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from config import (
    CATALOG_PATH,
    DEFAULT_HOTLINE_MODE,
    DOWNLOAD_DIR,
    ENABLE_FIRST_COMMENT,
    FIRST_COMMENT_DELAY_MAX_S,
    FIRST_COMMENT_DELAY_MIN_S,
    HISTORY_PATH,
    MAX_IMAGE_DIMENSION,
    MAX_IMAGE_UPLOAD_MB,
    MIN_POST_INTERVAL_HOURS,
    OUTPUT_DIR,
    ROTATION_ORDER,
    SHORT_DEDUP_WINDOW,
    TIKTOK_HISTORY_PATH,
    TIKTOK_MIN_POST_INTERVAL_HOURS,
    TIKTOK_ROTATION_ORDER,
)
from content_generator import (
    generate_first_comment,
    generate_image_posts,
    generate_normal_video_content,
    generate_tiktok_caption,
    load_knowledge_base,
)
from dedup_scheduler import (
    load_history,
    record_short_upload,
    save_history,
    select_next_short_video,
)
from drive_catalog import build_catalog
from facebook_uploader import (
    list_accessible_pages,
    load_meta_credentials,
    post_facebook_comment,
    resolve_page_access_token,
    upload_facebook_photo_album,
    upload_facebook_reel,
    upload_facebook_video,
)
from tiktok_uploader import (
    check_tiktok_connection,
    upload_tiktok_photo_carousel,
    upload_tiktok_video,
)


def load_or_scan_catalog(rescan: bool = False) -> dict[str, Any]:
    if rescan or not CATALOG_PATH.exists():
        return build_catalog()
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def download_drive_file(file_id: str, dest: Path) -> Path:
    """Download a Google Drive file directly via public download URL (works in GitHub Actions).
    Falls back to local `gdrive` CLI if available.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    direct_url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"

    try:
        with requests.get(direct_url, stream=True, allow_redirects=True, timeout=180) as r:
            r.raise_for_status()
            ct = (r.headers.get("content-type") or "").lower()
            if "text/html" in ct:
                raise RuntimeError(f"Drive returned HTML instead of binary for {file_id} (check sharing permissions)")
            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        f.write(chunk)
        if dest.stat().st_size > 1024:
            return dest
    except Exception as http_err:
        gdrive_bin = shutil.which("gdrive")
        if not gdrive_bin:
            raise RuntimeError(f"Cloud Drive download failed for {file_id}: {http_err}") from http_err
        proc = subprocess.run(
            [gdrive_bin, "readonly", "download", file_id, "--out", str(dest)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Download failed for {file_id}: {proc.stderr or proc.stdout}") from http_err
    return dest


def optimize_image_if_needed(img_path: Path) -> Path:
    """Resize/compress oversized real-estate JPGs (>6MB) for fast Facebook upload."""
    size_mb = img_path.stat().st_size / (1024 * 1024)
    if size_mb <= MAX_IMAGE_UPLOAD_MB:
        return img_path

    out_path = img_path.with_name(f"{img_path.stem}_web.jpg")
    with Image.open(img_path) as im:
        im = im.convert("RGB")
        im.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION))
        im.save(out_path, format="JPEG", quality=85, optimize=True)
    return out_path


def _check_anti_spam_cooldown(
    history: dict[str, Any],
    force: bool = False,
    min_hours: float = MIN_POST_INTERVAL_HOURS,
) -> tuple[bool, str]:
    if force:
        return True, "Bypass cooldown (--force)."
    last_ts = history.get("last_post_at")
    if not last_ts:
        return True, "First post on page."
    try:
        last_dt = datetime.fromisoformat(last_ts.replace("Z", "+00:00"))
    except ValueError:
        return True, "No valid previous timestamp."
    elapsed_hours = (datetime.now(timezone.utc) - last_dt).total_seconds() / 3600.0
    if elapsed_hours < min_hours:
        return (
            False,
            f"Anti-spam guard: bai gan nhat moi dang {elapsed_hours:.2f}h truoc (< {min_hours}h). Bo qua luot nay.",
        )
    return True, f"OK ({elapsed_hours:.2f}h since last post)."


def _pick_least_recently_posted(items: list[dict[str, Any]], hist_list: list[dict[str, Any]], key: str) -> dict[str, Any]:
    counts: dict[str, int] = {}
    last_idx: dict[str, int] = {}
    for idx, rec in enumerate(hist_list):
        k = rec.get(key)
        if k:
            counts[k] = counts.get(k, 0) + 1
            last_idx[k] = idx
    ranked = sorted(
        items,
        key=lambda x: (counts.get(x[key], 0), last_idx.get(x[key], -1)),
    )
    return ranked[0]


def run_dry_run(catalog: dict[str, Any], hotline_mode: str = DEFAULT_HOTLINE_MODE) -> dict[str, Any]:
    kb = load_knowledge_base()
    short_videos = catalog["short_videos"]
    normal_videos = catalog["normal_videos"]
    mat_bang = catalog["images_mat_bang"]
    phoi_canh = catalog["images_phoi_canh"]

    normal_posts = [generate_normal_video_content(v, kb) for v in normal_videos]
    image_posts = generate_image_posts(mat_bang, phoi_canh, kb)

    sim_history: dict[str, Any] = {"short_video_history": []}
    short_simulation: list[dict[str, Any]] = []

    steps = min(14, max(12, len(short_videos)))
    first_chosen_id: str | None = None

    for step in range(1, steps + 1):
        candidate_id = None
        test_note = ""
        if step == 5 and first_chosen_id:
            candidate_id = first_chosen_id
            test_note = "TEST_COLLISION_WITHIN_10"
        elif step == 12 and first_chosen_id:
            candidate_id = first_chosen_id
            test_note = "TEST_REUSE_AFTER_10"

        decision = select_next_short_video(
            short_videos,
            sim_history,
            candidate_id=candidate_id,
            hotline_mode=hotline_mode,
            window=SHORT_DEDUP_WINDOW,
        )
        chosen = decision["selected"]
        if step == 1:
            first_chosen_id = chosen["id"]

        record_short_upload(chosen, sim_history, destination="dry-run")
        short_simulation.append(
            {
                "step": step,
                "test_note": test_note,
                "selected_id": chosen["id"],
                "selected_name": chosen["name"],
                "script_key": chosen.get("script_key", ""),
                "hotline_variant": chosen.get("hotline_variant", ""),
                "drive_url": chosen["drive_url"],
                "swapped": decision["swapped"],
                "reason": decision["reason"],
            }
        )

    bundle = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": kb["project_name"],
        "rotation_order": list(ROTATION_ORDER),
        "hotline_mode": hotline_mode,
        "short_dedup_window": SHORT_DEDUP_WINDOW,
        "catalog_summary": catalog["summary"],
        "short_video_simulation": short_simulation,
        "normal_video_posts": normal_posts,
        "image_posts": image_posts,
    }

    json_out = OUTPUT_DIR / "content_queue_preview.json"
    json_out.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        f"# Preview Pipeline Auto-Posting — {kb['project_name']}",
        f"- Nguồn nội dung gốc: `{kb['source_brochure']}`",
        f"- Thứ tự đăng luân phiên: **{' -> '.join(ROTATION_ORDER)}**",
        f"- Chế độ Short Video: **`{hotline_mode}`** (chống trùng trong **{SHORT_DEDUP_WINDOW} video gần nhất**)",
        f"- Kho dữ liệu: Short videos: **{catalog['summary']['short_videos']}** | Video thường: **{catalog['summary']['normal_videos']}** | Ảnh Mặt bằng: **{catalog['summary']['images_mat_bang']}** | Ảnh Phối cảnh: **{catalog['summary']['images_phoi_canh']}**\n",
        "## 1. Mô phỏng hàng đợi Short Video (Upload thẳng — Kiểm chứng chống trùng 10 video)",
        "| Lượt | Video được chọn | Kịch bản | Trạng thái kiểm tra |",
        "| :---: | :--- | :--- | :--- |",
    ]
    for s in short_simulation:
        badge = (
            "🔄 Tự đổi (tránh trùng)"
            if s["swapped"]
            else ("♻️ Tái sử dụng sau 10 video" if s["test_note"] == "TEST_REUSE_AFTER_10" else "✅ Hợp lệ")
        )
        md_lines.append(f"| #{s['step']} | `{s['selected_name']}` | `{s['script_key']}` | {badge} — {s['reason']} |")

    md_lines.append("\n## 2. Tiêu đề & Mô tả cho Video bình thường (Quảng bá – Giới thiệu)")
    for idx, nv in enumerate(normal_posts, 1):
        md_lines.append(f"### {idx}. `{nv['video_name']}` ({nv['folder_path']})")
        md_lines.append(f"- **Tiêu đề ({nv['title_length']} ký tự):** {nv['title']}")
        md_lines.append(f"- **Link Drive:** {nv['drive_url']}\n")

    md_lines.append("## 3. Bộ bài đăng Hình ảnh (Tự tạo từ Brochure `_view`)")
    for idx, ip in enumerate(image_posts, 1):
        md_lines.append(f"### {idx}. {ip['topic_label']} (`{ip['topic_key']}` — {ip['image_count']} ảnh)")
        md_lines.append("**3 Tiêu đề đề xuất cho sàn BĐS & Website:**")
        for t in ip["san_bds_titles"]:
            md_lines.append(f"- {t} *({len(t)} ký tự)*")
        md_lines.append("\n**Caption MXH mẫu:**")
        md_lines.append("```text\n" + ip["social_caption"] + "\n```\n")

    md_out = OUTPUT_DIR / "content_queue_preview.md"
    md_out.write_text("\n".join(md_lines), encoding="utf-8")
    print(f"Dry-run complete!\n- JSON: {json_out}\n- Markdown: {md_out}")
    return bundle


def run_fb_check() -> None:
    page_id, raw_tok = load_meta_credentials()
    pages = list_accessible_pages(raw_tok)
    target = next((p for p in pages if p.get("id") == page_id), None)
    if not target:
        raise RuntimeError(f"Page ID {page_id} not found in accessible pages: {[p.get('id') for p in pages]}")
    page_tok = resolve_page_access_token(page_id, raw_tok)
    print(
        json.dumps(
            {
                "connected": True,
                "target_page_id": target["id"],
                "target_page_name": target["name"],
                "category": target.get("category"),
                "can_create_content": "CREATE_CONTENT" in (target.get("tasks") or []),
                "page_token_resolved": bool(page_tok),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _finalize_post_state(
    history: dict[str, Any],
    slot: str,
    title_or_name: str,
    post_url: str,
    advance_rotation: bool = False,
) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    history["last_post_at"] = now_iso
    history.setdefault("posts_log", []).append(
        {
            "slot": slot,
            "item": title_or_name,
            "post_url": post_url,
            "uploaded_at": now_iso,
        }
    )
    if advance_rotation:
        cur = int(history.get("next_slot_index", 0))
        history["next_slot_index"] = (cur + 1) % len(ROTATION_ORDER)
    save_history(history)


def _maybe_post_first_comment(
    object_id: str,
    slot: str,
    context_key: str,
    history: dict[str, Any],
    enable_comment: bool = ENABLE_FIRST_COMMENT,
    skip_delay: bool = False,
) -> dict[str, Any] | None:
    if not enable_comment or not object_id:
        return None
    seed = len(history.get("posts_log", []))
    comment_text = generate_first_comment(slot=slot, context_key=context_key, rotation_seed=seed)
    if not skip_delay:
        wait_s = random.randint(FIRST_COMMENT_DELAY_MIN_S, FIRST_COMMENT_DELAY_MAX_S)
        print(f"[First Comment] Waiting {wait_s}s naturally before commenting on {object_id}...", flush=True)
        time.sleep(wait_s)
    try:
        res = post_facebook_comment(object_id=object_id, message=comment_text)
        print(f"[First Comment] Posted comment_id={res['comment_id']} on {object_id}", flush=True)
        return {**res, "message": comment_text}
    except Exception as exc:
        print(f"[First Comment] Warning (post still succeeded): {exc}", flush=True)
        return {"success": False, "error": str(exc), "object_id": object_id}


def run_fb_short(
    catalog: dict[str, Any],
    hotline_mode: str,
    candidate_id: str | None = None,
    caption: str = "",
    cleanup: bool = True,
    advance_rotation: bool = False,
    enable_comment: bool = ENABLE_FIRST_COMMENT,
) -> dict[str, Any]:
    history = load_history()
    decision = select_next_short_video(
        catalog["short_videos"],
        history,
        candidate_id=candidate_id,
        hotline_mode=hotline_mode,
        window=SHORT_DEDUP_WINDOW,
    )
    vid = decision["selected"]
    ext = Path(vid["name"]).suffix or ".mp4"
    local_file = DOWNLOAD_DIR / "shorts" / f"{vid['id']}{ext}"
    print(f"[FB Short] Selected: {vid['name']} ({decision['reason']})", flush=True)
    print(f"[FB Short] Downloading from Drive -> {local_file} ...", flush=True)
    download_drive_file(vid["id"], local_file)

    try:
        res = upload_facebook_reel(local_file, description=caption)
    finally:
        if cleanup and local_file.exists():
            local_file.unlink()

    comment_res = _maybe_post_first_comment(
        object_id=res.get("video_id", ""),
        slot="short_video",
        context_key=vid.get("script_key", ""),
        history=history,
        enable_comment=enable_comment,
    )
    record_short_upload(vid, history, destination="facebook_reels", post_url=res["url"])
    _finalize_post_state(history, "short_video", vid["name"], res["url"], advance_rotation=advance_rotation)
    result = {"slot": "short_video", "decision": decision, "publish_result": res, "first_comment": comment_res}
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def run_fb_normal(
    catalog: dict[str, Any],
    index: int | None = None,
    cleanup: bool = True,
    advance_rotation: bool = False,
    enable_comment: bool = ENABLE_FIRST_COMMENT,
) -> dict[str, Any]:
    kb = load_knowledge_base()
    history = load_history()
    normals = catalog["normal_videos"]

    if index is not None:
        vid = normals[index]
    else:
        vid = _pick_least_recently_posted(normals, history.get("normal_video_history", []), key="id")

    content = generate_normal_video_content(vid, kb)
    ext = Path(vid["name"]).suffix or ".mp4"
    local_file = DOWNLOAD_DIR / "normal" / f"{vid['id']}{ext}"
    print(f"[FB Normal Video] Selected: {vid['name']}", flush=True)
    print(f"[FB Normal Video] Title ({content['title_length']} chars): {content['title']}", flush=True)
    print(f"[FB Normal Video] Downloading from Drive -> {local_file} ...", flush=True)
    download_drive_file(vid["id"], local_file)

    try:
        res = upload_facebook_video(local_file, title=content["title"], description=content["description"])
    finally:
        if cleanup and local_file.exists():
            local_file.unlink()

    comment_res = _maybe_post_first_comment(
        object_id=res.get("video_id", ""),
        slot="normal_video",
        context_key=vid["name"],
        history=history,
        enable_comment=enable_comment,
    )
    history.setdefault("normal_video_history", []).append(
        {
            "id": vid["id"],
            "name": vid["name"],
            "title": content["title"],
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "destination": "facebook_video",
            "post_url": res["url"],
            "first_comment_id": (comment_res or {}).get("comment_id", ""),
        }
    )
    _finalize_post_state(history, "normal_video", content["title"], res["url"], advance_rotation=advance_rotation)
    result = {"slot": "normal_video", "content": content, "publish_result": res, "first_comment": comment_res}
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def run_fb_images(
    catalog: dict[str, Any],
    topic: str | None = None,
    max_photos: int = 5,
    cleanup: bool = True,
    advance_rotation: bool = False,
    enable_comment: bool = ENABLE_FIRST_COMMENT,
) -> dict[str, Any]:
    kb = load_knowledge_base()
    history = load_history()
    posts = generate_image_posts(catalog["images_mat_bang"], catalog["images_phoi_canh"], kb)

    if topic:
        match = next((p for p in posts if p["topic_key"] == topic), None)
        if not match:
            raise SystemExit(f"Topic '{topic}' not found. Available: {[p['topic_key'] for p in posts]}")
    else:
        match = _pick_least_recently_posted(posts, history.get("image_post_history", []), key="topic_key")

    # Vary headline & image selection across cycles to prevent copy-paste repetition
    prev_times = sum(1 for r in history.get("image_post_history", []) if r.get("topic_key") == match["topic_key"])
    alt_title = match["san_bds_titles"][prev_times % len(match["san_bds_titles"])]
    caption = match["social_caption"]
    if prev_times > 0:
        lines = caption.splitlines()
        if lines:
            lines[0] = f"✨ {alt_title.upper()}"
            caption = "\n".join(lines)

    all_imgs = match["sample_images"]
    if len(all_imgs) > max_photos:
        offset = (prev_times * max_photos) % len(all_imgs)
        selected_imgs = (all_imgs[offset:] + all_imgs[:offset])[:max_photos]
    else:
        selected_imgs = all_imgs[:max_photos]

    downloaded: list[Path] = []
    optimized: list[Path] = []

    print(f"[FB Images] Topic: {match['topic_label']} ({len(selected_imgs)} photos, cycle #{prev_times + 1})", flush=True)
    for img in selected_imgs:
        ext = Path(img["name"]).suffix or ".jpg"
        raw_path = DOWNLOAD_DIR / "images" / match["topic_key"] / f"{img['id']}{ext}"
        print(f"  Downloading {img['name']} ...", flush=True)
        download_drive_file(img["id"], raw_path)
        downloaded.append(raw_path)
        opt_path = optimize_image_if_needed(raw_path)
        optimized.append(opt_path)

    try:
        res = upload_facebook_photo_album(optimized, message=caption)
    finally:
        if cleanup:
            for p in set(downloaded + optimized):
                if p.exists():
                    p.unlink()

    comment_res = _maybe_post_first_comment(
        object_id=res.get("post_id", ""),
        slot="image_album",
        context_key=match["topic_key"],
        history=history,
        enable_comment=enable_comment,
    )
    history.setdefault("image_post_history", []).append(
        {
            "topic_key": match["topic_key"],
            "topic_label": match["topic_label"],
            "photo_count": len(optimized),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "destination": "facebook_photo_album",
            "post_url": res["url"],
            "first_comment_id": (comment_res or {}).get("comment_id", ""),
        }
    )
    _finalize_post_state(history, "image_album", match["topic_label"], res["url"], advance_rotation=advance_rotation)
    result = {
        "slot": "image_album",
        "topic": match["topic_label"],
        "photo_count": len(optimized),
        "publish_result": res,
        "first_comment": comment_res,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def run_fb_auto(
    catalog: dict[str, Any],
    hotline_mode: str,
    slot_override: str = "auto",
    max_photos: int = 5,
    jitter_max_seconds: int = 0,
    force: bool = False,
    cleanup: bool = True,
    enable_comment: bool = ENABLE_FIRST_COMMENT,
) -> dict[str, Any]:
    """Execute the strict alternating rotation: Video thường -> Short -> Ảnh."""
    history = load_history()
    ok, guard_msg = _check_anti_spam_cooldown(history, force=force)
    if not ok:
        print(f"[Anti-Spam] {guard_msg}", flush=True)
        return {"skipped": True, "reason": guard_msg}

    if jitter_max_seconds > 0:
        delay = random.randint(15, jitter_max_seconds)
        print(f"[Anti-Spam] Applying natural posting jitter: waiting {delay}s...", flush=True)
        time.sleep(delay)

    if slot_override == "auto":
        slot_idx = int(history.get("next_slot_index", 0)) % len(ROTATION_ORDER)
        slot = ROTATION_ORDER[slot_idx]
        advance = True
    else:
        slot = slot_override
        advance = False

    print(f"[FB Auto Rotation] Executing slot: {slot} (next_slot_index={history.get('next_slot_index', 0)})", flush=True)

    if slot == "normal_video":
        return run_fb_normal(catalog, cleanup=cleanup, advance_rotation=advance, enable_comment=enable_comment)
    if slot == "short_video":
        return run_fb_short(
            catalog, hotline_mode=hotline_mode, cleanup=cleanup, advance_rotation=advance, enable_comment=enable_comment
        )
    if slot == "image_album":
        return run_fb_images(
            catalog, max_photos=max_photos, cleanup=cleanup, advance_rotation=advance, enable_comment=enable_comment
        )
    raise ValueError(f"Unknown slot: {slot}")


# ---------------------------------------------------------------------------
# TIKTOK AUTO-POSTING RUNNERS (INDEPENDENT STATE IN state/tiktok_history.json)
# ---------------------------------------------------------------------------

def _finalize_tiktok_state(
    history: dict[str, Any],
    slot: str,
    title_or_name: str,
    post_id: str,
    advance_rotation: bool = False,
) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    history["last_post_at"] = now_iso
    history.setdefault("posts_log", []).append(
        {
            "slot": slot,
            "item": title_or_name,
            "post_id": post_id,
            "uploaded_at": now_iso,
        }
    )
    if advance_rotation:
        cur = int(history.get("next_slot_index", 0))
        history["next_slot_index"] = (cur + 1) % len(TIKTOK_ROTATION_ORDER)
    save_history(history, path=TIKTOK_HISTORY_PATH)


def run_tt_short(
    catalog: dict[str, Any],
    hotline_mode: str,
    candidate_id: str | None = None,
    privacy_level: str = "PUBLIC_TO_EVERYONE",
    cleanup: bool = True,
    advance_rotation: bool = False,
) -> dict[str, Any]:
    history = load_history(path=TIKTOK_HISTORY_PATH)
    decision = select_next_short_video(
        catalog["short_videos"],
        history,
        candidate_id=candidate_id,
        hotline_mode=hotline_mode,
        window=SHORT_DEDUP_WINDOW,
    )
    vid = decision["selected"]
    ext = Path(vid["name"]).suffix or ".mp4"
    local_file = DOWNLOAD_DIR / "tiktok_shorts" / f"{vid['id']}{ext}"
    seed = len(history.get("posts_log", []))
    caption = generate_tiktok_caption(slot="short_video", rotation_seed=seed)

    print(f"[TikTok Short] Selected: {vid['name']} ({decision['reason']})", flush=True)
    print(f"[TikTok Short] Downloading from Drive -> {local_file} ...", flush=True)
    download_drive_file(vid["id"], local_file)

    try:
        res = upload_tiktok_video(local_file, caption=caption, privacy_level=privacy_level)
    finally:
        if cleanup and local_file.exists():
            local_file.unlink()

    record_short_upload(vid, history, destination="tiktok_video", post_url=res.get("post_id", ""))
    _finalize_tiktok_state(history, "short_video", vid["name"], res.get("post_id", ""), advance_rotation=advance_rotation)
    result = {"platform": "tiktok", "slot": "short_video", "decision": decision, "publish_result": res}
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def run_tt_normal(
    catalog: dict[str, Any],
    index: int | None = None,
    privacy_level: str = "PUBLIC_TO_EVERYONE",
    cleanup: bool = True,
    advance_rotation: bool = False,
) -> dict[str, Any]:
    kb = load_knowledge_base()
    history = load_history(path=TIKTOK_HISTORY_PATH)
    normals = catalog["normal_videos"]
    vid = normals[index] if index is not None else _pick_least_recently_posted(normals, history.get("normal_video_history", []), key="id")

    content = generate_normal_video_content(vid, kb)
    seed = len(history.get("posts_log", []))
    caption = generate_tiktok_caption(slot="normal_video", title=content["title"], rotation_seed=seed)

    ext = Path(vid["name"]).suffix or ".mp4"
    local_file = DOWNLOAD_DIR / "tiktok_normal" / f"{vid['id']}{ext}"
    print(f"[TikTok Normal Video] Selected: {vid['name']}", flush=True)
    print(f"[TikTok Normal Video] Downloading from Drive -> {local_file} ...", flush=True)
    download_drive_file(vid["id"], local_file)

    try:
        res = upload_tiktok_video(local_file, caption=caption, privacy_level=privacy_level)
    finally:
        if cleanup and local_file.exists():
            local_file.unlink()

    history.setdefault("normal_video_history", []).append(
        {
            "id": vid["id"],
            "name": vid["name"],
            "title": content["title"],
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "destination": "tiktok_video",
            "post_id": res.get("post_id", ""),
        }
    )
    _finalize_tiktok_state(history, "normal_video", content["title"], res.get("post_id", ""), advance_rotation=advance_rotation)
    result = {"platform": "tiktok", "slot": "normal_video", "title": content["title"], "publish_result": res}
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def run_tt_images(
    catalog: dict[str, Any],
    topic: str | None = None,
    max_photos: int = 6,
    privacy_level: str = "PUBLIC_TO_EVERYONE",
    cleanup: bool = True,
    advance_rotation: bool = False,
) -> dict[str, Any]:
    kb = load_knowledge_base()
    history = load_history(path=TIKTOK_HISTORY_PATH)
    posts = generate_image_posts(catalog["images_mat_bang"], catalog["images_phoi_canh"], kb)

    if topic:
        match = next((p for p in posts if p["topic_key"] == topic), None)
        if not match:
            raise SystemExit(f"Topic '{topic}' not found. Available: {[p['topic_key'] for p in posts]}")
    else:
        match = _pick_least_recently_posted(posts, history.get("image_post_history", []), key="topic_key")

    prev_times = sum(1 for r in history.get("image_post_history", []) if r.get("topic_key") == match["topic_key"])
    title = match["san_bds_titles"][prev_times % len(match["san_bds_titles"])]
    caption = generate_tiktok_caption(
        slot="image_album",
        title=title,
        topic_key=match["topic_key"],
        rotation_seed=len(history.get("posts_log", [])),
    )

    all_imgs = match["sample_images"]
    if len(all_imgs) > max_photos:
        offset = (prev_times * max_photos) % len(all_imgs)
        selected_imgs = (all_imgs[offset:] + all_imgs[:offset])[:max_photos]
    else:
        selected_imgs = all_imgs[:max_photos]

    downloaded: list[Path] = []
    print(f"[TikTok Photo Carousel] Topic: {match['topic_label']} ({len(selected_imgs)} photos)", flush=True)
    for img in selected_imgs:
        ext = Path(img["name"]).suffix or ".jpg"
        raw_path = DOWNLOAD_DIR / "tiktok_images" / match["topic_key"] / f"{img['id']}{ext}"
        print(f"  Downloading {img['name']} ...", flush=True)
        download_drive_file(img["id"], raw_path)
        downloaded.append(raw_path)

    try:
        res = upload_tiktok_photo_carousel(downloaded, caption=caption, privacy_level=privacy_level)
    finally:
        if cleanup:
            for p in downloaded:
                if p.exists():
                    p.unlink()

    history.setdefault("image_post_history", []).append(
        {
            "topic_key": match["topic_key"],
            "topic_label": match["topic_label"],
            "photo_count": len(downloaded),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "destination": "tiktok_photo_carousel",
            "post_id": res.get("post_id", ""),
        }
    )
    _finalize_tiktok_state(history, "image_album", match["topic_label"], res.get("post_id", ""), advance_rotation=advance_rotation)
    result = {"platform": "tiktok", "slot": "image_album", "topic": match["topic_label"], "publish_result": res}
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def run_tt_auto(
    catalog: dict[str, Any],
    hotline_mode: str,
    slot_override: str = "auto",
    max_photos: int = 6,
    privacy_level: str = "PUBLIC_TO_EVERYONE",
    jitter_max_seconds: int = 0,
    force: bool = False,
    cleanup: bool = True,
) -> dict[str, Any]:
    """Execute TikTok alternating rotation: Short -> Photo Carousel -> Normal Video."""
    history = load_history(path=TIKTOK_HISTORY_PATH)
    ok, guard_msg = _check_anti_spam_cooldown(history, force=force, min_hours=TIKTOK_MIN_POST_INTERVAL_HOURS)
    if not ok:
        print(f"[TikTok Anti-Spam] {guard_msg}", flush=True)
        return {"skipped": True, "reason": guard_msg}

    if jitter_max_seconds > 0:
        delay = random.randint(20, jitter_max_seconds)
        print(f"[TikTok Anti-Spam] Applying natural posting jitter: waiting {delay}s...", flush=True)
        time.sleep(delay)

    if slot_override == "auto":
        slot_idx = int(history.get("next_slot_index", 0)) % len(TIKTOK_ROTATION_ORDER)
        slot = TIKTOK_ROTATION_ORDER[slot_idx]
        advance = True
    else:
        slot = slot_override
        advance = False

    print(f"[TikTok Auto Rotation] Executing slot: {slot} (next_slot_index={history.get('next_slot_index', 0)})", flush=True)

    if slot == "short_video":
        return run_tt_short(
            catalog, hotline_mode=hotline_mode, privacy_level=privacy_level, cleanup=cleanup, advance_rotation=advance
        )
    if slot == "image_album":
        return run_tt_images(
            catalog, max_photos=max_photos, privacy_level=privacy_level, cleanup=cleanup, advance_rotation=advance
        )
    if slot == "normal_video":
        return run_tt_normal(catalog, privacy_level=privacy_level, cleanup=cleanup, advance_rotation=advance)
    raise ValueError(f"Unknown TikTok slot: {slot}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Lynn Times Nam Ha Noi Real Estate Auto-Posting Pipeline")
    parser.add_argument(
        "--mode",
        choices=[
            "scan",
            "dry-run",
            "next-short",
            "fb-check",
            "fb-auto",
            "fb-short",
            "fb-normal",
            "fb-images",
            "fb-comment",
            "tt-check",
            "tt-auto",
            "tt-short",
            "tt-normal",
            "tt-images",
        ],
        default="dry-run",
    )
    parser.add_argument("--rescan", action="store_true", help="Force rescanning Google Drive folders")
    parser.add_argument("--hotline", choices=["all", "no_hotline", "with_hotline"], default=DEFAULT_HOTLINE_MODE)
    parser.add_argument("--slot", choices=["auto", "normal_video", "short_video", "image_album"], default="auto")
    parser.add_argument("--candidate-id", default=None, help="Optional candidate short video Drive file ID")
    parser.add_argument("--caption", default="", help="Optional caption for short video reel (blank = upload straight)")
    parser.add_argument("--index", type=int, default=None, help="Index of normal video (default: least recently posted)")
    parser.add_argument("--topic", default=None, help="Image topic key (default: least recently posted)")
    parser.add_argument("--max-photos", type=int, default=5, help="Max photos per album/carousel post")
    parser.add_argument("--jitter-max-seconds", type=int, default=0, help="Random anti-spam delay before posting")
    parser.add_argument("--tt-privacy", default="PUBLIC_TO_EVERYONE", help="TikTok privacy level")
    parser.add_argument("--object-id", default=None, help="Facebook Video/Post ID for --mode fb-comment")
    parser.add_argument("--no-first-comment", action="store_true", help="Skip auto first comment after posting")
    parser.add_argument("--force", action="store_true", help="Bypass anti-spam minimum interval guard (manual trigger)")
    parser.add_argument("--keep-downloads", action="store_true", help="Keep downloaded Drive files after upload")
    parser.add_argument("--commit-history", action="store_true", help="Persist upload into state/upload_history.json")
    args = parser.parse_args()

    if args.mode == "fb-check":
        run_fb_check()
        return

    if args.mode == "tt-check":
        print(json.dumps(check_tiktok_connection(), ensure_ascii=False, indent=2))
        return

    if args.mode == "fb-comment":
        if not args.object_id:
            raise SystemExit("Please pass --object-id for --mode fb-comment")
        history = load_history()
        slot_name = args.slot if args.slot != "auto" else "normal_video"
        res = _maybe_post_first_comment(
            object_id=args.object_id,
            slot=slot_name,
            context_key=args.topic or "",
            history=history,
            enable_comment=True,
            skip_delay=True,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.mode == "scan":
        build_catalog()
        return

    catalog = load_or_scan_catalog(rescan=args.rescan)

    if args.mode == "dry-run":
        run_dry_run(catalog, hotline_mode=args.hotline)
        return

    if args.mode == "next-short":
        history = load_history()
        decision = select_next_short_video(
            catalog["short_videos"],
            history,
            candidate_id=args.candidate_id,
            hotline_mode=args.hotline,
            window=SHORT_DEDUP_WINDOW,
        )
        print(json.dumps(decision, ensure_ascii=False, indent=2))
        if args.commit_history:
            record_short_upload(decision["selected"], history, destination="manual")
            save_history(history)
            print("Saved to", HISTORY_PATH)
        return

    enable_comment = ENABLE_FIRST_COMMENT and not args.no_first_comment

    if args.mode == "fb-auto":
        run_fb_auto(
            catalog,
            hotline_mode=args.hotline,
            slot_override=args.slot,
            max_photos=args.max_photos,
            jitter_max_seconds=args.jitter_max_seconds,
            force=args.force,
            cleanup=not args.keep_downloads,
            enable_comment=enable_comment,
        )
        return

    if args.mode == "fb-short":
        run_fb_short(
            catalog,
            hotline_mode=args.hotline,
            candidate_id=args.candidate_id,
            caption=args.caption,
            cleanup=not args.keep_downloads,
            enable_comment=enable_comment,
        )
        return

    if args.mode == "fb-normal":
        run_fb_normal(catalog, index=args.index, cleanup=not args.keep_downloads, enable_comment=enable_comment)
        return

    if args.mode == "fb-images":
        run_fb_images(
            catalog,
            topic=args.topic,
            max_photos=args.max_photos,
            cleanup=not args.keep_downloads,
            enable_comment=enable_comment,
        )
        return

    if args.mode == "tt-auto":
        run_tt_auto(
            catalog,
            hotline_mode=args.hotline,
            slot_override=args.slot,
            max_photos=args.max_photos,
            privacy_level=args.tt_privacy,
            jitter_max_seconds=args.jitter_max_seconds,
            force=args.force,
            cleanup=not args.keep_downloads,
        )
        return

    if args.mode == "tt-short":
        run_tt_short(
            catalog,
            hotline_mode=args.hotline,
            candidate_id=args.candidate_id,
            privacy_level=args.tt_privacy,
            cleanup=not args.keep_downloads,
        )
        return

    if args.mode == "tt-normal":
        run_tt_normal(catalog, index=args.index, privacy_level=args.tt_privacy, cleanup=not args.keep_downloads)
        return

    if args.mode == "tt-images":
        run_tt_images(
            catalog,
            topic=args.topic,
            max_photos=args.max_photos,
            privacy_level=args.tt_privacy,
            cleanup=not args.keep_downloads,
        )
        return


if __name__ == "__main__":
    main()
