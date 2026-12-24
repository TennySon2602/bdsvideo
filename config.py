"""Configuration for Lynn Times Onsen Retreat Nam Ha Noi Auto-Posting Pipeline."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
STATE_DIR = BASE_DIR / "state"
OUTPUT_DIR = BASE_DIR / "output"
DOWNLOAD_DIR = BASE_DIR / "downloads"

for _d in (DATA_DIR, STATE_DIR, OUTPUT_DIR, DOWNLOAD_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DRIVE_FOLDERS = {
    "video_tvc": {
        "id": "1-4FIj21BFSvNCIKVAwiW268KBo7TcnIY",
        "label": "Video - TVC",
    },
    "mat_bang": {
        "id": "16E3XMk_lccO-Fx2uV0o8awBlc2UvIbgS",
        "label": "3. Mặt bằng",
    },
    "phoi_canh": {
        "id": "1XqyJSzm7QYlYoCt7SafnSe4bPPE0z-eQ",
        "label": "2. Phối cảnh dự án",
    },
    "brochure_view": {
        "id": "11Y1CUNAs-_cqIgcC4F9TRZA0ln6DKkuP",
        "label": "_view",
    },
}

# Folder keywords that classify videos as short-form vertical videos
SHORT_VIDEO_FOLDER_KEYWORDS = (
    "short video",
    "reel qc",
    "reel",
    "tiktok",
)

# Allowed MIME types / extensions (automatically skips .psd, .ai, .7z, .pdf, .m4a, etc.)
VIDEO_MIME_PREFIX = "video/"
VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm"}

IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

# Short video anti-duplication rule:
# A short video cannot repeat within the last N uploaded shorts.
# Once N other short videos have been uploaded, it becomes eligible again.
SHORT_DEDUP_WINDOW = 10

# Hotline filter mode for short videos: "all" | "no_hotline" | "with_hotline"
DEFAULT_HOTLINE_MODE = "no_hotline"

# Strict alternating posting order: Video thường -> Short -> Ảnh
ROTATION_ORDER = ("normal_video", "short_video", "image_album")
TIKTOK_ROTATION_ORDER = ("short_video", "image_album", "normal_video")

# Anti-spam safety guardrails
MIN_POST_INTERVAL_HOURS = 4.0
TIKTOK_MIN_POST_INTERVAL_HOURS = 6.0

# State file paths
CATALOG_PATH = DATA_DIR / "drive_catalog.json"
KNOWLEDGE_BASE_PATH = DATA_DIR / "knowledge_base.json"
HISTORY_PATH = STATE_DIR / "upload_history.json"
TIKTOK_HISTORY_PATH = STATE_DIR / "tiktok_history.json"

# First Comment settings (waits naturally after publishing before dropping 1 rotating comment)
ENABLE_FIRST_COMMENT = True
FIRST_COMMENT_DELAY_MIN_S = 45
FIRST_COMMENT_DELAY_MAX_S = 90

# Contact info shown in rotating first comments
CONTACT_HOTLINE_DISPLAY = "0912 216 201"
CONTACT_HOTLINE_INTL = "+84 91 221 62 01"
CONTACT_ZALO_URL = "https://zalo.me/0912216201"

# Max image size (MB) before auto-compression for web/social uploads
MAX_IMAGE_UPLOAD_MB = 6.0
MAX_IMAGE_DIMENSION = 2048
