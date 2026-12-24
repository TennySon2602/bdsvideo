"""Brochure-grounded title & post generator for Lynn Times Onsen Retreat Nam Ha Noi.

Supports:
1. Normal videos (TVC / VTV news / project intro / progress / location / market / events):
   Generates promotional, well-proportioned Vietnamese titles (70-115 chars) + concise descriptions.
2. Images (3. Mặt bằng & 2. Phối cảnh dự án):
   Automatically maps each image subfolder to exact specs from `_view` Brochure
   (`data/knowledge_base.json`) to produce:
   - Real estate portal titles (Batdongsan.com.vn / Chợ Tốt / Alonhadat / Website)
   - SEO website description
   - Social media post caption + hashtags
3. Optional AI enhancement via GEMINI_API_KEY or OPENAI_API_KEY when configured.
"""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import requests

from config import (
    CONTACT_HOTLINE_DISPLAY,
    CONTACT_HOTLINE_INTL,
    CONTACT_ZALO_URL,
    KNOWLEDGE_BASE_PATH,
)


def load_knowledge_base(path: Path = KNOWLEDGE_BASE_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 1. NORMAL VIDEO TITLE & PROMO DESCRIPTION GENERATOR
# ---------------------------------------------------------------------------

def generate_normal_video_content(video: dict[str, Any], kb: dict[str, Any]) -> dict[str, Any]:
    """Generate a well-proportioned promotional title & description for a normal/long-form video."""
    name = video["name"]
    folder = video.get("folder_path", "")
    # Use subfolder + filename (exclude the root "Video - TVC" label so "tvc" doesn't match everything)
    sub_or_name = f"{video.get('subfolder', '')} {name}".lower()
    name_low = name.lower()
    project = kb["project_name"]

    if "vtv3" in sub_or_name or "vtv" in sub_or_name:
        if "logo" in name_low or "vtv3" in name_low:
            title = (
                "Bản Tin VTV3: Lynn Times Onsen Retreat Nam Hà Nội – Làng Trị Liệu Khoáng Nóng "
                "Cạnh BV Bạch Mai & Việt Đức CS2"
            )
        else:
            title = (
                "Bản Tin Truyền Hình VTV: Tiềm Năng Bất Động Sản Trị Liệu Khoáng Nóng "
                "Lynn Times Onsen Retreat Nam Hà Nội"
            )
        angle = "Bản tin truyền hình VTV bảo chứng uy tín & tầm nhìn bất động sản trị liệu vùng Thủ đô."
    elif "năng lực vận hành" in sub_or_name or "bảo chứng" in sub_or_name:
        if "khoáng nóng" in sub_or_name or "tiện ích" in sub_or_name:
            title = (
                "Trải Nghiệm Tiện Ích Khoáng Nóng Onsen Chuẩn Nhật – Bảo Chứng Chất Lượng "
                "Vận Hành Tại Lynn Times Nam Hà Nội"
            )
            angle = "Khám phá thực tế hệ sinh thái khoáng nóng Onsen và năng lực vận hành thực chứng của Onsen Fuji."
        else:
            title = (
                "Bảo Chứng Năng Lực Vận Hành Tập Đoàn Onsen Fuji – Khẳng Định Giá Trị Bền Vững "
                "Lynn Times Onsen Retreat Nam Hà Nội"
            )
            angle = "Minh chứng năng lực phát triển và vận hành thực tế các tổ hợp nghỉ dưỡng khoáng nóng của Tập đoàn Onsen Fuji."
    elif "tiến độ" in sub_or_name or "tien do" in sub_or_name:
        title = (
            "Cập Nhật Tiến Độ Thực Tế Lynn Times Onsen Retreat Nam Hà Nội – Hạ Tầng Đồng Bộ "
            "Sát Bệnh Viện Bạch Mai & Việt Đức CS2"
        )
        angle = "Cập nhật tiến độ thi công thực tế tại công trường dự án trên trục QL 21B lộ giới 73m."
    elif "vị trí" in sub_or_name or "vi tri" in sub_or_name:
        title = (
            "Phân Tích Vị Trí Chiến Lược Lynn Times Nam Hà Nội – Kết Nối 2km Bạch Mai CS2, "
            "4km Việt Đức CS2 & Chuỗi KCN Trọng Điểm"
        )
        angle = "Tâm điểm kết nối y tế tuyến Trung ương, giao thông QL 21B và khu công nghiệp phía Nam Hà Nội."
    elif "thị trường" in sub_or_name or "thi truong" in sub_or_name:
        title = (
            "Toàn Cảnh Thị Trường BĐS Nam Hà Nội – Cơ Hội Đón Đầu Làn Sóng An Cư & Đầu Tư "
            "Làng Trị Liệu Lynn Times Onsen Retreat"
        )
        angle = "Phân tích động lực tăng trưởng hạ tầng, y tế và nhu cầu lưu trú chuyên gia tại khu vực Nam Hà Nội."
    elif "căn hộ mẫu" in sub_or_name or "nhật bản" in sub_or_name:
        title = (
            "Tham Quan Căn Hộ Mẫu Phong Cách Nhật Bản – Không Gian Trị Liệu Tinh Tế "
            "Của Hệ Thống Lynn Times Onsen Fuji"
        )
        angle = "Trải nghiệm thực tế vật liệu gỗ, đá tự nhiên, ánh sáng mở và công năng trị liệu chuẩn Nhật."
    elif "khách sạn" in sub_or_name or "thanh thủy" in sub_or_name:
        title = (
            "Thực Tế Vận Hành Khách Sạn Lynn Times Thanh Thủy – Minh Chứng Đẳng Cấp "
            "Của Chủ Đầu Tư Onsen Fuji Tại Nam Hà Nội"
        )
        angle = "Dự án vận hành thành công thực tế tạo niềm tin vững chắc cho khách hàng đầu tư Lynn Times Nam Hà Nội."
    elif "sự kiện" in sub_or_name or "recap" in sub_or_name:
        if "4-7" in name_low:
            title = (
                "Recap Sự Kiện Hà Nam 4/7: Sức Nóng Dự Án Làng Trị Liệu Khoáng Nóng "
                "Lynn Times Onsen Retreat Nam Hà Nội"
            )
        else:
            title = (
                "Recap Sự Kiện Nổi Bật Lynn Times Onsen Retreat Nam Hà Nội – Sức Hút Dòng Sản Phẩm "
                "Bất Động Sản Trị Liệu Vùng Thủ Đô"
            )
        angle = "Không khí sôi động và sự quan tâm lớn từ nhà đầu tư, khách hàng tại sự kiện giới thiệu dự án."
    elif "giới thiệu dự án" in sub_or_name or "tvc" in name_low or "ofg" in sub_or_name:
        if "bản cắt" in sub_or_name:
            title = (
                "Khám Phá Nhanh Lynn Times Onsen Retreat Nam Hà Nội – Làng Trị Liệu Khoáng Nóng "
                "5,9ha Giữa Trung Tâm Y Tế Vùng Thủ Đô"
            )
        elif "2026" in sub_or_name:
            title = (
                "TVC Chính Thức 2026: Lynn Times Onsen Retreat Nam Hà Nội – Bất Động Sản Trị Liệu "
                "Đột Phá Phía Nam Thủ Đô"
            )
        elif "onsen 4" in sub_or_name or "ofg" in sub_or_name:
            title = (
                "Hệ Sinh Thái Nghỉ Dưỡng Khoáng Nóng Onsen Fuji – Chuẩn Sống Trị Liệu Thân Tâm Trí "
                "Tại Lynn Times Nam Hà Nội"
            )
        else:
            title = (
                "Giới Thiệu Dự Án Lynn Times Onsen Retreat Nam Hà Nội – Làng Trị Liệu Khoáng Nóng "
                "Và Y Tế 24/7 Cửa Ngõ Thủ Đô"
            )
        angle = "TVC tổng quan quy mô 5,9ha, kiến trúc chuẩn Nhật và 2 phân khu Premier Villas & Thera Home."
    elif "kv chieu" in sub_or_name or "tang 2" in sub_or_name:
        title = (
            "Key Visual Trình Chiếu Chính Thức: Lynn Times Onsen Retreat Nam Hà Nội – "
            "Làng Trị Liệu Giữa Trung Tâm Y Tế Vùng Thủ Đô"
        )
        angle = "Video Key Visual giới thiệu nhận diện dự án Lynn Times Onsen Retreat Nam Hà Nội."
    else:
        clean_stem = re.sub(r"[_-]+", " ", Path(name).stem).strip()
        title = (
            f"Lynn Times Onsen Retreat Nam Hà Nội | {clean_stem} – "
            "Làng Trị Liệu Khoáng Nóng Giữa Trung Tâm Y Tế Vùng Thủ Đô"
        )
        angle = "Video giới thiệu giá trị sống trị liệu và tiềm năng đầu tư tại Lynn Times Onsen Retreat Nam Hà Nội."

    # Keep title concise and well-proportioned (ideally 75-120 chars)
    description = (
        f"{angle}\n\n"
        f"✨ {project} – \"{kb['tagline']}\" do {kb['developer']} phát triển:\n"
        f"• Quy mô: {kb['scale']['total_area']} (>30% cây xanh & cảnh quan chuẩn Nhật), hơn 1.200 sản phẩm.\n"
        f"• Vị trí: {kb['location']['address']} – cách BV Bạch Mai CS2 chỉ 2km, BV Việt Đức CS2 chỉ 4km, cách TP. Hà Nội 50km.\n"
        f"• 2 Phân khu đẳng cấp:\n"
        f"  - Premier Villas (Thấp tầng 3,2ha – 130 căn): Biệt thự Song lập 120–170m², Liền kề Grand Villas 120m², Shoptel Elite Shop 90m².\n"
        f"  - Thera Home (Cao tầng 2,7ha): 1.040 căn hộ trị liệu có chăm sóc y tế 24/7 & 82 căn shoptel khối đế.\n"
        f"• Hệ tiện ích khoáng nóng Sora Onsen Park, Thera Retreat & Spa, Nhà hàng Thực dưỡng & Detox Lab 24/7.\n\n"
        f"📩 Liên hệ ngay để nhận bảng hàng, mặt bằng chi tiết và chính sách ưu đãi mới nhất!\n"
        f"#LynnTimesNamHaNoi #LynnTimesOnsenRetreat #OnsenFuji #BatDongSanTriLieu #NamHaNoi #KhoangNongOnsen"
    )

    return {
        "video_id": video["id"],
        "video_name": name,
        "folder_path": folder,
        "drive_url": video["drive_url"],
        "media_type": "normal_video",
        "title": title,
        "title_length": len(title),
        "description": description,
    }


# ---------------------------------------------------------------------------
# 2. IMAGE GROUPING & BROCHURE-BASED CONTENT GENERATOR
# ---------------------------------------------------------------------------

def classify_image_group(img: dict[str, Any]) -> str:
    """Group images into semantic topics aligned with the Brochure sections."""
    folder = img.get("folder_path", "")
    sub = img.get("subfolder", "")
    name = img.get("name", "")
    low = f"{folder} {name}".lower()

    if "mặt bằng" in low:
        if "cao tầng" in low:
            return "mat_bang_cao_tang"
        if "thấp tầng" in low:
            return "mat_bang_thap_tang"
        if "tiện ích" in low:
            return "mat_bang_tien_ich"
        if "map" in low or "vị trí" in low:
            return "mat_bang_vi_tri"
        return "mat_bang_tong_the"

    # 2. Phối cảnh dự án
    if "căn hộ mẫu" in low or "nút bấm" in low:
        return "phoi_canh_can_ho_mau"
    if "cao tầng" in low:
        return "phoi_canh_cao_tang"
    if "thấp tầng" in low:
        return "phoi_canh_thap_tang"
    if "3 ảnh phối cảnh" in low:
        return "phoi_canh_tong_quan"
    if "pc động" in low:
        return "phoi_canh_dong"
    if sub:
        return f"phoi_canh_{re.sub(r'[^a-z0-9]+', '_', sub.lower()).strip('_')}"
    return "phoi_canh_tong_quan"


def _build_brochure_post_by_topic(topic: str, images: list[dict[str, Any]], kb: dict[str, Any]) -> dict[str, Any]:
    pv = kb["zones"]["premier_villas"]
    th = kb["zones"]["thera_home"]
    loc = kb["location"]

    topics_map: dict[str, dict[str, Any]] = {
        "mat_bang_thap_tang": {
            "topic_label": "Mặt bằng Phân khu Thấp tầng Premier Villas",
            "san_bds_titles": [
                "Mặt bằng Biệt thự & Shoptel Premier Villas Lynn Times Nam Hà Nội 90-170m², cách Bạch Mai CS2 2km",
                "Bán Biệt thự Song lập & Liền kề Lynn Times Nam Hà Nội (120-170m²) – Làng trị liệu khoáng nóng Onsen",
                "Quỹ căn Thấp tầng Premier Villas 130 căn – Shoptel 90m², Biệt thự 120-170m² mặt QL 21B lộ giới 73m",
            ],
            "headline": "CHI TIẾT MẶT BẰNG PHÂN KHU THẤP TẦNG PREMIER VILLAS – 130 TUYỆT TÁC BIỆT LẬP TẠI LYNN TIMES NAM HÀ NỘI",
            "body_blocks": [
                f"{pv['name']} có quy mô {pv['area']}, quy hoạch giới hạn chỉ {pv['total_units']} sản phẩm nằm bao quanh hệ công viên trung tâm Central Park, dòng suối trị liệu Healing Stream và tổ hợp Onsen Wellness Center.",
                "📐 CƠ CẤU SẢN PHẨM THEO MẶT BẰNG CHÍNH THỨC:\n" + "\n".join(f"• {p}" for p in pv["products"]),
                "🌿 THIẾT KẾ CHUẨN PHÒNG DƯỠNG SINH THU NHỎ:\n" + "\n".join(f"• {h}" for h in pv["highlights"]),
                "♨️ TIỆN ÍCH TRỊ LIỆU NỘI KHU ĐẶC QUYỀN:\n" + "\n".join(f"• {a}" for a in pv["amenities"]),
            ],
            "hashtags": "#PremierVillas #BietThuNamHaNoi #LynnTimesNamHaNoi #ShoptelEliteShop #OnsenFuji #BatDongSanTriLieu",
        },
        "mat_bang_cao_tang": {
            "topic_label": "Mặt bằng Phân khu Cao tầng Thera Home",
            "san_bds_titles": [
                "Mặt bằng Căn hộ trị liệu Thera Home Lynn Times Nam Hà Nội 32-86m², chăm sóc y tế 24/7, 2km Bạch Mai CS2",
                "Ra mắt Căn hộ khoáng nóng Thera Home Nam Hà Nội (Suite 32m² – Premier+ 86m²) mặt QL 21B 73m",
                "Sở hữu Căn hộ trị liệu Thera Home Onsen Fuji – 1.040 căn chuẩn Nhật tích hợp Sora Onsen Park & Y tế 24/7",
            ],
            "headline": "MẶT BẰNG PHÂN KHU CAO TẦNG THERA HOME – TỔ HỢP CĂN HỘ TRỊ LIỆU CÓ CHĂM SÓC Y TẾ 24/7 PHÍA NAM HÀ NỘI",
            "body_blocks": [
                f"Tọa lạc trên quỹ đất {th['area']} mặt đường QL 21B (lộ giới 73m), {th['name']} cung cấp {th['total_apartments']} căn hộ trị liệu cùng {th['shoptel_podium']} căn shoptel khối đế — đón trọn nhu cầu an dưỡng đa thế hệ và lưu trú của đội ngũ y bác sĩ, chuyên gia.",
                "📐 CƠ CẤU DIỆN TÍCH CĂN HỘ THERA HOME:\n" + "\n".join(f"• {p}" for p in th["products"]),
                "🏥 HỆ SINH THÁI CHĂM SÓC SỨC KHỎE & KHOÁNG NÓNG ĐẶC QUYỀN:\n" + "\n".join(f"• {a}" for a in th["amenities"]),
            ],
            "hashtags": "#TheraHome #CanHoTriLieu #LynnTimesNamHaNoi #SoraOnsenPark #OnsenFuji #CanHoNamHaNoi",
        },
        "mat_bang_tien_ich": {
            "topic_label": "Mặt bằng Hệ sinh thái Tiện ích Trị liệu",
            "san_bds_titles": [
                "Khám phá Hệ tiện ích khoáng nóng Sora Onsen Park & Y tế 24/7 tại Lynn Times Onsen Retreat Nam Hà Nội",
                "Làng trị liệu Lynn Times Nam Hà Nội >30% mảng xanh, bể khoáng nóng 4 mùa, 5 phòng Sauna & Detox Lab 24/7",
                "Toàn cảnh mặt bằng tiện ích 3 trụ cột Y học – Tinh thần – Tự nhiên tại Lynn Times Nam Hà Nội",
            ],
            "headline": "HỆ SINH THÁI TIỆN ÍCH TRỊ LIỆU 3 TRỤ CỘT (Y HỌC – TINH THẦN – TỰ NHIÊN) TẠI LYNN TIMES NAM HÀ NỘI",
            "body_blocks": [
                f"Với mật độ mảng xanh chiếm {kb['scale']['green_ratio']}, Lynn Times Onsen Retreat Nam Hà Nội kết nối liền mạch hai phân khu Premier Villas và Thera Home trong một hệ giá trị chăm sóc sức khỏe chủ động toàn diện.",
                "♨️ TỔ HỢP KHOÁNG NÓNG & SAUNA:\n• Sora Onsen Park & Onsen Wellness Center: Natural Onsen, Japanese Onsen, Herbal Onsen, Hinoki Onsen, High-Tech Micro Bubble, Hydro Onsen và Bể bơi khoáng nóng 4 mùa.\n• Hệ thống Sauna 5 liệu pháp: xông khô truyền thống, đá muối Himalaya, đá quý, gỗ Hinoki, thảo dược, xông tuyết lạnh Igloo và phòng Oxy tươi.",
                "🩺 CHĂM SÓC Y HỌC & PHỤC HỒI 24/7:\n• Health Care 24/7 (phòng khám nội khu, bác sĩ – điều dưỡng trực, nút bấm khẩn cấp).\n• Nhà hàng Thực dưỡng organic 24/7 & Detox Lab 24/7 tư vấn phác đồ theo cơ địa.\n• Oxy Healing Lounge, Thera Center (xung điện trị liệu), Thera Sound (trị liệu âm thanh).",
                "🍃 KHÔNG GIAN THIỀN & CỘNG ĐỒNG:\n• Vườn thiền 5 giác quan Zen Garden & Thera Garden (thiền đá thạch anh, đi bộ chân trần trên sỏi, Yoga, Tai Chi), Sakura Path, Sky Garden & Camping Garden trên mái.",
            ],
            "hashtags": "#TienIchLynnTimes #SoraOnsenPark #KhoangNongOnsen #SongKhoeChuDong #LynnTimesNamHaNoi",
        },
        "mat_bang_vi_tri": {
            "topic_label": "Bản đồ Vị trí & Kết nối Hạ tầng Nam Hà Nội",
            "san_bds_titles": [
                "Vị trí vàng Lynn Times Nam Hà Nội: Mặt đường QL 21B (73m), cách BV Bạch Mai CS2 2km, Việt Đức CS2 4km",
                "Tâm điểm kết nối Y tế & KCN phía Nam Thủ đô – Lynn Times Onsen Retreat Nam Hà Nội (50km tới Hà Nội)",
                "Bản đồ liên kết vùng Lynn Times Nam Hà Nội – Giao điểm 2 bệnh viện tuyến TW & 4 KCN lớn",
            ],
            "headline": "VỊ TRÍ CHIẾN LƯỢC LYNN TIMES NAM HÀ NỘI – LÀNG TRỊ LIỆU GIỮA TRUNG TÂM Y TẾ VÙNG THỦ ĐÔ",
            "body_blocks": [
                f"Tọa lạc tại {loc['address']}, dự án nằm ngay giao điểm hạ tầng huyết mạch kết nối Thủ đô và các tỉnh Đồng bằng Bắc Bộ.",
                "📍 LIÊN KẾT VÙNG ĐẮT GIÁ:\n" + "\n".join(f"• {c}" for c in loc["connections"]),
                "💡 LỢI THẾ KÉP AN CƯ & KHAI THÁC:\n• Cận kề 2 bệnh viện tuyến Trung ương mang lại sự an tâm tuyệt đối cho người cao tuổi và gia đình đa thế hệ.\n• Đón nguồn cầu thuê lưu trú ổn định từ đội ngũ y bác sĩ, người nhà bệnh nhân và hàng chục nghìn chuyên gia tại 4 KCN lân cận.",
            ],
            "hashtags": "#ViTriLynnTimes #BachMaiCoSo2 #VietDucCoSo2 #NamHaNoi #QL21B #DauTuBDS",
        },
        "phoi_canh_can_ho_mau": {
            "topic_label": "Phối cảnh & Nội thất Căn hộ mẫu Cao tầng Thera Home",
            "san_bds_titles": [
                "Ngắm trọn Căn hộ mẫu Thera Home Lynn Times Nam Hà Nội – Kiến trúc Nhật tối giản, tích hợp Y tế 24/7",
                "Bên trong Căn hộ trị liệu Thera Home (32-86m²): Vật liệu gỗ đá tự nhiên, chuẩn sống wellness Onsen Fuji",
                "Mở bán Căn hộ trị liệu Thera Home Nam Hà Nội – Thiết kế chuẩn Nhật, nút gọi y tế 24/7, 2km Bạch Mai CS2",
            ],
            "headline": "CHẠM TỚI CHUẨN SỐNG AN DƯỠNG CHUẨN NHẬT BÊN TRONG CĂN HỘ MẪU THERA HOME – LYNN TIMES NAM HÀ NỘI",
            "body_blocks": [
                "Lấy cảm hứng thiết kế từ xứ sở mặt trời mọc, mỗi căn hộ Thera Home là một chốn an trú cân bằng: không gian mở đón gió và ánh sáng tự nhiên, sử dụng chất liệu gỗ, đá tự nhiên và thiết bị kháng khuẩn an toàn cho sức khỏe.",
                "🏠 ĐA DẠNG LỰA CHỌN DIỆN TÍCH:\n" + "\n".join(f"• {p}" for p in th["products"][:4]),
                "🩺 ĐẶC QUYỀN CHĂM SÓC TOÀN DIỆN:\n• Tích hợp nút bấm kết nối y tế khẩn cấp 24/7 và hệ sinh thái Sora Onsen Park, Nhà hàng thực dưỡng, Detox Lab ngay thềm nhà.\n• Lý tưởng vừa để nghỉ dưỡng chăm sóc cha mẹ, vừa khai thác cho thuê dài hạn gần BV Bạch Mai CS2 (2km) & Việt Đức CS2 (4km).",
            ],
            "hashtags": "#CanHoMauTheraHome #NoiThatChuanNhat #LynnTimesNamHaNoi #CanHoTriLieu #OnsenFuji",
        },
        "phoi_canh_thap_tang": {
            "topic_label": "Phối cảnh Phân khu Thấp tầng Premier Villas",
            "san_bds_titles": [
                "Phối cảnh Biệt thự khoáng nóng Premier Villas Lynn Times Nam Hà Nội – Sân vườn riêng, chuẩn Nhật 120-170m²",
                "Sống dưỡng lành tại Premier Villas (130 căn giới hạn): Biệt thự 2 tầng & Shoptel 3 tầng cạnh BV Bạch Mai CS2",
                "Cận cảnh kiến trúc Biệt thự Song lập & Shoptel Elite Shop – Lynn Times Onsen Retreat Nam Hà Nội",
            ],
            "headline": "PHỐI CẢNH PREMIER VILLAS – KHÔNG GIAN BIỆT LẬP DÀNH RIÊNG CHO CHỦ NHÂN TINH HOA TẠI LYNN TIMES NAM HÀ NỘI",
            "body_blocks": [
                "Giữa không gian xanh chiếm hơn 30% diện tích toàn khu, 130 căn biệt thự và shoptel phân khu Premier Villas (3,2ha) nổi bật với kiến trúc Nhật Bản tối giản, mộc mạc mà sang trọng.",
                "🏡 4 DÒNG SẢN PHẨM ĐẲNG CẤP:\n" + "\n".join(f"• {p}" for p in pv["products"]),
                "✨ GIÁ TRỊ KHÁC BIỆT:\n" + "\n".join(f"• {h}" for h in pv["highlights"]),
            ],
            "hashtags": "#PhoiCanhPremierVillas #BietThuKhoangNong #LynnTimesNamHaNoi #OnsenFuji #EliteShop",
        },
        "phoi_canh_cao_tang": {
            "topic_label": "Phối cảnh Phân khu Cao tầng Thera Home",
            "san_bds_titles": [
                "Phối cảnh Tổ hợp Căn hộ trị liệu Thera Home Nam Hà Nội – Biểu tượng sống khỏe tích hợp Sora Onsen Park",
                "Cận cảnh Thera Home Lynn Times Nam Hà Nội: 1.040 căn hộ trị liệu, 82 shoptel & Rooftop Sky Garden",
                "Thera Home Onsen Fuji – Căn hộ nghỉ dưỡng khoáng nóng có bác sĩ trực 24/7 phía Nam Thủ đô",
            ],
            "headline": "PHỐI CẢNH PHÂN KHU CAO TẦNG THERA HOME – BIỂU TƯỢNG SỐNG TRỊ LIỆU GIỮA TRUNG TÂM Y TẾ VÙNG THỦ ĐÔ",
            "body_blocks": [
                f"Nằm trên trục QL 21B lộ giới 73m, {th['name']} ({th['area']}) kiến tạo chuẩn sống trị liệu hiện đại với 1.040 căn hộ trị liệu, 82 căn shoptel khối đế và tổ hợp khoáng nóng Sora Onsen Park ngay dưới chân tòa nhà.",
                "🌟 ĐIỂM NHẤN KIẾN TRÚC & TIỆN ÍCH:\n" + "\n".join(f"• {a}" for a in th["amenities"][:4]),
                "📍 Cách BV Bạch Mai CS2 chỉ 2km, BV Việt Đức CS2 chỉ 4km và Trung tâm Hà Nội 50km — vừa trọn vẹn nghỉ dưỡng, vừa thuận tiện kết nối.",
            ],
            "hashtags": "#PhoiCanhTheraHome #LynnTimesNamHaNoi #CanHoKhoangNong #SoraOnsenPark #OnsenFuji",
        },
    }

    default_block = {
        "topic_label": "Phối cảnh Tổng quan Lynn Times Onsen Retreat Nam Hà Nội",
        "san_bds_titles": [
            "Tổng quan Lynn Times Onsen Retreat Nam Hà Nội (5,9ha) – Làng trị liệu khoáng nóng cạnh BV Bạch Mai CS2",
            "Ra mắt Dự án Lynn Times Nam Hà Nội – Hơn 1.200 Biệt thự, Shoptel & Căn hộ trị liệu chuẩn Nhật Onsen Fuji",
            "Lynn Times Onsen Retreat Nam Hà Nội: Quần thể BĐS trị liệu khoáng nóng & y tế 24/7 cửa ngõ phía Nam Thủ đô",
        ],
        "headline": "LYNN TIMES ONSEN RETREAT NAM HÀ NỘI – LÀNG TRỊ LIỆU GIỮA TRUNG TÂM Y TẾ VÙNG THỦ ĐÔ",
        "body_blocks": [
            f"Được phát triển bởi {kb['developer']}, {kb['project_name']} quy mô {kb['scale']['total_area']} (>30% cây xanh & cảnh quan) mang đến hơn 1.200 sản phẩm bất động sản trị liệu lấy cảm hứng từ tinh hoa Onsen Nhật Bản.",
            "🏘️ HAI PHÂN KHU CỘNG HƯỞNG:\n• Premier Villas (3,2ha – 130 căn thấp tầng): Biệt thự Song lập 120–170m², Liền kề 120m², Shoptel 90m².\n• Thera Home (2,7ha – cao tầng): 1.040 căn hộ trị liệu có chăm sóc y tế 24/7 & 82 căn shoptel khối đế.",
            "📍 VỊ TRÍ ĐẮT GIÁ:\n" + "\n".join(f"• {c}" for c in loc["connections"][:4]),
        ],
        "hashtags": "#LynnTimesOnsenRetreat #LynnTimesNamHaNoi #OnsenFuji #LangTriLieu #BatDongSanNamHaNoi",
    }

    tpl = topics_map.get(topic, default_block)

    website_article = (
        f"# {tpl['headline']}\n\n"
        + "\n\n".join(tpl["body_blocks"])
        + "\n\n---\n"
        + f"🏢 Đơn vị phát triển: {kb['developer']}\n"
        + f"📍 Vị trí dự án: {loc['address']}\n"
        + f"📌 Nguồn thông tin chính thức: {kb['source_brochure']}\n"
        + "📩 Đăng ký ngay để nhận trọn bộ mặt bằng, bảng giá & lịch tham quan dự án."
    )

    social_caption = (
        f"✨ {tpl['headline']}\n\n"
        + "\n\n".join(tpl["body_blocks"][:3])
        + "\n\n📩 Inbox hoặc để lại SĐT ngay hôm nay để nhận bảng hàng đẹp & chính sách ưu đãi đợt đầu!\n"
        + tpl["hashtags"]
    )

    return {
        "topic_key": topic,
        "topic_label": tpl["topic_label"],
        "image_count": len(images),
        "sample_images": [
            {"id": im["id"], "name": im["name"], "folder_path": im["folder_path"], "drive_url": im["drive_url"]}
            for im in images[:10]
        ],
        "all_image_ids": [im["id"] for im in images],
        "san_bds_titles": tpl["san_bds_titles"],
        "website_article": website_article,
        "social_caption": social_caption,
    }


def generate_image_posts(
    mat_bang_images: list[dict[str, Any]],
    phoi_canh_images: list[dict[str, Any]],
    kb: dict[str, Any],
) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for img in mat_bang_images + phoi_canh_images:
        grouped[classify_image_group(img)].append(img)

    posts = []
    for topic, imgs in sorted(grouped.items()):
        posts.append(_build_brochure_post_by_topic(topic, imgs, kb))
    return posts


# ---------------------------------------------------------------------------
# 2B. ROTATING FIRST-COMMENT GENERATOR (ANTI-SPAM, TOPIC-MATCHED, HOTLINE/ZALO)
# ---------------------------------------------------------------------------

def generate_first_comment(
    slot: str,
    context_key: str = "",
    rotation_seed: int = 0,
) -> str:
    """Generate a natural, non-repetitive first comment with Hotline & Zalo contact."""
    hl = CONTACT_HOTLINE_DISPLAY
    intl = CONTACT_HOTLINE_INTL
    zalo = CONTACT_ZALO_URL

    if slot == "short_video":
        templates = [
            (
                f"Anh/chị muốn nhận trọn bộ mặt bằng & bảng giá mới nhất của Lynn Times Onsen Retreat Nam Hà Nội "
                f"(cách BV Bạch Mai CS2 chỉ 2km)?\n"
                f"📞 Hotline / Zalo tư vấn trực tiếp: {hl} ({intl})\n"
                f"💬 Nhắn Zalo nhanh: {zalo}"
            ),
            (
                f"Anh/chị đang quan tâm phân khu Thấp tầng Premier Villas (120–170m²) hay Căn hộ trị liệu Thera Home (32–86m²)? "
                f"Comment hoặc nhắn trực tiếp để bên em gửi Brochure & quỹ căn đẹp nhất nhé!\n"
                f"📞 Hotline / Zalo: {hl} ({intl})\n"
                f"💬 Zalo: {zalo}"
            ),
            (
                f"Đăng ký nhận bảng hàng đợt đầu & lịch tham quan thực tế dự án Lynn Times Nam Hà Nội:\n"
                f"📞 Hotline / Zalo hỗ trợ 24/7: {hl} ({intl})\n"
                f"💬 Kết nối Zalo: {zalo}"
            ),
            (
                f"Làng trị liệu khoáng nóng Onsen chuẩn Nhật ngay mặt đường QL 21B (lộ giới 73m) – cách BV Bạch Mai CS2 2km, Việt Đức CS2 4km.\n"
                f"Anh/chị cần bảng tính dòng tiền & chính sách ưu đãi liên hệ trực tiếp:\n"
                f"📞 Hotline / Zalo: {hl} ({intl}) | {zalo}"
            ),
            (
                f"Mọi thông tin chi tiết về thiết kế, pháp lý và tiến độ Lynn Times Onsen Retreat Nam Hà Nội, anh/chị nhắn trực tiếp để được gửi tài liệu đầy đủ nhất ạ:\n"
                f"📞 Hotline / Zalo: {hl} ({intl})\n"
                f"💬 Zalo: {zalo}"
            ),
        ]
        return templates[rotation_seed % len(templates)]

    if slot == "normal_video":
        templates = [
            (
                f"📌 Để nhận trọn bộ Brochure chính thức, mặt bằng chi tiết & bảng giá mới nhất của Lynn Times Onsen Retreat Nam Hà Nội, anh/chị để lại bình luận hoặc liên hệ trực tiếp:\n"
                f"📞 Hotline / Zalo: {hl} ({intl})\n"
                f"💬 Nhắn Zalo nhanh: {zalo}"
            ),
            (
                f"Anh/chị đánh giá sao về tiềm năng khu vực cửa ngõ phía Nam Hà Nội cạnh BV Bạch Mai CS2 (2km) & Việt Đức CS2 (4km)?\n"
                f"Cần tư vấn chuyên sâu phân khu Premier Villas hoặc Căn hộ trị liệu Thera Home liên hệ ngay:\n"
                f"📞 Hotline / Zalo: {hl} ({intl})\n"
                f"💬 Zalo: {zalo}"
            ),
            (
                f"♨️ Quỹ căn đẹp nhất phân khu Thấp tầng (130 căn biệt thự/shoptel) & Cao tầng Thera Home (1.040 căn hộ trị liệu y tế 24/7) đang mở nhận thông tin.\n"
                f"📞 Hotline / Zalo tư vấn 1-1: {hl} ({intl})\n"
                f"💬 Zalo trực tiếp: {zalo}"
            ),
            (
                f"Anh/chị cần nhận bảng hàng cập nhật hôm nay, chính sách thanh toán và lịch hẹn xem thực tế dự án vui lòng liên hệ:\n"
                f"📞 Hotline / Zalo: {hl} ({intl})\n"
                f"💬 Zalo: {zalo}"
            ),
        ]
        return templates[rotation_seed % len(templates)]

    # image_album (tailored slightly by topic_key)
    low = context_key.lower()
    if "thap_tang" in low:
        hook = "Anh/chị muốn nhận mặt bằng chia lô chi tiết & bảng giá 130 căn Biệt thự – Shoptel Premier Villas (90–170m²)?"
    elif "cao_tang" in low or "can_ho_mau" in low:
        hook = "Anh/chị quan tâm căn hộ trị liệu Thera Home diện tích 32–38m² (Suite) hay 69–86m² (Premier / Premier+)?"
    elif "vi_tri" in low:
        hook = "Anh/chị muốn nhận file bản đồ quy hoạch & lịch hẹn tham quan thực tế trục QL 21B gần BV Bạch Mai CS2?"
    elif "tien_ich" in low:
        hook = "Anh/chị muốn nhận trọn bộ Brochure hệ tiện ích khoáng nóng Sora Onsen Park & dịch vụ Y tế 24/7?"
    else:
        hook = "Anh/chị cần bộ tài liệu Brochure PDF đầy đủ & bảng hàng đẹp nhất Lynn Times Onsen Retreat Nam Hà Nội?"

    endings = [
        f"Comment bên dưới hoặc nhắn trực tiếp để bên em gửi ngay ạ!\n📞 Hotline / Zalo: {hl} ({intl})\n💬 Zalo: {zalo}",
        f"Liên hệ ngay để được tư vấn 1-1 và nhận chính sách ưu đãi mới nhất:\n📞 Hotline / Zalo: {hl} ({intl})\n💬 Nhắn Zalo: {zalo}",
        f"Inbox Page hoặc kết nối Zalo để nhận mặt bằng nét gốc & bảng giá chi tiết:\n📞 Hotline / Zalo: {hl} ({intl}) | {zalo}",
    ]
    return f"{hook}\n{endings[rotation_seed % len(endings)]}"


# ---------------------------------------------------------------------------
# 2C. TIKTOK-SAFE CAPTION GENERATOR (NO EXTERNAL LINKS -> ZERO SHADOWBAN RISK)
# ---------------------------------------------------------------------------

def generate_tiktok_caption(
    slot: str,
    title: str = "",
    topic_key: str = "",
    rotation_seed: int = 0,
) -> str:
    """Build a TikTok-safe caption (directs to Bio / TikTok DM instead of raw Zalo/phone links)."""
    tags_short = "#LynnTimesNamHaNoi #OnsenFuji #BatDongSanNamHaNoi #KhoangNongOnsen #BatDongSanTriLieu #DauTuBDS"
    ctas = [
        "📩 Nhắn tin TikTok hoặc xem thông tin trên Bio để nhận trọn bộ Mặt bằng & Bảng giá nhé!",
        "💬 Bình luận hoặc bấm vào Bio để nhận Brochure PDF & quỹ căn đẹp nhất!",
        "👉 Quan tâm Premier Villas hay Căn hộ Thera Home? Nhắn tin trực tiếp hoặc xem Bio nhé!",
    ]
    cta = ctas[rotation_seed % len(ctas)]

    if slot == "short_video":
        hooks = [
            "Làng trị liệu khoáng nóng Onsen chuẩn Nhật ngay cửa ngõ Nam Hà Nội – cách BV Bạch Mai CS2 chỉ 2km!",
            "Sống khỏe mỗi ngày giữa hệ sinh thái khoáng nóng Sora Onsen Park & chăm sóc Y tế 24/7 tại Lynn Times Nam Hà Nội.",
            "Cơ hội an cư dưỡng lành & đầu tư đón đầu hạ tầng QL 21B (lộ giới 73m) phía Nam Thủ đô!",
            "Khám phá chuẩn sống trị liệu Thân – Tâm – Trí tại Lynn Times Onsen Retreat Nam Hà Nội (5,9ha).",
            "Chỉ 2km tới BV Bạch Mai CS2, 4km tới Việt Đức CS2 – Quần thể BĐS trị liệu hơn 1.200 sản phẩm từ Onsen Fuji.",
        ]
        return f"{hooks[rotation_seed % len(hooks)]}\n\n{cta}\n\n{tags_short}"

    if slot == "normal_video":
        clean_title = title.strip() or "Lynn Times Onsen Retreat Nam Hà Nội – Làng Trị Liệu Giữa Trung Tâm Y Tế Vùng Thủ Đô"
        return (
            f"✨ {clean_title}\n\n"
            f"• Quy mô 5,9ha (>30% mảng xanh chuẩn Nhật), mặt QL 21B lộ giới 73m\n"
            f"• 2km tới BV Bạch Mai CS2 | 4km tới BV Việt Đức CS2 | 50km tới Hà Nội\n"
            f"• Premier Villas (130 căn thấp tầng) & Thera Home (1.040 căn hộ trị liệu Y tế 24/7)\n\n"
            f"{cta}\n\n{tags_short}"
        )

    # image_album (TikTok Photo Carousel)
    low = topic_key.lower()
    if "thap_tang" in low:
        summary = "Phân khu Thấp tầng Premier Villas (3,2ha – 130 căn): Biệt thự Song lập 120–170m², Liền kề 120m², Shoptel 90m² (3 tầng)."
    elif "cao_tang" in low or "can_ho_mau" in low:
        summary = "Phân khu Cao tầng Thera Home: 1.040 căn hộ trị liệu (32–86m²) & 82 shoptel khối đế, tích hợp Sora Onsen Park & Y tế 24/7."
    elif "vi_tri" in low:
        summary = "Vị trí mặt QL 21B (lộ giới 73m), xã Liêm Hà, Ninh Bình – 2km BV Bạch Mai CS2, 4km Việt Đức CS2, kết nối 4 KCN lớn."
    elif "tien_ich" in low:
        summary = "Hệ sinh thái 3 trụ cột Y học – Tinh thần – Tự nhiên: Khoáng nóng 4 mùa, 5 phòng Sauna, Detox Lab & Health Care 24/7."
    else:
        summary = "Tổng quan Lynn Times Onsen Retreat Nam Hà Nội (5,9ha) – Làng trị liệu khoáng nóng giữa trung tâm y tế vùng Thủ đô."

    header = title.strip() or "Lynn Times Onsen Retreat Nam Hà Nội"
    return f"📸 {header}\n\n{summary}\n\n{cta}\n\n{tags_short}"


# ---------------------------------------------------------------------------
# 3. OPTIONAL LLM ENHANCEMENT (GEMINI / OPENAI) FOR FRESH VARIATIONS
# ---------------------------------------------------------------------------

def maybe_enhance_with_llm(prompt: str) -> str | None:
    """If GEMINI_API_KEY or OPENAI_API_KEY is set in env, request a fresh AI variation."""
    gemini_key = os.getenv("GEMINI_API_KEY")
    if gemini_key:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash:generateContent?key={gemini_key}"
        )
        resp = requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=45,
        )
        if resp.ok:
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]

    openai_key = os.getenv("OPENAI_API_KEY")
    if openai_key:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {openai_key}"},
            json={
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.7,
            },
            timeout=45,
        )
        if resp.ok:
            return resp.json()["choices"][0]["message"]["content"]

    return None
