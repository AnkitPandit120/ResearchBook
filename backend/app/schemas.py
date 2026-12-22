"""Pydantic model cho request/response."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .i18n import fmt_num, tr


_num = fmt_num  # số có dấu tách hàng nghìn theo ngôn ngữ

def _clean_title(v: str) -> str:
    v = " ".join(v.split())  # gộp khoảng trắng, bỏ xuống dòng
    if not v:
        raise ValueError(tr("Tiêu đề không được để trống"))
    return v


def _clean_description(v: str | None) -> str | None:
    """Mô tả notebook: bỏ khoảng trắng thừa ở đầu/cuối; rỗng = không có mô tả."""
    if v is None:
        return None
    v = v.replace("\r\n", "\n").strip()
    return v or None


def _check_password(v: str | None) -> str | None:
    if v is None or v == "":
        return None
    if not v.strip():
        raise ValueError(tr("Mật khẩu không được chỉ toàn khoảng trắng"))
    if len(v) < 4:
        raise ValueError(tr("Mật khẩu cần ít nhất 4 ký tự"))
    return v


class NotebookCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # i18n-ignore: tên mặc định lưu trong DB (services/autotitle.py so khớp nguyên văn)
    title: str = Field(default="Notebook chưa đặt tên", max_length=200)
    emoji: str | None = Field(default=None, max_length=16)
    description: str | None = Field(default=None, max_length=2000)
    # Không bắt buộc. Có mật khẩu: notebook khoá lại mỗi lần rời đi, mở phải nhập đúng mật khẩu.
    password: str | None = Field(default=None, max_length=128)

    _v_title = field_validator("title")(_clean_title)
    _v_description = field_validator("description")(_clean_description)
    _v_password = field_validator("password")(_check_password)


class NotebookUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    emoji: str | None = Field(default=None, max_length=16)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def _v_title(cls, v: str | None) -> str | None:
        return None if v is None else _clean_title(v)

    _v_description = field_validator("description")(_clean_description)


class Notebook(BaseModel):
    id: str
    title: str
    emoji: str | None
    description: str | None = None   # ẩn (None) khi notebook đang khoá
    has_password: bool = False
    pinned: bool = False              # đã ghim: đứng đầu danh sách
    locked: bool = False              # có mật khẩu và request chưa kèm vé mở khoá hợp lệ
    source_count: int = 0             # 0 khi notebook đang khoá (không lộ nội dung)
    # Ngôn ngữ trả lời (menu Tuỳ chỉnh): auto = theo câu hỏi (Việt / Anh / Pháp / Trung / Tây Ban Nha / Đức)
    # | vi | en | fr | zh | es | de.
    answer_lang: str = "auto"
    created_at: str
    updated_at: str


class NotebookPin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pinned: bool

class NotebookAnswerLang(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_lang: str = Field(pattern="^(auto|vi|en|fr|zh|es|de)$")


class NotebookCreated(Notebook):
    unlock_token: str | None = None  # có mật khẩu: vé mở khoá cho người vừa tạo


class NotebookPasswordResult(BaseModel):
    has_password: bool
    unlock_token: str | None = None


class NotebookUnlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(max_length=128)


class NotebookUnlockResult(BaseModel):
    token: str


class NotebookPasswordUpdate(BaseModel):
    """Đặt / đổi / gỡ mật khẩu. Đã có mật khẩu thì phải nhập đúng mật khẩu hiện tại.
    new_password rỗng / null = gỡ mật khẩu (notebook không khoá nữa)."""

    model_config = ConfigDict(extra="forbid")

    current_password: str | None = Field(default=None, max_length=128)
    new_password: str | None = Field(default=None, max_length=128)

    _v_new = field_validator("new_password")(_check_password)


class Health(BaseModel):
    status: str
    version: str
    schema_version: int
    database: str
    restart_needed: bool = False  # mã nguồn trên đĩa mới hơn bản đang chạy -> cần chạy lại start.bat


class SystemStatus(BaseModel):
    """Phiên bản + trạng thái cập nhật (góc dưới bên trái giao diện)."""

    version: str
    instance: str                   # đổi mỗi lần máy chủ khởi động (giao diện chờ bản mới chạy)
    started_at: float
    mode: str                       # start | dev | manual | npm (cài bằng npm, lệnh rsbook)
    managed: bool                   # chạy bằng start.bat / dev.bat / rsbook (tắt hẳn / khởi động lại được)
    can_restart: bool
    busy: str | None = None         # đang tắt / khởi động lại
    update_available: bool
    reasons: list[str]
    update_kind: str = "restart"    # restart: chạy lại mã đã có trên máy | npm: tải bản mới từ npm
    latest_version: str | None = None  # bản mới nhất trên npm (bản cài bằng npm)


class AddonStatus(BaseModel):
    """Một mục ở Cài đặt → Bộ cài."""

    id: str
    title: str
    summary: str
    download_mb: int                # ước tính dung lượng tải về
    disk_mb: int                    # ước tính dung lượng chiếm trên máy
    installed: bool
    size_mb: int | None = None      # đã cài: dung lượng thực đang chiếm
    download_kb: int | None = None  # bộ rất nhẹ (bộ logo): hiện theo KB thay cho MB
    disk_kb: int | None = None      # chưa cài: ước tính; đã cài: dung lượng thực
    pending_removal: bool = False   # đang được dùng: gỡ khi khởi động lại
    busy: str | None = None         # install | uninstall (đang chạy)
    step: str | None = None
    progress: float | None = None   # 0..1 khi biết
    error: str | None = None
    switch_from: str | None = None  # đang cài bộ thay thế này (cài bộ này = chuyển sang, bộ kia được gỡ)
    hint: str | None = None         # gợi ý theo tài liệu của người dùng (vd. có tài liệu tiếng Nhật)
    kind: str = "embed"             # embed: bộ đọc hiểu | rerank: bộ xếp hạng lại | look: giao diện (bộ logo)
    group: str | None = None        # các mục chung một thẻ, chọn một (E5 Small: Cơ bản / Nâng cao)
    group_title: str | None = None
    group_summary: str | None = None
    option: str | None = None       # tên ngắn của mục trong thẻ chung ("Cơ bản")
    used_by: list[str] = []         # tên các sổ tay đang dùng bộ này (hỏi lại trước khi gỡ)
    rerank_on: bool = False         # đang là bộ xếp hạng lại được bật


class AddonAction(BaseModel):
    message: str
    addon: AddonStatus


class SystemAction(BaseModel):
    action: str                     # shutdown | restart | update
    message: str
    instance: str

# ------------------------------------------------------------------ có gì mới / hướng dẫn lần đầu

class ReleaseNote(BaseModel):
    version: str
    title: str
    items: list[str]
    read: bool
    current: bool                   # bản đang chạy

class WhatsNew(BaseModel):
    entries: list[ReleaseNote]
    unread: int
    hidden: int                     # số thông báo đã xoá (khôi phục được)
    auto_open: bool                 # còn thông báo chưa đọc và bản này chưa tự mở lần nào

class WhatsNewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    versions: list[str] | None = Field(default=None, max_length=200)   # None = tất cả

class Onboarding(BaseModel):
    show: bool                      # chưa hãng AI nào dùng được và chưa xong / bỏ qua hướng dẫn
    done: bool


# ------------------------------------------------------------------ nguồn


class Source(BaseModel):
    id: str
    notebook_id: str
    type: str
    title: str
    status: str             # pending | processing | ready | error
    enabled: bool
    error: str | None
    original_name: str | None
    url: str | None
    size_bytes: int | None
    page_count: int | None
    char_count: int | None
    token_estimate: int | None
    ocr_model: str | None = None   # model AI đã đọc chữ (PDF scan / ảnh)
    chunk_count: int = 0
    has_file: bool = False         # còn giữ file gốc trong data/uploads (False: đã bỏ để tiết kiệm dung lượng)
    created_at: str
    updated_at: str


class StorageCategory(BaseModel):
    key: str                # originals | content | vectors | models | audio | backups | temp | other
    label: str
    bytes: int
    hint: str


class StorageNotebook(BaseModel):
    notebook_id: str
    title: str
    emoji: str | None = None
    files: int
    original_bytes: int
    freeable_count: int
    freeable_bytes: int
    data_bytes: int         # chữ + các đoạn trong database (ước tính theo độ dài dữ liệu)
    vectors_bytes: int
    audio_bytes: int
    total_bytes: int


class StorageDatabase(BaseModel):
    file_bytes: int
    free_bytes: int         # chỗ trống (VACUUM lấy lại được)
    vectors_bytes: int
    text_bytes: int         # chữ đã trích của các nguồn
    chunks_bytes: int       # các đoạn (bản hiển thị + bản bỏ dấu để tìm)
    content_bytes: int      # = file - chỗ trống - vector


class StorageModelItem(BaseModel):
    id: str                 # mã mục ở Cài đặt → Bộ cài
    label: str
    bytes: int


class StorageModels(BaseModel):
    models_bytes: int
    libraries_bytes: int
    items: list[StorageModelItem] = []   # dung lượng từng bộ chạy trên máy đã cài


class StorageDisk(BaseModel):
    total_bytes: int
    free_bytes: int


class StorageCleanupItem(BaseModel):
    key: str                # temp | database | unused_vectors | originals | old_backups
    label: str
    description: str
    bytes: int              # ước tính lấy lại được
    count: int
    recommended: bool       # chọn sẵn (không mất gì)


class StorageVectorCompaction(BaseModel):
    compact: bool           # đang bật "Nén dữ liệu đọc hiểu" (float16)
    half_bytes: int
    full_bytes: int
    saving_if_on: int       # bật thì bớt chừng này
    cost_if_off: int        # tắt thì database to thêm chừng này


class StorageInfo(BaseModel):
    """Cài đặt → Lưu trữ: toàn cảnh dung lượng, phân tích, các mục dọn dẹp."""

    total_bytes: int
    vector_compaction: StorageVectorCompaction
    categories: list[StorageCategory]
    disk: StorageDisk
    data_dir: str
    keep_originals: bool
    database: StorageDatabase
    models: StorageModels
    notebooks: list[StorageNotebook]
    embeddings: list[EmbeddingStorageItem]
    cleanup: list[StorageCleanupItem]


class StorageCleanupRequest(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=10)


class StorageCleanupResultItem(BaseModel):
    key: str
    freed_bytes: int
    error: str | None = None


class StorageCleanupResult(BaseModel):
    freed_bytes: int
    results: list[StorageCleanupResultItem]


class StorageSettingsUpdate(BaseModel):
    keep_originals: bool | None = None
    compact_vectors: bool | None = None


class StorageFreeRequest(BaseModel):
    notebook_id: str | None = None   # None = mọi notebook


class StorageFreeResult(BaseModel):
    freed_count: int
    freed_bytes: int


class UploadResult(BaseModel):
    """Kết quả tải nhiều file: file hợp lệ được tạo nguồn, file lỗi báo riêng."""

    created: list[Source]
    rejected: list[dict]    # [{filename, error}]


class TextSourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    text: str

    @field_validator("text")
    @classmethod
    def _v_text(cls, v: str) -> str:
        if not v.strip():
            raise ValueError(tr("Nội dung văn bản không được để trống"))
        return v

    @field_validator("title")
    @classmethod
    def _v_title(cls, v: str | None) -> str | None:
        v = " ".join(v.split()) if v else None
        return v or None


class UrlSourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(max_length=2048)


class SourceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    enabled: bool | None = None

    @field_validator("title")
    @classmethod
    def _v_title(cls, v: str | None) -> str | None:
        return None if v is None else _clean_title(v)


class SourceFolder(BaseModel):
    id: str
    name: str
    position: int
    source_ids: list[str]


class FolderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)


class FolderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    position: int | None = Field(default=None, ge=0, le=10_000)


class SourceFoldersUpdate(BaseModel):
    """Đặt lại toàn bộ thư mục của MỘT nguồn (menu "Chuyển đến" có tick, hoặc kéo thả)."""

    model_config = ConfigDict(extra="forbid")

    folder_ids: list[str] = Field(max_length=200)


class SourcesEnabledUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    source_ids: list[str] | None = None   # None = tất cả nguồn trong notebook


class ChunkOut(BaseModel):
    id: int
    position: int
    char_start: int
    char_end: int
    page: int | None
    page_end: int | None
    heading: str | None
    token_estimate: int | None
    page_label: str | None = None   # số trang gốc, vd. "iv" hoặc "12–13"


class PageStart(BaseModel):
    offset: int          # vị trí ký tự bắt đầu trang trong text
    page: int            # số thứ tự trang (1, 2, 3...)
    label: str           # số trang gốc in trên tài liệu (vd. "iv", "12")


class SourceContent(BaseModel):
    source: Source
    text: str
    chunks: list[ChunkOut]
    pages: list[PageStart] = []


class ChunkDetail(ChunkOut):
    source_id: str
    notebook_id: str
    content: str


# ------------------------------------------------------------------ truy xuất


class RetrieveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(max_length=4000)
    mode: str = Field(default="auto", pattern="^(auto|full|search)$")
    top_k: int | None = Field(default=None, ge=1, le=50)
    context_window: int | None = Field(default=None, ge=1000)
    source_ids: list[str] | None = None
    local_only: bool = False


class RetrievedChunkOut(BaseModel):
    chunk_id: int
    source_id: str
    source_title: str
    source_type: str
    position: int
    content: str
    char_start: int
    char_end: int
    page: int | None
    page_end: int | None
    heading: str | None
    token_estimate: int
    score: float
    scores: dict[str, float]


class GlobalSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(max_length=4000)
    top_k: int = Field(default=30, ge=1, le=100)

    @field_validator("query")
    @classmethod
    def _v_query(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError(tr("Hãy nhập nội dung cần tìm"))
        return v


class GlobalSearchHit(BaseModel):
    notebook_id: str
    notebook_title: str
    notebook_emoji: str | None
    chunk_id: int
    source_id: str
    source_title: str
    source_type: str
    source_url: str | None = None
    page: int | None
    page_end: int | None
    page_label: str | None
    heading: str | None
    content: str
    score: float


class GlobalSearchResponse(BaseModel):
    query: str
    notebooks_searched: int
    locked_skipped: int
    retrievers: list[str]
    results: list[GlobalSearchHit]


class RetrieveResponse(BaseModel):
    mode: str
    reason: str
    query: str
    source_count: int
    total_source_tokens: int
    used_tokens: int
    full_budget_tokens: int
    retrievers: list[str]
    chunks: list[RetrievedChunkOut]


# ------------------------------------------------------------------ chat / model


LEVEL_PATTERN = "^(off|low|medium|high)$"


class ChatRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(max_length=8000)
    # id trong models.json; None = mặc định của notebook (hoặc của models.json)
    model: str | None = Field(default=None, max_length=200)
    reasoning_level: str | None = Field(default=None, pattern=LEVEL_PATTERN)
    retrieval_mode: str = Field(default="auto", pattern="^(auto|full|search)$")
    # Gửi lại câu hỏi đã có (nút "Thử lại bằng model khác") thay vì tạo câu hỏi mới.
    retry_of: str | None = Field(default=None, max_length=64)
    session_id: str | None = Field(default=None, max_length=64)

    @field_validator("question")
    @classmethod
    def _v_question(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError(tr("Câu hỏi không được để trống"))
        return v


class AskRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(max_length=4000)
    model: str | None = Field(default=None, max_length=200)
    reasoning_level: str | None = Field(default=None, pattern=LEVEL_PATTERN)

    @field_validator("question")
    @classmethod
    def _v_question(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError(tr("Câu hỏi không được để trống"))
        return v


class MessageOut(BaseModel):
    id: str
    notebook_id: str
    role: str
    content: str
    citations: list[dict] | None
    model_id: str | None
    model_label: str | None = None
    reasoning_level: str | None
    thinking: str | None = None          # tóm tắt suy luận (chỉ để xem lại)
    suggestions: list[str] | None = None  # 3 câu hỏi gợi ý
    note_id: str | None = None           # ghi chú đã lưu từ câu trả lời này (nếu có)
    reply_to: str | None = None
    session_id: str | None = None
    status: str
    usage: dict | None
    created_at: str


class ChatSessionOut(BaseModel):
    id: str
    notebook_id: str
    title: str | None
    message_count: int
    created_at: str
    updated_at: str


class ChatSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)


class ChatSessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def _v_title(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError(tr("Tên cuộc trò chuyện không được để trống"))
        return v


class ModelOut(BaseModel):
    id: str
    provider: str
    provider_label: str
    model: str
    label: str
    context_window: int | None
    max_output_tokens: int | None
    supports_reasoning: bool
    reasoning_levels: list[str]
    default_reasoning: str | None
    streaming: bool
    price_note: str | None
    price: dict | None = None   # {"input", "output", "cached_input"?, ...} USD / 1 triệu token
    cheap: bool
    vision: bool = False        # đọc được ảnh/PDF scan (OCR)
    exact_count: bool = False   # hãng có API đếm token chính xác
    custom: bool = False        # model tuỳ chỉnh (thêm trong trang Cài đặt)
    unchecked: bool = False     # thêm khi chưa có key: chưa kiểm tra tên với hãng
    provider_kind: str | None = None  # nhà cung cấp tuỳ chỉnh: "anthropic" | "openai" (để hiện logo)


class ProviderOut(BaseModel):
    id: str
    label: str
    available: bool
    key_env: str


class ModelsResponse(BaseModel):
    default_model: str | None
    studio_default_model: str | None
    models: list[ModelOut]
    providers: list[ProviderOut]
    errors: list[str]


class RemoteModel(BaseModel):
    model: str
    label: str
    context_window: int | None = None
    max_output_tokens: int | None = None
    supports_reasoning: bool | None = None
    in_registry: bool = False


class RemoteModelsResponse(BaseModel):
    provider: str
    ok: bool
    error: str | None = None
    models: list[RemoteModel]


class IndexStatus(BaseModel):
    """Tiến độ mã hoá (nhúng vector) các đoạn của notebook để tìm theo ý nghĩa."""

    enabled: bool
    provider: str | None = None      # local | gemini | openai
    label: str | None = None
    total: int = 0                   # số đoạn của các nguồn đã xử lý xong
    embedded: int = 0
    phase: str = "off"               # off | downloading | indexing | ready | error
    downloaded: int = 0              # byte đã tải (model chạy trên máy)
    download_total: int = 0
    message: str | None = None
    embedding: str | None = None     # bộ đọc hiểu sổ tay đang dùng: "local" | "<hãng>:<model>"
    search_label: str | None = None  # bộ đang TẠM dùng để tìm (bộ đang chọn chưa đọc xong)


class EmbeddingOption(BaseModel):
    """Một bộ đọc hiểu (embedding) chọn được cho sổ tay, kèm phần đã đọc và chi phí đọc nốt."""

    id: str                          # "local" | "<hãng>:<model>"
    provider: str
    label: str
    price_per_m: float | None = None  # USD / 1 triệu token (None = miễn phí hoặc chưa rõ)
    max_tokens: int | None = None
    available: bool
    reason: str | None = None        # vì sao chưa dùng được (thiếu key, hãng đang tắt...)
    needs_key: bool = False          # chưa có API key của hãng (gợi ý thêm key trong Cài đặt)
    addon: str | None = None         # bộ chạy trên máy CHƯA CÀI: mã mục ở Cài đặt → Bộ cài (không bao giờ tự tải)
    hint: str | None = None          # gợi ý theo tài liệu (vd. có tài liệu tiếng Nhật: nên dùng bộ đa ngôn ngữ)
    selected: bool = False
    is_default: bool = False
    searching: bool = False          # đang được TẠM dùng để tìm (bộ đang chọn chưa đọc xong)
    embedded: int = 0                # số đoạn bộ này đã đọc (giữ lại kể cả khi đang dùng bộ khác)
    total: int = 0
    sources_done: int = 0            # số nguồn bộ này đã đọc trọn
    sources_total: int = 0
    pending_tokens: int = 0          # token còn phải đọc nếu chọn bộ này
    estimated_cost: float | None = None  # USD ước tính để đọc nốt (None = không rõ giá)


class EmbeddingModelOut(BaseModel):
    id: str                          # mã bộ: "local" | "<hãng>:<model>"
    model: str
    label: str
    dim: int
    price_per_m: float | None = None
    max_tokens: int | None = None
    note: str | None = None


class EmbeddingProviderOut(BaseModel):
    id: str
    label: str
    key_env: str
    shared: bool                     # dùng chung key với phần trò chuyện (nhập ở mục AI & API key)
    has_key: bool
    key_hint: str | None = None      # 4 ký tự cuối, không bao giờ trả cả key
    from_system: bool = False        # key đặt bằng biến môi trường của Windows (không sửa trên web)
    enabled: bool = True             # hãng chat dùng chung key đang bị tắt tạm thì False
    key_url: str | None = None
    note: str | None = None
    models: list[EmbeddingModelOut]


class EmbeddingChoiceOut(BaseModel):
    id: str
    provider: str
    label: str
    price_per_m: float | None = None
    available: bool
    reason: str | None = None
    addon: str | None = None         # bộ chạy trên máy chưa cài: mã mục ở Cài đặt → Bộ cài


class RerankChoiceOut(BaseModel):
    id: str                          # vd. "voyage:rerank-3"
    provider: str
    label: str
    price_per_m: float | None = None
    note: str = ""
    available: bool
    reason: str | None = None
    addon: str | None = None         # bộ chạy trên máy chưa cài: mã mục ở Cài đặt → Bộ cài


class EmbeddingSettingsOut(BaseModel):
    local: EmbeddingModelOut
    local_available: bool            # máy đã cài E5 Small (Cài đặt → Bộ cài)
    default: str | None = None       # bộ mặc định cho sổ tay chưa tự chọn (EMBEDDING_PROVIDER)
    new_notebooks: str | None = None  # bộ gán sẵn cho sổ tay MỚI tạo (None = bộ mặc định)
    choices: list[EmbeddingChoiceOut] = []
    providers: list[EmbeddingProviderOut]
    rerank: str | None = None        # bộ xếp hạng lại đang bật (None = tắt)
    rerank_choices: list[RerankChoiceOut] = []


class RerankResult(BaseModel):
    ok: bool
    message: str
    settings: EmbeddingSettingsOut | None = None


class EmbeddingStorageItem(BaseModel):
    """Dữ liệu đọc hiểu đã lưu của một bộ (giữ lại để đổi qua lại không phải đọc lại)."""

    key: str                         # định danh vector, vd. "voyage:voyage-4:1024"
    label: str
    provider: str
    chunks: int
    bytes: int
    notebooks: int                   # số sổ tay có dữ liệu của bộ này
    in_use: int                      # số sổ tay đang dùng bộ này (không xoá được)
    kept: bool = False               # Cài đặt → Lưu trữ: bộ sổ tay đã chọn / mặc định (dọn dẹp không xoá)


class EmbeddingKeyResult(BaseModel):
    ok: bool
    verified: bool
    message: str
    provider: EmbeddingProviderOut | None = None


class EmbeddingChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    embedding: str | None = Field(default=None, max_length=300)  # None = dùng bộ mặc định


class RerankChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rerank: str | None = Field(default=None, max_length=200)  # None = tắt xếp hạng lại


class AISettings(BaseModel):
    """Lựa chọn model/mức suy luận đã lưu của notebook (None = dùng mặc định)."""

    chat_model: str | None = None
    chat_reasoning: str | None = None
    studio_model: str | None = None
    studio_reasoning: str | None = None


class AISettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chat_model: str | None = Field(default=None, max_length=200)
    chat_reasoning: str | None = Field(default=None, pattern=LEVEL_PATTERN)
    studio_model: str | None = Field(default=None, max_length=200)
    studio_reasoning: str | None = Field(default=None, pattern=LEVEL_PATTERN)


class ChatConfig(BaseModel):
    """Cấu hình cuộc trò chuyện của notebook: phong cách, độ dài câu trả lời, chỉ dẫn riêng."""

    model_config = ConfigDict(extra="forbid")

    style: str = Field(default="default", pattern="^(default|learning|custom)$")
    length: str = Field(default="default", pattern="^(short|default|long|adaptive)$")
    # Tối đa 10.000 từ (kiểm tra ở validator); max_length chỉ chặn dữ liệu bất thường.
    custom_prompt: str = Field(default="", max_length=120_000)

    @field_validator("custom_prompt")
    @classmethod
    def _max_words(cls, v: str) -> str:
        from .chat.styles import MAX_CUSTOM_WORDS, count_words

        n = count_words(v)
        if n > MAX_CUSTOM_WORDS:
            raise ValueError(tr("Chỉ dẫn tuỳ chỉnh tối đa {max} từ (đang có {n} từ).", max=_num(MAX_CUSTOM_WORDS),
                                n=_num(n)))
        return v


class BudgetUpdate(BaseModel):
    """Hạn mức chi tiêu đặt trên web. null / 0 = không giới hạn (tắt)."""

    model_config = ConfigDict(extra="forbid")

    daily_limit: float | None = Field(default=None, ge=0, le=100_000)
    monthly_limit: float | None = Field(default=None, ge=0, le=100_000)
    action: str = Field(default="block", pattern="^(block|warn)$")
    # Custom Provider (không có giá): hạn mức theo token vào + ra. null / 0 = không giới hạn.
    token_daily_limit: int | None = Field(default=None, ge=0, le=1_000_000_000_000)
    token_monthly_limit: int | None = Field(default=None, ge=0, le=1_000_000_000_000)


# ------------------------------------------------------------------ trang Cài đặt: AI & API key


class ProviderSettingsOut(BaseModel):
    id: str
    label: str
    key_env: str
    custom_kind: str | None = None   # "anthropic" | "openai" với nhà cung cấp tuỳ chỉnh
    base_url: str | None = None      # chỉ với nhà cung cấp tuỳ chỉnh
    hidden_models: int = 0           # số model có sẵn đã xoá (để "Khôi phục")
    has_key: bool
    key_hint: str | None          # 4 ký tự cuối, KHÔNG BAO GIỜ trả cả key
    from_system: bool             # key đặt bằng biến môi trường của Windows (không sửa ở đây được)
    available: bool               # đã có key (và endpoint, với hãng cần endpoint riêng)
    needs_endpoint: bool = False  # hãng cần thêm endpoint riêng của bạn (Microsoft Foundry)
    endpoint: str | None = None   # endpoint đã lưu (không phải bí mật)
    endpoint_from_system: bool = False  # endpoint đặt bằng biến môi trường của Windows
    enabled: bool = True          # False = người dùng gạt TẮT TẠM (vẫn giữ key)
    note: str | None = None       # ghi chú thêm cho giao diện
    key_url: str | None = None    # trang lấy key
    selected_model: str | None    # id model đại diện (model đầu tiên đã tick)
    selected_models: list[str] = []  # các model đã tick: hiện trong bộ chọn model của notebook
    models: list[ModelOut]        # models.json (tối đa 20) + model tuỳ chỉnh


class AIConfigResponse(BaseModel):
    providers: list[ProviderSettingsOut]
    errors: list[str]
    env_file: str
    max_custom: int


class EndpointUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: str = Field(default="", max_length=300)  # "" = xoá endpoint


class KeyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(default="", max_length=600)
    verify: bool = True           # kiểm tra key với nhà cung cấp trước khi lưu (không tốn token)


class KeyResult(BaseModel):
    ok: bool
    verified: bool                # đã kiểm tra được với nhà cung cấp
    message: str
    provider: ProviderSettingsOut | None = None


class PickedModelUpdate(BaseModel):
    """Tick / bỏ tick một model để hiện / ẩn trong bộ chọn model của notebook."""

    model_config = ConfigDict(extra="forbid")

    model_id: str = Field(min_length=1, max_length=300)
    picked: bool


class SelectedModelUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str | None = Field(default=None, max_length=300)


class ProviderEnabledUpdate(BaseModel):
    """Bật / tắt tạm một nhà cung cấp (giữ nguyên key)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool


class CustomModelCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1, max_length=200)
    label: str | None = Field(default=None, max_length=120)
    reasoning_levels: list[str] | None = None   # None = suy ra từ thông tin của hãng
    context_window: int | None = Field(default=None, gt=0, le=20_000_000)
    select: bool = True                          # đặt làm model đại diện luôn


class CustomProviderIn(BaseModel):
    """Thêm / sửa nhà cung cấp tuỳ chỉnh (cổng API bên thứ 3)."""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(pattern="^(anthropic|openai)$")
    label: str = Field(min_length=1, max_length=60)
    base_url: str = Field(min_length=8, max_length=400)
    api_key: str = Field(default="", max_length=600)   # trống khi sửa = giữ key cũ
    test_model: str | None = Field(default=None, max_length=200)


class CustomProviderTest(BaseModel):
    """Kiểm tra kết nối trước khi lưu (không lưu gì)."""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(pattern="^(anthropic|openai)$")
    base_url: str = Field(min_length=8, max_length=400)
    api_key: str = Field(default="", max_length=600)
    provider_id: str | None = Field(default=None, max_length=60)  # sửa: dùng key đã lưu nếu bỏ trống
    test_model: str | None = Field(default=None, max_length=200)


class CustomProviderTestResult(BaseModel):
    ok: bool
    message: str
    models: list[str] = []          # danh sách model cổng trả về (nếu có)
    tested_model: str | None = None


class ImportModelsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    models: list[str] = Field(default_factory=list, max_length=10)  # trống = tự chọn tối đa 10


class ImportModelsResult(BaseModel):
    added: list[str]
    skipped: list[str]
    provider: "ProviderSettingsOut"


class ModelTestResult(BaseModel):
    ok: bool
    message: str
    reply: str | None = None
    elapsed_ms: int
    usage: dict | None = None


class ContextEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str | None = Field(default=None, max_length=200)
    question: str = Field(default="", max_length=8000)
    retrieval_mode: str = Field(default="auto", pattern="^(auto|full|search)$")
    exact: bool = False   # đếm chính xác bằng API của hãng (miễn phí) thay vì ước lượng
    session_id: str | None = Field(default=None, max_length=64)


class ContextEstimate(BaseModel):
    model_id: str
    context_window: int | None
    source_tokens: int            # tổng token các nguồn đang bật
    estimated_input_tokens: int   # ước lượng token gửi đi với chế độ đã chọn
    reserved_output_tokens: int
    mode: str                     # chế độ truy xuất sẽ dùng: full | search | none
    estimated_cost: float | None = None   # USD ước tính (vào + tối đa ra), None nếu chưa có giá
    estimated_cost_min: float | None = None  # USD nếu câu trả lời ngắn (~1.000 token)
    status: str                   # ok | warn | over
    message: str | None
    suggestions: list[dict]       # [{action: "search" | "model", label, model_id?}]
    exact: bool = False           # estimated_input_tokens là số đếm chính xác của hãng
    cache_hint: str | None = None # giải thích về prompt cache (nếu có)
    budget: dict | None = None    # trạng thái ngân sách (services/budget.py)


# ------------------------------------------------------------------ ghi chú

# Loại ghi chú tạo được qua API (nội dung chỉ là Markdown). Không có "audio" (cần tệp MP3 + meta của Studio) và "custom"
# (cần mẫu prompt); "chat" giữ cho tương thích.
NOTE_KINDS = ("^(manual|chat|summary|faq|outline|timeline|briefing|study_guide|quiz|mindmap|flashcards|report"
              "|presentation)$")


class Note(BaseModel):
    id: str
    notebook_id: str
    kind: str
    title: str
    content: str
    citations: list[dict] | None
    message_id: str | None
    meta: dict | None = None     # Studio: model, mức suy luận, token, cách tạo
    created_at: str
    updated_at: str


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    content: str = Field(default="", max_length=200_000)
    kind: str = Field(default="manual", pattern=NOTE_KINDS)


class NoteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    content: str | None = Field(default=None, max_length=200_000)

    @field_validator("title")
    @classmethod
    def _v_title(cls, v: str | None) -> str | None:
        return None if v is None else _clean_title(v)
