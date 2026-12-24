"""Facebook Group Content Distribution Kit (Method 1 — 100% Safe Semi-Automated Workflow).

Generates distinct, non-duplicate Vietnamese real-estate posts grounded in the official
`_view` Brochure (`data/knowledge_base.json`), tailored per target Facebook Group:
- 8 unique persuasion/discussion angles (prevents Facebook duplicate-spam throttling)
- Respects each group's `allow_phone` rule (hides phone/Zalo on strict groups)
- Packages distinct compressed image subsets from Google Drive into per-group folders
- Tracks daily posted history in `state/group_posts_history.json`
- Serves a clean 1-click local Dashboard (`http://127.0.0.1:8765`) + exports static preview HTML
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from PIL import Image

from config import (
    CATALOG_PATH,
    CONTACT_HOTLINE_DISPLAY,
    CONTACT_HOTLINE_INTL,
    CONTACT_ZALO_URL,
    DATA_DIR,
    DOWNLOAD_DIR,
    HISTORY_PATH,
    OUTPUT_DIR,
    STATE_DIR,
)
from content_generator import generate_image_posts, load_knowledge_base
from pipeline import download_drive_file

GROUPS_CONFIG_PATH = DATA_DIR / "facebook_groups.json"
GROUP_HISTORY_PATH = STATE_DIR / "group_posts_history.json"
GROUP_PACKS_DIR = DOWNLOAD_DIR / "group_packs"

ANGLES: dict[str, str] = {
    "dau_tu_benh_vien": "Đầu tư đón sóng 2 BV tuyến TW (Bạch Mai CS2 – Việt Đức CS2)",
    "mat_bang_quy_hoach": "Chia sẻ mặt bằng & cơ cấu sản phẩm chi tiết",
    "cau_hoi_thao_luan": "Hỏi thảo luận cộng đồng (tỷ lệ duyệt & comment cao nhất)",
    "nghi_duong_onsen": "Nghỉ dưỡng khoáng nóng Onsen chuẩn Nhật",
    "duong_gia_y_te": "Mua an dưỡng cho bố mẹ – Y tế 24/7",
    "shoptel_kinh_doanh": "Shoptel kinh doanh mặt đường QL 21B & 4 KCN",
    "can_ho_vua_tui_tien": "Căn hộ Suite 32–38m² dễ khai thác cho thuê",
    "tong_quan_cdt": "Review khách quan quy mô 5,9ha & CĐT Onsen Fuji",
}


def load_groups() -> list[dict[str, Any]]:
    if not GROUPS_CONFIG_PATH.exists():
        return []
    return json.loads(GROUPS_CONFIG_PATH.read_text(encoding="utf-8"))


def save_groups(groups: list[dict[str, Any]]) -> None:
    GROUPS_CONFIG_PATH.write_text(json.dumps(groups, ensure_ascii=False, indent=2), encoding="utf-8")


def load_group_history() -> dict[str, Any]:
    if not GROUP_HISTORY_PATH.exists():
        return {"posted_log": []}
    return json.loads(GROUP_HISTORY_PATH.read_text(encoding="utf-8"))


def save_group_history(hist: dict[str, Any]) -> None:
    GROUP_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    GROUP_HISTORY_PATH.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")


def load_available_topics() -> list[dict[str, Any]]:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    kb = load_knowledge_base()
    img_posts = generate_image_posts(catalog["images_mat_bang"], catalog["images_phoi_canh"], kb)

    topics: list[dict[str, Any]] = []
    for p in img_posts:
        topics.append(
            {
                "key": p["topic_key"],
                "label": p["topic_label"],
                "kind": "images",
                "image_count": p["image_count"],
                "sample_images": p["sample_images"],
            }
        )

    # Also expose latest posted Fanpage video/reel from upload_history.json if available
    if HISTORY_PATH.exists():
        fb_hist = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        logs = fb_hist.get("posts_log", [])
        if logs:
            latest = logs[-1]
            topics.insert(
                0,
                {
                    "key": "latest_fanpage_post",
                    "label": f"Bài mới nhất trên Fanpage ({latest.get('slot', 'video')}): {latest.get('item', '')[:60]}",
                    "kind": "fanpage_share",
                    "post_url": latest.get("post_url", ""),
                    "item_title": latest.get("item", ""),
                    "image_count": 0,
                    "sample_images": [],
                },
            )
    return topics


def _topic_context_snippet(topic_key: str, kb: dict[str, Any]) -> str:
    pv = kb["zones"]["premier_villas"]
    th = kb["zones"]["thera_home"]
    low = topic_key.lower()

    if "thap_tang" in low:
        return (
            f"📐 Thông số phân khu Thấp tầng Premier Villas ({pv['area']} – giới hạn {pv['total_units']} căn):\n"
            + "\n".join(f"• {p}" for p in pv["products"])
        )
    if "cao_tang" in low or "can_ho_mau" in low:
        return (
            f"🏢 Thông số phân khu Cao tầng Thera Home ({th['area']} – {th['total_apartments']} căn hộ trị liệu + {th['shoptel_podium']} shoptel):\n"
            + "\n".join(f"• {p}" for p in th["products"][:4])
        )
    if "tien_ich" in low:
        return (
            "♨️ Hệ tiện ích trị liệu 3 trụ cột (Y học – Tinh thần – Tự nhiên):\n"
            "• Tổ hợp khoáng nóng Sora Onsen Park & bể bơi khoáng nóng 4 mùa\n"
            "• 5 phòng Sauna trị liệu (Đá muối Himalaya, Hinoki, Thảo dược, Tuyết lạnh Igloo, Oxy tươi)\n"
            "• Health Care 24/7 (bác sĩ & điều dưỡng trực, nút bấm khẩn cấp), Nhà hàng Thực dưỡng & Detox Lab 24/7"
        )
    if "vi_tri" in low:
        return (
            f"📍 Vị trí thực tế: {kb['location']['address']}\n"
            + "\n".join(f"• {c}" for c in kb["location"]["connections"][:5])
        )
    return (
        f"📌 Tổng quan {kb['project_name']} ({kb['scale']['total_area']}, >30% mảng xanh chuẩn Nhật):\n"
        f"• Phân khu thấp tầng Premier Villas (3,2ha): 130 căn Biệt thự 120–170m² & Shoptel 90m²\n"
        f"• Phân khu cao tầng Thera Home (2,7ha): 1.040 căn hộ trị liệu y tế 24/7 (32–86m²) & 82 shoptel khối đế\n"
        f"• Cách BV Bạch Mai CS2 chỉ 2km, BV Việt Đức CS2 chỉ 4km, cách trung tâm Hà Nội 50km"
    )


def generate_group_post_text(
    group: dict[str, Any],
    topic: dict[str, Any],
    kb: dict[str, Any],
    variant_seed: int = 0,
) -> str:
    """Generate a unique, natural, anti-spam real-estate post tailored for one Facebook Group."""
    angle = group.get("preferred_angle", "dau_tu_benh_vien")
    allow_phone = bool(group.get("allow_phone", True))
    topic_key = topic["key"]
    snippet = _topic_context_snippet(topic_key, kb)
    hl = CONTACT_HOTLINE_DISPLAY
    intl = CONTACT_HOTLINE_INTL
    zalo = CONTACT_ZALO_URL

    angle_hooks: dict[str, list[str]] = {
        "dau_tu_benh_vien": [
            "🔥 GÓC NHÌN ĐẦU TƯ NAM HÀ NỘI: Cách BV Bạch Mai CS2 chỉ 2km & Việt Đức CS2 chỉ 4km đang có quỹ căn BĐS trị liệu chuẩn Nhật rất đáng chú ý!",
            "📍 Ai đang săn đất/căn hộ đón sóng vận hành BV Bạch Mai CS2 & Việt Đức CS2 chắc chắn nên xem qua mặt bằng Lynn Times Onsen Retreat Nam Hà Nội này.",
            "💡 Nằm đúng mặt đường QL 21B (lộ giới 73m) – giao điểm 2 bệnh viện tuyến TW và 4 KCN lớn (Châu Sơn, Thanh Liêm, Đồng Văn, Thái Hà): tiềm năng khai thác ở thực lẫn cho thuê cực rõ nét!",
        ],
        "mat_bang_quy_hoach": [
            "📐 Chia sẻ nhanh bộ mặt bằng & cơ cấu diện tích chính thức của Lynn Times Onsen Retreat Nam Hà Nội (5,9ha – Onsen Fuji) cho anh/chị nào đang nghiên cứu khu này:",
            "🗺️ Tổng hợp mặt bằng quy hoạch 2 phân khu Premier Villas & Thera Home (hơn 1.200 sản phẩm) mặt đường QL 21B lộ giới 73m để anh/chị dễ so sánh:",
            "✨ Gửi cả nhà bộ ảnh mặt bằng & phối cảnh nét của dự án Làng trị liệu khoáng nóng Nam Hà Nội – tỷ lệ cây xanh & cảnh quan trên 30%:",
        ],
        "cau_hoi_thao_luan": [
            "🤔 Xin góc nhìn các anh/chị đầu tư Miền Bắc: Với tầm vị trí cách BV Bạch Mai CS2 đúng 2km, Việt Đức CS2 4km và 50km từ Hà Nội, mô hình BĐS trị liệu khoáng nóng + y tế 24/7 như Lynn Times Nam Hà Nội có hút khách ở thực & cho thuê tốt không ạ?",
            "💬 Các bác khu vực Nam Hà Nội – Hà Nam – Ninh Bình đánh giá sao về quỹ đất 5,9ha mặt QL 21B (lộ giới 73m) của Onsen Fuji? Em thấy ý tưởng kết hợp khoáng nóng Onsen với chăm sóc y tế 24/7 khá lạ và đúng nhu cầu người cao tuổi.",
            "🧐 Giữa phân khu Thấp tầng Premier Villas (130 căn biệt thự/shoptel) và Căn hộ trị liệu Thera Home (32–86m²), theo các anh/chị dòng nào dễ thanh khoản hơn trong 2–3 năm tới khi khu y tế vận hành mạnh?",
        ],
        "nghi_duong_onsen": [
            "♨️ Không cần đi xa hàng trăm km – ngay cửa ngõ Nam Hà Nội (cách Thủ đô 50km) sắp có trọn một 'Làng trị liệu khoáng nóng chuẩn Nhật' Lynn Times Onsen Retreat!",
            "🌿 Mê phong cách sống chậm kiểu Nhật chắc sẽ thích dự án này: mật độ mảng xanh >30%, tổ hợp Sora Onsen Park, 5 phòng Sauna trị liệu, Vườn thiền 5 giác quan Zen Garden...",
            "✨ Tiếp nối dấu ấn vận hành từ Lynn Times Thanh Thủy, Tập đoàn Onsen Fuji tiếp tục phát triển Lynn Times Onsen Retreat Nam Hà Nội theo 3 trụ cột Y học – Tinh thần – Tự nhiên.",
        ],
        "duong_gia_y_te": [
            "❤️ Nhiều gia đình Hà Nội giờ thích tìm một căn nhà thứ 2 cách Thủ đô ~50km để bố mẹ an dưỡng cuối tuần mà vẫn an tâm gần bệnh viện lớn — Lynn Times Nam Hà Nội thiết kế đúng bài toán này luôn!",
            "🏥 Điểm em ấn tượng nhất ở dự án này: lối đi không bậc cấp thân thiện xe lăn & người cao tuổi, sàn chống trơn, có nút gọi hỗ trợ y tế khẩn cấp 24/7 ngay trong nhà, lại cách BV Bạch Mai CS2 chỉ 2km!",
            "🏡 Tặng bố mẹ một chốn an dưỡng đúng nghĩa: sáng dạo vườn thiền & tắm khoáng nóng 4 mùa, ăn thực đơn thực dưỡng organic, có bác sĩ & điều dưỡng nội khu trực 24/7.",
        ],
        "shoptel_kinh_doanh": [
            "🏪 QUỸ CĂN SHOPTEL KINH DOANH ĐẸP: Chỉ có 36 căn Shoptel Elite Shop (90m², 3 tầng) & 82 căn Shoptel khối đế nằm ngay trục QL 21B lộ giới 73m!",
            "💼 Bài toán dòng tiền cực thực tế tại Nam Hà Nội: đón trọn lưu lượng y bác sĩ, người nhà bệnh nhân từ BV Bạch Mai CS2 (2km), Việt Đức CS2 (4km) và chuyên gia 4 KCN lân cận.",
            "📈 Shoptel 3 tầng thiết kế tách biệt: tầng trệt kinh doanh ẩm thực / cafe / dịch vụ chăm sóc sức khỏe, tầng trên lối đi riêng vừa ở vừa khai thác lưu trú.",
        ],
        "can_ho_vua_tui_tien": [
            "🏢 Dòng căn hộ diện tích gọn đẹp (Suite 32,33m² – 38,52m²) tại Thera Home Nam Hà Nội rất hợp cho nhà đầu tư vốn vừa muốn khai thác cho thuê dài hạn!",
            "🔑 Thera Home có tới 900 căn Suite (32–38m²) và các căn Grand/Premier (48–86m²), tích hợp đầy đủ Sora Onsen Park, Detox Lab & chăm sóc y tế 24/7 ngay dưới chân tòa nhà.",
            "💰 Nếu tìm sản phẩm vừa tiền để đón nhu cầu thuê của đội ngũ y bác sĩ và chuyên gia tại KCN Châu Sơn (9km), Thanh Liêm (11km), Đồng Văn (19km) thì dòng căn hộ Thera Home rất đáng cân nhắc.",
        ],
        "tong_quan_cdt": [
            "📋 Review nhanh thông số thực tế Lynn Times Onsen Retreat Nam Hà Nội (do Công ty CP Tập đoàn Onsen Fuji phát triển) trích từ Brochure chính thức cho anh/chị tham khảo:",
            "🔍 Tóm tắt 5 điểm đáng chú ý nhất của quần thể 5,9ha Lynn Times Nam Hà Nội trước khi anh/chị đi xem thực tế:",
            "🏗️ Dành cho anh/chị nào cần bộ thông tin chuẩn xác (không thổi phồng) về dự án Làng trị liệu Nam Hà Nội của Onsen Fuji:",
        ],
    }

    hooks = angle_hooks.get(angle, angle_hooks["dau_tu_benh_vien"])
    hook = hooks[variant_seed % len(hooks)]

    share_note = ""
    if topic.get("kind") == "fanpage_share" and topic.get("post_url"):
        share_note = f"\n🎬 Xem video chi tiết tại đây: {topic['post_url']}\n"

    if allow_phone:
        ctas = [
            f"📩 Anh/chị cần bộ Brochure PDF nét gốc, mặt bằng chi tiết & bảng giá mới nhất cứ comment bên dưới hoặc nhắn trực tiếp:\n📞 Hotline / Zalo: {hl} ({intl})\n💬 Zalo nhanh: {zalo}",
            f"👉 Em có sẵn trọn bộ file mặt bằng từng tầng, quỹ căn đẹp & lịch hỗ trợ xem thực tế dự án.\n📞 Liên hệ / Zalo: {hl} ({intl}) | {zalo}",
            f"📩 Comment 'Mặt bằng' hoặc kết nối Zalo để em gửi full tài liệu chuẩn CĐT ngay ạ:\n📞 Hotline / Zalo: {hl} ({intl})\n💬 {zalo}",
        ]
    else:
        ctas = [
            "💬 Anh/chị thấy dự án này ở khu vực Nam Hà Nội thế nào? Ai cần xem thêm file Brochure PDF & mặt bằng nét gốc cứ bình luận bên dưới hoặc nhắn tin riêng em gửi tham khảo nhé!",
            "📩 Mình có sẵn trọn bộ mặt bằng chi tiết & tài liệu dự án (do quy định nhóm mình không để SĐT trên bài). Anh/chị nào quan tâm cứ để lại bình luận hoặc inbox mình gửi ngay ạ!",
            "🤝 Rất mong nhận thêm đánh giá thực tế từ các anh/chị trong nhóm. Cần bộ thông số chi tiết từng phân khu cứ comment 'Quan tâm' em gửi qua tin nhắn nhé!",
        ]

    cta = ctas[variant_seed % len(ctas)]

    hashtag_sets = [
        "#LynnTimesNamHaNoi #OnsenFuji #BatDongSanNamHaNoi #BachMaiCoSo2",
        "#LynnTimesOnsenRetreat #PremierVillas #TheraHome #BatDongSanTriLieu",
        "#DauTuBDS #NamHaNoi #KhoangNongOnsen #BatDongSanNinhBinh",
    ]
    tags = hashtag_sets[variant_seed % len(hashtag_sets)] if allow_phone else "#LynnTimesNamHaNoi #BatDongSanNamHaNoi #DauTuBDS"

    return f"{hook}\n{share_note}\n{snippet}\n\n{cta}\n\n{tags}".strip()


def package_images_for_groups(topic: dict[str, Any], groups: list[dict[str, Any]], photos_per_group: int = 4) -> dict[str, str]:
    """Download & optimize topic images from Drive, then distribute distinct subsets into per-group folders."""
    sample_imgs = topic.get("sample_images") or []
    if not sample_imgs:
        return {}

    topic_key = topic["key"]
    cache_dir = GROUP_PACKS_DIR / "_cache" / topic_key
    cache_dir.mkdir(parents=True, exist_ok=True)

    ready_files: list[Path] = []
    # Download up to 10 images to create varied subsets across groups
    for img in sample_imgs[:10]:
        fid = img["id"]
        out_jpg = cache_dir / f"{fid}.jpg"
        if not out_jpg.exists():
            ext = Path(img["name"]).suffix or ".jpg"
            raw_path = cache_dir / f"{fid}_raw{ext}"
            download_drive_file(fid, raw_path)
            with Image.open(raw_path) as im:
                im = im.convert("RGB")
                im.thumbnail((1920, 1920))
                im.save(out_jpg, format="JPEG", quality=86, optimize=True)
            if raw_path.exists():
                raw_path.unlink()
        ready_files.append(out_jpg)

    folder_map: dict[str, str] = {}
    n = len(ready_files)
    for idx, grp in enumerate(groups):
        gid = grp["id"]
        gdir = GROUP_PACKS_DIR / topic_key / gid
        gdir.mkdir(parents=True, exist_ok=True)
        # Clear previous files in this group pack folder
        for old in gdir.glob("*.jpg"):
            old.unlink()

        count = min(photos_per_group, n)
        # Rotate starting offset so each group gets a different lead photo & ordering
        chosen = [ready_files[(idx * 2 + j) % n] for j in range(count)]
        for k, src in enumerate(chosen, 1):
            dst = gdir / f"{k:02d}_{src.name}"
            # Re-save with slight quality jitter (84-89) so binary hash differs subtly across groups
            with Image.open(src) as im:
                im.save(dst, format="JPEG", quality=84 + ((idx + k) % 6), optimize=True)
        folder_map[gid] = str(gdir)

    return folder_map


def build_distribution_plan(topic_key: str | None = None, seed_offset: int = 0) -> dict[str, Any]:
    kb = load_knowledge_base()
    groups = load_groups()
    topics = load_available_topics()
    hist = load_group_history()

    if not topics:
        raise RuntimeError("Khong tim thay chu de nao trong drive_catalog.json.")

    selected_topic = next((t for t in topics if t["key"] == topic_key), None)
    if not selected_topic:
        # Prefer first image topic by default (best reach in FB groups)
        selected_topic = next((t for t in topics if t["kind"] == "images"), topics[0])

    today_str = datetime.now().strftime("%Y-%m-%d")
    posted_today = {
        rec["group_id"]
        for rec in hist.get("posted_log", [])
        if str(rec.get("posted_at", "")).startswith(today_str)
    }

    cards = []
    for idx, grp in enumerate(groups):
        text = generate_group_post_text(grp, selected_topic, kb, variant_seed=idx + seed_offset)
        pack_dir = GROUP_PACKS_DIR / selected_topic["key"] / grp["id"]
        has_pack = pack_dir.exists() and any(pack_dir.glob("*.jpg"))
        cards.append(
            {
                "group": grp,
                "angle_label": ANGLES.get(grp.get("preferred_angle", ""), grp.get("preferred_angle", "")),
                "post_text": text,
                "char_count": len(text),
                "posted_today": grp["id"] in posted_today,
                "pack_dir": str(pack_dir) if has_pack else "",
                "pack_photo_count": len(list(pack_dir.glob("*.jpg"))) if has_pack else 0,
            }
        )

    return {
        "today": today_str,
        "selected_topic": selected_topic,
        "topics": topics,
        "angles": ANGLES,
        "posted_today_count": len(posted_today),
        "cards": cards,
    }


def render_dashboard_html(plan: dict[str, Any], live_server: bool = False) -> str:
    plan_json = json.dumps(plan, ensure_ascii=False).replace("</", "<\\/")
    mode_badge = "LIVE SERVER (Lưu nhóm & tải ảnh trực tiếp)" if live_server else "BẢN XEM TRƯỚC TĨNH (Chạy mo_bang_dang_nhom.bat để tải ảnh & lưu nhóm)"
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Bảng Đăng Hội Nhóm BĐS — Lynn Times Nam Hà Nội</title>
<style>
  :root {{
    --bg: #0f172a; --card: #1e293b; --muted: #94a3b8; --text: #f8fafc;
    --accent: #38bdf8; --green: #22c55e; --amber: #f59e0b; --red: #ef4444; --border: #334155;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--text); }}
  header {{ background: linear-gradient(135deg, #0c4a6e, #1e293b); padding: 20px 28px; border-bottom: 1px solid var(--border); }}
  header h1 {{ margin: 0 0 6px; font-size: 22px; }}
  .sub {{ color: #cbd5e1; font-size: 13px; display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }}
  .badge {{ background: rgba(56,189,248,0.16); color: var(--accent); border: 1px solid rgba(56,189,248,0.35); padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
  .badge.green {{ background: rgba(34,197,94,0.16); color: #4ade80; border-color: rgba(34,197,94,0.35); }}
  .badge.amber {{ background: rgba(245,158,11,0.16); color: #fbbf24; border-color: rgba(245,158,11,0.35); }}
  .container {{ max-width: 1240px; margin: 0 auto; padding: 20px; }}
  .toolbar {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; margin-bottom: 18px; }}
  .toolbar-left, .toolbar-right {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
  select, input[type="text"] {{ background: #0f172a; color: var(--text); border: 1px solid var(--border); border-radius: 8px; padding: 9px 12px; font-size: 14px; }}
  select {{ min-width: 300px; }}
  button {{ cursor: pointer; border: none; border-radius: 8px; padding: 9px 14px; font-size: 13px; font-weight: 600; transition: 0.15s; }}
  .btn-primary {{ background: var(--accent); color: #082f49; }}
  .btn-primary:hover {{ filter: brightness(1.1); }}
  .btn-green {{ background: var(--green); color: #052e16; }}
  .btn-outline {{ background: transparent; color: var(--text); border: 1px solid var(--border); }}
  .btn-outline:hover {{ background: #334155; }}
  .btn-amber {{ background: var(--amber); color: #451a03; }}
  .btn-danger {{ background: rgba(239,68,68,0.18); color: #fca5a5; border: 1px solid rgba(239,68,68,0.4); }}
  .pacing-bar {{ background: rgba(245,158,11,0.12); border: 1px solid rgba(245,158,11,0.35); color: #fde68a; padding: 10px 16px; border-radius: 10px; margin-bottom: 18px; font-size: 13px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(520px, 1fr)); gap: 16px; }}
  @media (max-width: 600px) {{ .grid {{ grid-template-columns: 1fr; }} }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; display: flex; flex-direction: column; gap: 10px; }}
  .card.done {{ border-color: rgba(34,197,94,0.6); opacity: 0.85; }}
  .card-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }}
  .card-title {{ font-size: 15px; font-weight: 700; margin: 0 0 4px; }}
  .meta {{ font-size: 12px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 6px; }}
  textarea.post-box {{ width: 100%; min-height: 215px; background: #0f172a; color: #e2e8f0; border: 1px solid var(--border); border-radius: 8px; padding: 12px; font-size: 13.5px; line-height: 1.5; font-family: inherit; resize: vertical; }}
  .actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .modal-bg {{ display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.7); align-items: center; justify-content: center; z-index: 50; padding: 16px; }}
  .modal-bg.open {{ display: flex; }}
  .modal {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 20px; width: 100%; max-width: 560px; display: flex; flex-direction: column; gap: 12px; }}
  .field {{ display: flex; flex-direction: column; gap: 5px; font-size: 13px; }}
  .toast {{ position: fixed; bottom: 20px; right: 20px; background: #16a34a; color: white; padding: 10px 18px; border-radius: 10px; font-weight: 600; font-size: 13px; display: none; z-index: 99; box-shadow: 0 8px 24px rgba(0,0,0,0.4); }}
</style>
</head>
<body>
<header>
  <h1>🏘️ Bảng Điều Khiển Đăng Hội Nhóm BĐS — Lynn Times Onsen Retreat Nam Hà Nội</h1>
  <div class="sub">
    <span class="badge">{mode_badge}</span>
    <span class="badge green" id="progressBadge">Hôm nay: 0 nhóm</span>
    <span class="badge amber">Khuyến nghị chống spam: 5–8 nhóm/ngày • nghỉ 2–3 phút/nhóm</span>
  </div>
</header>

<div class="container">
  <div class="toolbar">
    <div class="toolbar-left">
      <label style="font-size:13px;color:var(--muted)">Chủ đề đẩy hôm nay:</label>
      <select id="topicSelect"></select>
      <button class="btn-outline" id="btnShuffle">🔀 Đổi câu chữ mới</button>
    </div>
    <div class="toolbar-right">
      <button class="btn-amber" id="btnPackImages">📦 Tải & Chuẩn bị bộ ảnh (Drive)</button>
      <button class="btn-primary" id="btnAddGroup">+ Thêm / Sửa Nhóm BĐS</button>
    </div>
  </div>

  <div class="pacing-bar" id="pacingBar">
    <span>🛡️ <b>Mẹo đăng an toàn & duyệt cao:</b> Mỗi nhóm đã có góc viết riêng + tự ẩn SĐT ở nhóm cấm SĐT. Bấm <b>Copy bài</b> → <b>Mở Nhóm</b> → dán bài + kéo ảnh từ thư mục ảnh vào.</span>
    <span id="cooldownTimer" style="font-weight:700"></span>
  </div>

  <div class="grid" id="cardsGrid"></div>
</div>

<!-- Modal Add/Edit Group -->
<div class="modal-bg" id="groupModal">
  <div class="modal">
    <h3 style="margin:0" id="modalTitle">Thêm Nhóm Bất Động Sản</h3>
    <input type="hidden" id="editGroupId" />
    <div class="field">
      <label>Tên nhóm Facebook</label>
      <input type="text" id="gName" placeholder="VD: Hội Mua Bán Nhà Đất Hà Nam - Phủ Lý" />
    </div>
    <div class="field">
      <label>Link nhóm Facebook (dán URL thật của nhóm)</label>
      <input type="text" id="gUrl" placeholder="https://www.facebook.com/groups/..." />
    </div>
    <div class="field">
      <label>Góc tiếp cận nội dung</label>
      <select id="gAngle"></select>
    </div>
    <div class="field">
      <label><input type="checkbox" id="gAllowPhone" checked /> Nhóm cho phép để Hotline / Zalo (0912 216 201)</label>
    </div>
    <div class="field">
      <label>Ghi chú riêng (tùy chọn)</label>
      <input type="text" id="gNotes" placeholder="VD: Admin duyệt lúc 19h, nên kèm 4 ảnh mặt bằng" />
    </div>
    <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:6px">
      <button class="btn-outline" id="btnCancelModal">Hủy</button>
      <button class="btn-primary" id="btnSaveGroup">💾 Lưu nhóm</button>
    </div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
const LIVE_SERVER = {str(live_server).lower()};
let PLAN = {plan_json};
let SEED = 0;
let cooldownEnd = 0;

function showToast(msg, isErr=false) {{
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.background = isErr ? '#dc2626' : '#16a34a';
  el.style.display = 'block';
  setTimeout(() => el.style.display = 'none', 2800);
}}

function startCooldown(seconds=120) {{
  cooldownEnd = Date.now() + seconds * 1000;
}}

setInterval(() => {{
  const el = document.getElementById('cooldownTimer');
  if (!cooldownEnd) {{ el.textContent = ''; return; }}
  const left = Math.max(0, Math.ceil((cooldownEnd - Date.now()) / 1000));
  if (left > 0) {{
    const m = Math.floor(left / 60), s = left % 60;
    el.textContent = `⏳ Nên nghỉ ${{m}}:${{String(s).padStart(2,'0')}} trước khi đăng nhóm tiếp theo`;
  }} else {{
    el.textContent = '✅ Đã đủ giãn cách, sẵn sàng đăng nhóm tiếp theo!';
  }}
}}, 1000);

function renderAll() {{
  const sel = document.getElementById('topicSelect');
  sel.innerHTML = PLAN.topics.map(t =>
    `<option value="${{t.key}}" ${{t.key === PLAN.selected_topic.key ? 'selected' : ''}}>${{t.label}} ${{t.image_count ? '(' + t.image_count + ' ảnh)' : ''}}</option>`
  ).join('');

  const angleSel = document.getElementById('gAngle');
  angleSel.innerHTML = Object.entries(PLAN.angles).map(([k, v]) => `<option value="${{k}}">${{v}}</option>`).join('');

  document.getElementById('progressBadge').textContent = `Hôm nay: ${{PLAN.posted_today_count}} / ${{PLAN.cards.length}} nhóm`;

  const grid = document.getElementById('cardsGrid');
  grid.innerHTML = PLAN.cards.map((c, i) => `
    <div class="card ${{c.posted_today ? 'done' : ''}}">
      <div class="card-head">
        <div>
          <div class="card-title">${{i + 1}}. ${{c.group.name}}</div>
          <div class="meta">
            <span class="badge">${{c.angle_label}}</span>
            <span class="badge ${{c.group.allow_phone ? 'green' : 'amber'}}">${{c.group.allow_phone ? '📞 Có Hotline/Zalo' : '🚫 Ẩn SĐT (nhóm duyệt kỹ)'}}</span>
            ${{c.pack_photo_count ? `<span class="badge green">🖼️ ${{c.pack_photo_count}} ảnh sẵn sàng</span>` : ''}}
            ${{c.posted_today ? '<span class="badge green">✅ Đã đăng hôm nay</span>' : ''}}
          </div>
        </div>
        <div style="display:flex;gap:6px">
          <button class="btn-outline" style="padding:5px 9px" onclick="openEditModal('${{c.group.id}}')">✏️</button>
          <button class="btn-danger" style="padding:5px 9px" onclick="deleteGroup('${{c.group.id}}')">🗑️</button>
        </div>
      </div>
      <textarea class="post-box" id="txt_${{i}}">${{c.post_text}}</textarea>
      <div class="actions">
        <button class="btn-primary" onclick="copyText(${{i}}, this)">📋 Copy nội dung</button>
        <a href="${{c.group.url}}" target="_blank" rel="noopener" style="text-decoration:none">
          <button class="btn-outline" type="button">🔗 Mở Nhóm Facebook</button>
        </a>
        ${{c.pack_dir ? `<button class="btn-amber" onclick="openFolder('${{c.group.id}}')">📁 Mở thư mục ảnh</button>` : ''}}
        <button class="btn-green" onclick="markPosted('${{c.group.id}}')">✅ Đánh dấu Đã đăng</button>
      </div>
    </div>
  `).join('');
}}

async function copyText(idx, btn) {{
  const val = document.getElementById('txt_' + idx).value;
  await navigator.clipboard.writeText(val);
  const old = btn.textContent;
  btn.textContent = '✅ Đã copy!';
  showToast('Đã copy bài viết! Dán (Ctrl+V) vào nhóm Facebook.');
  setTimeout(() => btn.textContent = old, 1800);
}}

async function refreshPlan(topicKey) {{
  if (!LIVE_SERVER) {{ showToast('Chạy file mo_bang_dang_nhom.bat để đổi chủ đề & tải ảnh trực tiếp!', true); return; }}
  const r = await fetch(`/api/plan?topic=${{encodeURIComponent(topicKey)}}&seed=${{SEED}}`);
  PLAN = await r.json();
  renderAll();
}}

document.getElementById('topicSelect').addEventListener('change', e => refreshPlan(e.target.value));
document.getElementById('btnShuffle').addEventListener('click', () => {{ SEED += 1; refreshPlan(PLAN.selected_topic.key); showToast('Đã đổi biến thể câu chữ mới cho tất cả các nhóm!'); }});

document.getElementById('btnPackImages').addEventListener('click', async () => {{
  if (!LIVE_SERVER) {{ showToast('Hãy mở qua mo_bang_dang_nhom.bat để tự động tải ảnh từ Drive!', true); return; }}
  showToast('Đang tải & nén bộ ảnh từ Google Drive cho từng nhóm...');
  const r = await fetch('/api/pack-images', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ topic: PLAN.selected_topic.key, photos_per_group: 4 }})
  }});
  const d = await r.json();
  if (!r.ok) {{ showToast(d.error || 'Lỗi tải ảnh', true); return; }}
  showToast(`Đã chuẩn bị xong bộ ảnh riêng cho ${{Object.keys(d.folders || {{}}).length}} nhóm!`);
  await refreshPlan(PLAN.selected_topic.key);
}});

async function openFolder(groupId) {{
  if (!LIVE_SERVER) return;
  await fetch('/api/open-folder', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ topic: PLAN.selected_topic.key, group_id: groupId }})
  }});
}}

async function markPosted(groupId) {{
  if (!LIVE_SERVER) {{ showToast('Chạy mo_bang_dang_nhom.bat để lưu lịch sử đã đăng!', true); return; }}
  const r = await fetch('/api/mark-posted', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ group_id: groupId, topic: PLAN.selected_topic.key }})
  }});
  if (r.ok) {{
    startCooldown(150);
    showToast('Đã lưu trạng thái Đã đăng! Nghỉ ~2 phút trước khi đăng nhóm tiếp theo nhé.');
    await refreshPlan(PLAN.selected_topic.key);
  }}
}}

function openEditModal(groupId=null) {{
  const m = document.getElementById('groupModal');
  if (groupId) {{
    const card = PLAN.cards.find(c => c.group.id === groupId);
    const g = card.group;
    document.getElementById('modalTitle').textContent = 'Chỉnh sửa Nhóm BĐS';
    document.getElementById('editGroupId').value = g.id;
    document.getElementById('gName').value = g.name;
    document.getElementById('gUrl').value = g.url;
    document.getElementById('gAngle').value = g.preferred_angle;
    document.getElementById('gAllowPhone').checked = !!g.allow_phone;
    document.getElementById('gNotes').value = g.notes || '';
  }} else {{
    document.getElementById('modalTitle').textContent = 'Thêm Nhóm Bất Động Sản Mới';
    document.getElementById('editGroupId').value = '';
    document.getElementById('gName').value = '';
    document.getElementById('gUrl').value = '';
    document.getElementById('gAllowPhone').checked = true;
    document.getElementById('gNotes').value = '';
  }}
  m.classList.add('open');
}}

document.getElementById('btnAddGroup').addEventListener('click', () => openEditModal(null));
document.getElementById('btnCancelModal').addEventListener('click', () => document.getElementById('groupModal').classList.remove('open'));

document.getElementById('btnSaveGroup').addEventListener('click', async () => {{
  if (!LIVE_SERVER) {{ showToast('Mở bằng mo_bang_dang_nhom.bat để lưu thay đổi nhóm!', true); return; }}
  const payload = {{
    id: document.getElementById('editGroupId').value || undefined,
    name: document.getElementById('gName').value.trim(),
    url: document.getElementById('gUrl').value.trim(),
    preferred_angle: document.getElementById('gAngle').value,
    allow_phone: document.getElementById('gAllowPhone').checked,
    notes: document.getElementById('gNotes').value.trim(),
  }};
  if (!payload.name || !payload.url) {{ showToast('Vui lòng nhập Tên nhóm và Link nhóm!', true); return; }}
  const r = await fetch('/api/save-group', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify(payload)
  }});
  if (r.ok) {{
    document.getElementById('groupModal').classList.remove('open');
    showToast('Đã lưu thông tin nhóm!');
    await refreshPlan(PLAN.selected_topic.key);
  }}
}});

async function deleteGroup(groupId) {{
  if (!LIVE_SERVER) return;
  if (!confirm('Xóa nhóm này khỏi danh sách?')) return;
  await fetch('/api/delete-group', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ id: groupId }})
  }});
  showToast('Đã xóa nhóm.');
  await refreshPlan(PLAN.selected_topic.key);
}}

renderAll();
</script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send_json(self, data: Any, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            plan = build_distribution_plan()
            html = render_dashboard_html(plan, live_server=True).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if parsed.path == "/api/plan":
            qs = parse_qs(parsed.query)
            topic = (qs.get("topic") or [None])[0]
            seed = int((qs.get("seed") or ["0"])[0])
            self._send_json(build_distribution_plan(topic_key=topic, seed_offset=seed))
            return

        self.send_error(404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        body = self._read_json()

        try:
            if parsed.path == "/api/pack-images":
                topic_key = body.get("topic")
                photos_per_group = int(body.get("photos_per_group", 4))
                topics = load_available_topics()
                topic = next((t for t in topics if t["key"] == topic_key), None)
                if not topic or not topic.get("sample_images"):
                    self._send_json({"error": "Chủ đề này không có bộ ảnh để tải."}, status=400)
                    return
                folders = package_images_for_groups(topic, load_groups(), photos_per_group=photos_per_group)
                self._send_json({"ok": True, "folders": folders})
                return

            if parsed.path == "/api/open-folder":
                topic_key = body.get("topic", "")
                group_id = body.get("group_id", "")
                target = GROUP_PACKS_DIR / topic_key / group_id
                if target.exists() and sys.platform == "win32":
                    os.startfile(str(target))
                self._send_json({"ok": True, "path": str(target)})
                return

            if parsed.path == "/api/mark-posted":
                hist = load_group_history()
                hist.setdefault("posted_log", []).append(
                    {
                        "group_id": body.get("group_id"),
                        "topic": body.get("topic"),
                        "posted_at": datetime.now().isoformat(),
                    }
                )
                save_group_history(hist)
                self._send_json({"ok": True})
                return

            if parsed.path == "/api/save-group":
                groups = load_groups()
                gid = body.get("id")
                if gid:
                    for g in groups:
                        if g["id"] == gid:
                            g.update(
                                {
                                    "name": body["name"],
                                    "url": body["url"],
                                    "preferred_angle": body["preferred_angle"],
                                    "allow_phone": bool(body.get("allow_phone", True)),
                                    "notes": body.get("notes", ""),
                                }
                            )
                            break
                else:
                    slug = re.sub(r"[^a-z0-9]+", "_", body["name"].lower()).strip("_")[:32] or f"group_{random.randint(100,999)}"
                    groups.append(
                        {
                            "id": f"{slug}_{random.randint(10,99)}",
                            "name": body["name"],
                            "url": body["url"],
                            "preferred_angle": body["preferred_angle"],
                            "allow_phone": bool(body.get("allow_phone", True)),
                            "notes": body.get("notes", ""),
                        }
                    )
                save_groups(groups)
                self._send_json({"ok": True})
                return

            if parsed.path == "/api/delete-group":
                gid = body.get("id")
                groups = [g for g in load_groups() if g["id"] != gid]
                save_groups(groups)
                self._send_json({"ok": True})
                return

            self.send_error(404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=500)


def export_static_dashboard(topic_key: str | None = None) -> Path:
    plan = build_distribution_plan(topic_key=topic_key)
    out = OUTPUT_DIR / "group_dashboard.html"
    out.write_text(render_dashboard_html(plan, live_server=False), encoding="utf-8")
    return out


def serve_dashboard(port: int = 8765, open_browser: bool = True) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), DashboardHandler)
    url = f"http://127.0.0.1:{port}"
    print(f"Group Distribution Dashboard running at {url} (Press Ctrl+C to stop)", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Facebook Real Estate Group Content Distribution Kit")
    parser.add_argument("--mode", choices=["serve", "export", "pack"], default="serve")
    parser.add_argument("--topic", default=None, help="Topic key (e.g. mat_bang_thap_tang, phoi_canh_tong_quan)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    if args.mode == "export":
        out = export_static_dashboard(topic_key=args.topic)
        print("Exported static Group Dashboard:", out)
        return

    if args.mode == "pack":
        plan = build_distribution_plan(topic_key=args.topic)
        folders = package_images_for_groups(plan["selected_topic"], load_groups())
        print(json.dumps({"topic": plan["selected_topic"]["key"], "folders": folders}, ensure_ascii=False, indent=2))
        return

    serve_dashboard(port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
