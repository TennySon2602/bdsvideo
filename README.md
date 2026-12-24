# Lynn Times Onsen Retreat Nam Hà Nội — Auto-Posting Pipeline

Pipeline tự động quản lý, sinh nội dung chuẩn BĐS và điều phối đăng tải video & hình ảnh trực tiếp từ Google Drive cho dự án **Lynn Times Onsen Retreat Nam Hà Nội** (Onsen Fuji).

## 1. Nguồn dữ liệu Google Drive đã kết nối
- **Video - TVC** (`1-4FIj21BFSvNCIKVAwiW268KBo7TcnIY`): tự động tách **Short Video** (`Short video/`, `Reel QC OOH...`) và **Video bình thường** (`Bản tin VTV`, `Giới thiệu dự án`, `Bảo chứng năng lực vận hành`, `Tiến độ`, `Vị trí`, `Thị trường`, `Căn hộ mẫu`, `Sự kiện`, `Video OFG`).
- **3. Mặt bằng** (`16E3XMk_lccO-Fx2uV0o8awBlc2UvIbgS`): Cao tầng, Thấp tầng, Tiện ích, Map.
- **2. Phối cảnh dự án** (`1XqyJSzm7QYlYoCt7SafnSe4bPPE0z-eQ`): Cao tầng, Thấp tầng, Ảnh căn hộ mẫu, 3 ảnh phối cảnh, PC động...
- **`_view`** (`11Y1CUNAs-_cqIgcC4F9TRZA0ln6DKkuP`): Brochure chính thức `Brochure Nam Ha Noi _ 260804.pdf` đã trích xuất thành Knowledge Base (`data/knowledge_base.json`).

> Pipeline tự động bỏ qua các file thiết kế/nén không phù hợp để đăng web (`.psd`, `.ai`, `.7z`, `.pdf`, `.m4a`).

## 2. Luật vận hành chính
1. **Short Video (Upload thẳng + Chống trùng 10 video):**
   - Giữ nguyên video gốc (không render lại).
   - Kiểm tra lịch sử trong `state/upload_history.json`: nếu video chuẩn bị đăng trùng **ID** hoặc trùng **kịch bản** (kể cả bản có/không hotline của cùng 1 video) với **10 video short gần nhất**, hệ thống tự động đổi sang video khác.
   - Sau khi đã đăng đủ **10 video khác**, video cũ tự động hợp lệ trở lại và có thể đăng lại mà không bị tính trùng lặp.
   - Hỗ trợ lọc theo chế độ `--hotline all | no_hotline | with_hotline`.
2. **Video bình thường (Quảng bá – Giới thiệu):**
   - Tự động gắn tiêu đề dài vừa đủ (~85–115 ký tự) phù hợp từng nhóm video (Bản tin VTV, TVC, Tiến độ, Vị trí, Thị trường, Năng lực CĐT...) kèm mô tả chi tiết dựa trên Brochure.
3. **Hình ảnh (Mặt bằng & Phối cảnh):**
   - Tự động gom theo phân khu/chủ đề và sinh **3 tiêu đề chuẩn sàn BĐS**, **bài viết SEO cho website**, và **caption MXH** dựa 100% vào dữ liệu thực tế trích xuất từ Brochure `_view`.

## 3. Cách chạy nhanh (Facebook Page: `Onsen Fuji - Bất Động Sản Nghỉ Dưỡng & Đô Thị Cao Cấp`)

```powershell
# Kiểm tra kết nối Fanpage BĐS (chỉ đọc, không đăng)
.\.venv\Scripts\python.exe pipeline.py --mode fb-check

# 1. Đăng 1 Short Video (KHÔNG hotline) thẳng lên Facebook Reels — tự kiểm tra chống trùng 10 video gần nhất
.\.venv\Scripts\python.exe pipeline.py --mode fb-short

# 2. Đăng 1 Video bình thường lên Fanpage kèm tiêu đề quảng bá + mô tả
.\.venv\Scripts\python.exe pipeline.py --mode fb-normal

# 3. Đăng 1 bài viết Album Ảnh (Mặt bằng / Phối cảnh) kèm nội dung tự tạo từ Brochure _view
.\.venv\Scripts\python.exe pipeline.py --mode fb-images --max-photos 5

# Quét lại kho Google Drive khi có video/ảnh mới
.\.venv\Scripts\python.exe pipeline.py --mode scan

# Chạy dry-run xem trước toàn bộ nội dung mà không đăng
.\.venv\Scripts\python.exe pipeline.py --mode dry-run
```

## 4. Tự động đăng TikTok (Zernio / Upload-Post)

Pipeline đã hỗ trợ sẵn workflow độc lập `.github/workflows/tiktok_auto_poster.yml` (lịch chống spam: **11:30** & **20:30** VN, cách nhau 9 giờ, tự luân phiên **Short Video không hotline → Album Ảnh Photo Mode → Video thường**, trạng thái riêng tại `state/tiktok_history.json`):

```powershell
# Kiểm tra kết nối TikTok
.\.venv\Scripts\python.exe pipeline.py --mode tt-check

# Chạy 1 lượt tự động luân phiên TikTok
.\.venv\Scripts\python.exe pipeline.py --mode tt-auto --force
```

Chỉ cần thêm secret `ZERNIO_API_KEY` (từ https://zernio.com — có gói miễn phí) vào GitHub Secrets của repo `TennySon2602/bdsvideo`.

## 5. Đăng bài vào Hội Nhóm BĐS Facebook (An toàn 100% — Group Content Kit)

Vì Meta đã ngừng hỗ trợ `publish_to_groups` từ 2024, pipeline trang bị **Bảng điều khiển 1-Click cho Hội nhóm** (`group_content_kit.py`) giúp sinh nội dung biến thể khác nhau cho từng nhóm BĐS, tự ẩn SĐT ở nhóm cấm SĐT, tự tải & chia bộ ảnh nén riêng từng nhóm và đếm giờ giãn cách chống spam:

- **Cách mở nhanh trên Windows:** Nhấp đúp file **`mo_bang_dang_nhom.bat`** (tự mở trình duyệt tại `http://127.0.0.1:8765`).
- Hoặc chạy bằng lệnh:
```powershell
.\.venv\Scripts\python.exe group_content_kit.py --mode serve
```
- File lưu danh sách nhóm BĐS của bạn: `data/facebook_groups.json` (có thể thêm/sửa trực tiếp trên giao diện web).

## 6. Tùy chọn làm mới câu chữ bằng AI (không bắt buộc)
Thiết lập biến môi trường `GEMINI_API_KEY` hoặc `OPENAI_API_KEY` nếu muốn sinh thêm biến thể mới cho mỗi lần chạy (vẫn neo chặt vào dữ liệu chuẩn trong `data/knowledge_base.json`).
