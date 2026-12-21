"""Đọc cấu hình từ backend/.env và biến môi trường."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

# Bản cài bằng npm (lệnh rsbook): MỌI dữ liệu của người dùng (key, sổ tay, bộ cài thêm) nằm trong một thư mục riêng
# (mặc định ~/.researchbook), không bao giờ trong thư mục chương trình - npm xoá thư mục đó mỗi lần cập nhật.
# Chạy bằng start.bat (thư mục mã nguồn): không đặt biến này, dữ liệu ở backend/.env, data/, backend/.models.
_home_raw = os.getenv("RESEARCHBOOK_HOME", "").strip()
HOME_DIR: Path | None = Path(_home_raw).expanduser().resolve() if _home_raw else None
# Model của bộ đọc hiểu chạy trên máy (cài thêm ở Cài đặt → Bộ cài).
MODELS_DIR = HOME_DIR / "models" if HOME_DIR else BACKEND_DIR / ".models"

def _env_file() -> Path:
    raw = os.getenv("ENV_FILE", "").strip()  # đổi được (test dùng file tạm, không đụng .env thật)
    if not raw:
        return HOME_DIR / ".env" if HOME_DIR else BACKEND_DIR / ".env"
    path = Path(raw).expanduser()
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()


ENV_FILE = _env_file()

# Biến đã có TRƯỚC khi đọc .env = đặt bằng biến môi trường của Windows/shell. Giống python-dotenv,
# chúng được ưu tiên hơn .env. Ghi danh sách vào một biến riêng để tiến trình con (uvicorn
# --reload) - vốn thừa hưởng cả giá trị đọc từ .env của tiến trình cha - vẫn phân biệt đúng.
_PRE_MARK = "RESEARCHBOOK_PREEXISTING_ENV"
if _PRE_MARK in os.environ:
    _PREEXISTING = frozenset(n for n in os.environ[_PRE_MARK].split(",") if n)
else:
    _PREEXISTING = frozenset(os.environ)
    os.environ[_PRE_MARK] = ",".join(sorted(_PREEXISTING))
# Biến hệ thống CÓ giá trị: trang Cài đặt không sửa được (giao diện báo rõ).
SYSTEM_ENV_NAMES = frozenset(n for n in _PREEXISTING if os.environ.get(n, "").strip())

# .env quyết định mọi biến còn lại (đọc lại cả ở tiến trình con, nên key lưu từ trang Cài đặt
# vẫn đúng sau khi tiến trình con khởi động lại).
for _name, _value in dotenv_values(ENV_FILE).items():
    if _value is not None and _name not in _PREEXISTING:
        os.environ[_name] = _value

MB = 1024 * 1024


def _int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    return max(minimum, value)


@dataclass
class Settings:
    host: str
    port: int
    data_dir: Path
    max_upload_mb: int          # dung lượng tối đa mỗi file tải lên
    max_files_per_upload: int   # số file tối đa mỗi lần tải
    ingest_workers: int         # số nguồn được xử lý song song
    max_source_chars: int       # độ dài văn bản tối đa của một nguồn
    url_timeout: int            # giây, khi tải trang web
    url_max_mb: int             # dung lượng tối đa của trang web tải về
    retrieval_top_k: int        # số đoạn lấy ra khi truy xuất
    full_context_max_tokens: int  # trần token cho chế độ "gửi toàn bộ nguồn"
    models_file: Path           # danh sách model (models.json)
    ai_timeout: int             # giây chờ tối đa giữa hai lần nhận dữ liệu từ AI
    chat_history_turns: int     # số lượt hỏi-đáp gần nhất gửi kèm để hiểu câu hỏi tiếp nối
    # --- ngân sách (USD, 0 = không giới hạn) ---
    budget_daily_usd: float = 0.0
    budget_monthly_usd: float = 0.0
    budget_action: str = "block"    # block = chặn khi vượt | warn = chỉ cảnh báo
    # --- tiết kiệm chi phí ---
    prompt_cache: bool = True       # đánh dấu cache phần nguồn (Anthropic, OpenAI GPT-5.6+)
    exact_count_min_tokens: int = 20_000  # từ mức này, tự đếm token chính xác bằng API của hãng
    # --- tìm kiếm theo ý nghĩa (embedding qua API) ---
    embedding_provider: str = "auto"  # auto | local | gemini | openai | off
    embedding_model: str = ""         # để trống = mặc định của hãng
    # --- đọc chữ bằng AI (PDF scan, ảnh) ---
    ocr: str = "auto"               # auto | off
    ocr_max_pages: int = 100
    max_image_mb: int = 10
    max_media_mb: int = 300

    @property
    def db_path(self) -> Path:
        return self.data_dir / "researchbook.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * MB


def load_settings() -> Settings:
    data_dir_raw = os.getenv("DATA_DIR", "").strip()
    data_dir = Path(data_dir_raw).expanduser() if data_dir_raw else (HOME_DIR or ROOT_DIR) / "data"
    if not data_dir.is_absolute():
        data_dir = (ROOT_DIR / data_dir).resolve()
    return Settings(
        host=os.getenv("HOST", "").strip() or "127.0.0.1",
        port=_int("PORT", 8000),
        data_dir=data_dir,
        max_upload_mb=_int("MAX_UPLOAD_MB", 50),
        max_files_per_upload=_int("MAX_FILES_PER_UPLOAD", 10),
        ingest_workers=_int("INGEST_WORKERS", 2),
        max_source_chars=_int("MAX_SOURCE_CHARS", 3_000_000),
        url_timeout=_int("URL_TIMEOUT", 20),
        url_max_mb=_int("URL_MAX_MB", 15),
        retrieval_top_k=_int("RETRIEVAL_TOP_K", 8),
        full_context_max_tokens=_int("FULL_CONTEXT_MAX_TOKENS", 100_000, minimum=0),
        models_file=_path("MODELS_FILE", BACKEND_DIR / "models.json"),
        ai_timeout=_int("AI_TIMEOUT", 300, minimum=10),
        chat_history_turns=_int("CHAT_HISTORY_TURNS", 3, minimum=0),
        budget_daily_usd=_float("BUDGET_DAILY_USD", 0.0),
        budget_monthly_usd=_float("BUDGET_MONTHLY_USD", 0.0),
        budget_action=_choice("BUDGET_ACTION", ("block", "warn"), "block"),
        prompt_cache=_choice("PROMPT_CACHE", ("1", "0", "on", "off", "true", "false"), "1")
        in ("1", "on", "true"),
        exact_count_min_tokens=_int("EXACT_COUNT_MIN_TOKENS", 20_000, minimum=0),
        embedding_provider=_choice("EMBEDDING_PROVIDER", ("auto", "local", "gemini", "openai", "off"), "auto"),
        embedding_model=os.getenv("EMBEDDING_MODEL", "").strip(),
        ocr=_choice("OCR", ("auto", "off"), "auto"),
        ocr_max_pages=_int("OCR_MAX_PAGES", 100),
        max_image_mb=_int("MAX_IMAGE_MB", 10),
        max_media_mb=_int("MAX_MEDIA_MB", 300),
    )

def _float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip().replace(",", ".")
    try:
        return max(0.0, float(raw)) if raw else default
    except ValueError:
        return default

def _choice(name: str, allowed: tuple[str, ...], default: str) -> str:
    raw = os.getenv(name, "").strip().lower()
    return raw if raw in allowed else default


def _path(name: str, default: Path) -> Path:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    path = Path(raw).expanduser()
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()


settings = load_settings()
