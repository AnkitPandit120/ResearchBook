// Kiểu dữ liệu khớp với backend/app/schemas.py

export type AnswerLang = "auto" | "vi" | "en" | "fr" | "zh" | "es" | "de";

export interface Notebook {
  id: string;
  title: string;
  emoji: string | null;
  /** Mô tả (hiện ở khung trò chuyện khi chưa hỏi gì). Ẩn (null) khi notebook đang khoá. */
  description: string | null;
  /** Notebook có đặt mật khẩu. */
  has_password: boolean;
  /** Có mật khẩu và tab này chưa mở khoá. */
  locked: boolean;
  /** Đã ghim: đứng đầu danh sách. */
  pinned?: boolean;
  /** Ngôn ngữ trả lời (menu Tuỳ chỉnh): auto = theo câu hỏi (Việt / Anh / Pháp), hoặc luôn vi / en / fr. */
  answer_lang?: AnswerLang;
  source_count: number;
  created_at: string;
  updated_at: string;
}

export interface NotebookCreated extends Notebook {
  /** Có mật khẩu: vé mở khoá cho người vừa tạo (vào thẳng notebook). */
  unlock_token: string | null;
}

export interface NotebookCreate {
  title?: string;
  emoji?: string | null;
  description?: string | null;
  password?: string | null;
}

export interface NotebookUpdate {
  title?: string;
  emoji?: string | null;
  description?: string | null;
}

export interface NotebookPasswordResult {
  has_password: boolean;
  unlock_token: string | null;
}

export interface Health {
  status: string;
  version: string;
  schema_version: number;
  database: string;
  /** Mã nguồn đã được cập nhật nhưng máy chủ chưa khởi động lại. */
  restart_needed?: boolean;
}

/** Phiên bản + trạng thái cập nhật (góc dưới bên trái). */
export interface SystemStatus {
  version: string;
  /** Đổi mỗi lần máy chủ khởi động: sau "Cập nhật", giao diện chờ giá trị này đổi rồi tải lại trang. */
  instance: string;
  started_at: number;
  mode: "start" | "dev" | "manual" | "npm";
  /** Chạy bằng start.bat / dev.bat / lệnh rsbook: tắt hẳn và khởi động lại được. */
  managed: boolean;
  can_restart: boolean;
  busy: "shutdown" | "restart" | "update" | null;
  update_available: boolean;
  reasons: string[];
  /** restart: chạy lại mã đã có trên máy; npm: tải bản mới từ npm rồi chạy lại. */
  update_kind: "restart" | "npm";
  /** Bản mới nhất trên npm (bản cài bằng lệnh rsbook). */
  latest_version: string | null;
}

/** Một mục ở Cài đặt → Bộ cài. */
export interface AddonStatus {
  id: string;
  title: string;
  summary: string;
  download_mb: number;
  disk_mb: number;
  installed: boolean;
  size_mb: number | null;
  /** Bộ rất nhẹ (bộ logo): hiện theo KB thay cho MB. */
  download_kb?: number | null;
  disk_kb?: number | null;
  pending_removal: boolean;
  busy: "install" | "uninstall" | null;
  step: string | null;
  progress: number | null;
  error: string | null;
  /** Đang cài bộ thay thế này: cài bộ này là chuyển sang (bộ kia được gỡ). */
  switch_from?: string | null;
  /** Gợi ý theo tài liệu của bạn (vd. có tài liệu tiếng Nhật thì nên dùng bộ đa ngôn ngữ). */
  hint?: string | null;
  /** embed: bộ đọc hiểu · rerank: bộ xếp hạng lại · look: giao diện (bộ logo). */
  kind?: "embed" | "rerank" | "look";
  /** Các mục chung một thẻ, chọn một (E5 Small: Cơ bản / Nâng cao). */
  group?: string | null;
  group_title?: string | null;
  group_summary?: string | null;
  /** Tên ngắn của mục trong thẻ chung ("Cơ bản"). */
  option?: string | null;
  /** Tên các sổ tay đang dùng bộ này (hỏi lại trước khi gỡ). */
  used_by?: string[];
  /** Đang là bộ xếp hạng lại được bật. */
  rerank_on?: boolean;
}

export interface ReleaseNote {
  version: string;
  title: string;
  items: string[];
  read: boolean;
  /** Bản đang chạy. */
  current: boolean;
}

export interface WhatsNew {
  entries: ReleaseNote[];
  unread: number;
  /** Số thông báo đã xoá (hiện lại được). */
  hidden: number;
  /** Còn thông báo chưa đọc và bản này chưa tự mở lần nào. */
  auto_open: boolean;
}

export interface Onboarding {
  /** Chưa hãng AI nào dùng được và chưa xong / bỏ qua hướng dẫn lần đầu. */
  show: boolean;
  done: boolean;
}

export interface RemoteSession {
  /** Đang mở từ điện thoại (cổng HTTPS cho điện thoại). */
  remote: boolean;
  authenticated: boolean;
  /** Đã cài bộ logo theo dịp lễ (Cài đặt → Bộ cài). Chỉ có khi hỏi trạng thái, không có trong phản hồi đăng nhập / đăng xuất. */
  festive_logos?: boolean;
}

export interface RemoteDevice {
  id: string;
  device: string;
  ip: string | null;
  created_at: string;
  last_seen: string;
}

export interface RemoteStatus {
  enabled: boolean;
  has_password: boolean;
  running: boolean;
  port: number;
  /** https://<IP máy trong WiFi>:<cổng>, địa chỉ chính đứng đầu. */
  urls: string[];
  /** Dấu vân tay SHA-256 của chứng chỉ (để đối chiếu trên điện thoại). */
  fingerprint: string | null;
  error: string | null;
  sessions: RemoteDevice[];
  password_changed_at: string | null;
}

export interface AddonAction {
  message: string;
  addon: AddonStatus;
}

export interface SystemAction {
  action: "shutdown" | "restart" | "update";
  message: string;
  instance: string;
}

export type SourceType =
  | "pdf"
  | "docx"
  | "txt"
  | "md"
  | "text"
  | "url"
  | "pptx"
  | "xlsx"
  | "image"
  | "audio"
  | "video"
  | "epub"
  | "html"
  | "odt"
  | "ods"
  | "odp";
export type SourceStatus = "pending" | "processing" | "ready" | "error";

/** Thư mục nguồn trong notebook; một nguồn có thể nằm trong nhiều thư mục. */
export interface SourceFolder {
  id: string;
  name: string;
  position: number;
  source_ids: string[];
}

export interface Source {
  id: string;
  notebook_id: string;
  type: SourceType;
  title: string;
  status: SourceStatus;
  enabled: boolean;
  error: string | null;
  original_name: string | null;
  url: string | null;
  size_bytes: number | null;
  page_count: number | null;
  char_count: number | null;
  token_estimate: number | null;
  ocr_model: string | null;
  chunk_count: number;
  /** Còn giữ file gốc trên máy (false: đã bỏ để tiết kiệm dung lượng, nội dung vẫn còn). */
  has_file: boolean;
  created_at: string;
  updated_at: string;
}

export type StorageCategoryKey = "originals" | "content" | "vectors" | "models" | "audio" | "backups" | "temp" | "other";
export type CleanupKey = "temp" | "database" | "unused_vectors" | "originals" | "old_backups" | "all_backups";

export interface StorageNotebook {
  notebook_id: string;
  title: string;
  emoji: string | null;
  files: number;
  original_bytes: number;
  freeable_count: number;
  freeable_bytes: number;
  data_bytes: number;
  vectors_bytes: number;
  audio_bytes: number;
  total_bytes: number;
}

/** Cài đặt → Lưu trữ: toàn cảnh dung lượng, phân tích, các mục dọn dẹp. */
export interface StorageInfo {
  total_bytes: number;
  /** Nén dữ liệu đọc hiểu (vector float16). */
  vector_compaction: { compact: boolean; half_bytes: number; full_bytes: number; saving_if_on: number; cost_if_off: number };
  categories: { key: StorageCategoryKey; label: string; bytes: number; hint: string }[];
  disk: { total_bytes: number; free_bytes: number };
  data_dir: string;
  keep_originals: boolean;
  database: {
    file_bytes: number;
    free_bytes: number;
    vectors_bytes: number;
    text_bytes: number;
    chunks_bytes: number;
    content_bytes: number;
  };
  /** items: dung lượng từng bộ chạy trên máy đã có (id = mục ở Cài đặt → Bộ cài). */
  models: { models_bytes: number; libraries_bytes: number; items?: { id: string; label: string; bytes: number }[] };
  notebooks: StorageNotebook[];
  embeddings: EmbeddingStorageItem[];
  cleanup: { key: CleanupKey; label: string; description: string; bytes: number; count: number; recommended: boolean }[];
}

export interface CleanupResult {
  freed_bytes: number;
  results: { key: CleanupKey; freed_bytes: number; error: string | null }[];
}

/** Tiến độ "mã hoá" (nhúng vector) để tìm theo ý nghĩa - bước chuẩn bị của RAG. */
export interface IndexStatus {
  enabled: boolean;
  /** Hãng của bộ đọc hiểu: local | gemini | openai | openrouter | voyage | cohere | jina. */
  provider: string | null;
  label: string | null;
  total: number;
  embedded: number;
  phase: "off" | "downloading" | "indexing" | "ready" | "error";
  downloaded: number;
  download_total: number;
  message: string | null;
  /** Bộ đọc hiểu sổ tay đang dùng: "local" | "<hãng>:<model>". */
  embedding?: string | null;
  /** Bộ đang TẠM dùng để tìm (bộ đang chọn chưa đọc xong). */
  search_label?: string | null;
}

/** Một bộ đọc hiểu (embedding) chọn được cho sổ tay. */
export interface EmbeddingOption {
  id: string;
  provider: string;
  label: string;
  price_per_m: number | null;
  max_tokens: number | null;
  available: boolean;
  reason: string | null;
  /** Chưa có API key của hãng (khác với hãng đang tắt tạm). */
  needs_key: boolean;
  /** Bộ chạy trên máy CHƯA CÀI: mục cần cài ở Cài đặt → Bộ cài (không bao giờ tự tải). */
  addon?: string | null;
  selected: boolean;
  is_default: boolean;
  /** Đang được TẠM dùng để tìm (bộ đang chọn chưa đọc xong). */
  searching: boolean;
  embedded: number;
  total: number;
  sources_done: number;
  sources_total: number;
  pending_tokens: number;
  estimated_cost: number | null;
  /** Gợi ý theo tài liệu của sổ tay (vd. có tài liệu tiếng Nhật: nên dùng bộ đa ngôn ngữ). */
  hint?: string | null;
}

export interface EmbeddingModelInfo {
  id: string;
  model: string;
  label: string;
  dim: number;
  price_per_m: number | null;
  max_tokens: number | null;
  note: string | null;
}

export interface EmbeddingProviderSettings {
  id: string;
  label: string;
  key_env: string;
  /** Dùng chung key với phần trò chuyện (nhập ở tab AI & API key). */
  shared: boolean;
  has_key: boolean;
  key_hint: string | null;
  from_system: boolean;
  enabled: boolean;
  key_url: string | null;
  note: string | null;
  models: EmbeddingModelInfo[];
}

export interface EmbeddingChoiceInfo {
  id: string;
  provider: string;
  label: string;
  price_per_m: number | null;
  available: boolean;
  reason: string | null;
  /** Bộ chạy trên máy chưa cài: mục cần cài ở Cài đặt → Bộ cài. */
  addon?: string | null;
}

export interface EmbeddingSettings {
  local: EmbeddingModelInfo;
  local_available: boolean;
  default: string | null;
  new_notebooks: string | null;
  choices: EmbeddingChoiceInfo[];
  providers: EmbeddingProviderSettings[];
  /** Bộ xếp hạng lại đang bật (null = tắt), áp dụng cho mọi sổ tay. */
  rerank: string | null;
  rerank_choices: RerankChoiceInfo[];
}

export interface RerankChoiceInfo extends EmbeddingChoiceInfo {
  note: string;
}

export interface RerankResult {
  ok: boolean;
  message: string;
  settings: EmbeddingSettings | null;
}

export interface EmbeddingKeyResult {
  ok: boolean;
  verified: boolean;
  message: string;
  provider: EmbeddingProviderSettings | null;
}

export interface EmbeddingStorageItem {
  key: string;
  label: string;
  provider: string;
  chunks: number;
  bytes: number;
  notebooks: number;
  in_use: number;
  /** Bộ sổ tay đã chọn / mặc định: dọn dẹp không xoá (kể cả khi tạm thiếu key). */
  kept?: boolean;
}

export interface UploadResult {
  created: Source[];
  rejected: { filename: string; error: string }[];
}

export interface ChunkInfo {
  id: number;
  position: number;
  char_start: number;
  char_end: number;
  page: number | null;
  page_end: number | null;
  heading: string | null;
  token_estimate: number | null;
  page_label: string | null;
}

export interface PageStart {
  offset: number;
  page: number;
  label: string;
}

export interface SourceContent {
  source: Source;
  text: string;
  chunks: ChunkInfo[];
  pages: PageStart[];
}

// ------------------------------------------------------------------ model & suy luận

export type ReasoningLevel = "off" | "low" | "medium" | "high";
export type ProviderId = "gemini" | "openai" | "anthropic" | string;

export interface ModelOption {
  id: string;
  provider: ProviderId;
  provider_label: string;
  model: string;
  label: string;
  context_window: number | null;
  max_output_tokens: number | null;
  supports_reasoning: boolean;
  reasoning_levels: ReasoningLevel[];
  default_reasoning: ReasoningLevel | null;
  streaming: boolean;
  price_note: string | null;
  price: { input: number; output: number; cached_input?: number; cache_write?: number } | null;
  cheap: boolean;
  vision: boolean;
  exact_count: boolean;
  custom?: boolean;
  /** Model tuỳ chỉnh thêm khi chưa có key: chưa kiểm tra tên với hãng. */
  unchecked?: boolean;
  /** Nhà cung cấp tuỳ chỉnh: loại API (để hiện logo Anthropic / OpenAI). */
  provider_kind?: CustomKind | null;
}

// ------------------------------------------------------------------ cấu hình cuộc trò chuyện

export type ChatStyle = "default" | "learning" | "custom";
export type ChatLength = "short" | "default" | "long" | "adaptive";

export interface ChatConfig {
  style: ChatStyle;
  length: ChatLength;
  custom_prompt: string;
}

// ------------------------------------------------------------------ trang Cài đặt: AI & API key

export type CustomKind = "anthropic" | "openai";

export interface ProviderSettings {
  id: ProviderId;
  label: string;
  key_env: string;
  /** Nhà cung cấp tuỳ chỉnh (cổng API bên thứ 3): loại API và Base URL. */
  custom_kind?: CustomKind | null;
  base_url?: string | null;
  /** Số model có sẵn đã bị xoá (khôi phục được). */
  hidden_models?: number;
  has_key: boolean;
  key_hint: string | null;
  from_system: boolean;
  /** Đã có key (và endpoint, với hãng cần endpoint riêng). */
  available: boolean;
  /** Hãng cần thêm endpoint riêng của bạn (Microsoft Foundry). */
  needs_endpoint?: boolean;
  endpoint?: string | null;
  endpoint_from_system?: boolean;
  /** false = đang tắt tạm (key vẫn giữ; model không hiện trong notebook và không được gọi). */
  enabled?: boolean;
  note: string | null;
  key_url: string | null;
  selected_model: string | null;
  /** Các model đã tick: hiện trong ô chọn model của notebook (model đầu tiên là đại diện). */
  selected_models?: string[];
  models: ModelOption[];
}

export interface AIConfig {
  providers: ProviderSettings[];
  errors: string[];
  env_file: string;
  max_custom: number;
}

export interface KeyResult {
  ok: boolean;
  verified: boolean;
  message: string;
  provider: ProviderSettings | null;
}

export interface ModelTestResult {
  ok: boolean;
  message: string;
  reply: string | null;
  elapsed_ms: number;
  usage: Record<string, number> | null;
}

export interface CustomProviderInput {
  kind: CustomKind;
  label: string;
  base_url: string;
  api_key: string;
  test_model?: string | null;
}

export interface CustomProviderTestResult {
  ok: boolean;
  message: string;
  models: string[];
  tested_model: string | null;
}

export interface ImportModelsResult {
  added: string[];
  skipped: string[];
  provider: ProviderSettings;
}

export interface CustomModelCreate {
  model: string;
  label?: string | null;
  reasoning_levels?: ReasoningLevel[] | null;
  context_window?: number | null;
  select?: boolean;
}

export interface ProviderInfo {
  id: ProviderId;
  label: string;
  available: boolean;
  key_env: string;
}

export interface ModelsResponse {
  default_model: string | null;
  studio_default_model: string | null;
  models: ModelOption[];
  providers: ProviderInfo[];
  errors: string[];
}

export interface RemoteModel {
  model: string;
  label: string;
  context_window: number | null;
  max_output_tokens: number | null;
  supports_reasoning: boolean | null;
  in_registry: boolean;
}

export interface RemoteModelsResponse {
  provider: string;
  ok: boolean;
  error: string | null;
  models: RemoteModel[];
}

export interface AISettings {
  chat_model: string | null;
  chat_reasoning: ReasoningLevel | null;
  studio_model: string | null;
  studio_reasoning: ReasoningLevel | null;
}

export type RetrievalMode = "auto" | "full" | "search";

export interface ContextSuggestion {
  action: "search" | "model";
  label: string;
  model_id?: string;
}

export interface ContextEstimate {
  model_id: string;
  context_window: number | null;
  source_tokens: number;
  estimated_input_tokens: number;
  reserved_output_tokens: number;
  mode: "full" | "search" | "none";
  estimated_cost: number | null;
  estimated_cost_min: number | null;
  status: "ok" | "warn" | "over";
  message: string | null;
  suggestions: ContextSuggestion[];
  exact: boolean;
  cache_hint: string | null;
  budget: BudgetStatus | null;
}

export interface BudgetStatus {
  today_usd: number;
  month_usd: number;
  daily_limit: number;
  monthly_limit: number;
  action: "block" | "warn";
  /** "web" = đặt trong trang Cài đặt; "env" = chưa đặt trên web (dùng backend/.env hoặc không giới hạn). */
  source?: "web" | "env";
  /** Phạm vi của over / blocked / ratio / message: "usd" (hãng chính chủ) hoặc "tokens" (Custom Provider). */
  scope?: "usd" | "tokens";
  over: boolean;
  blocked: boolean;
  ratio: number;
  message: string | null;
  /** Custom Provider (không có giá): token vào + ra hôm nay / tháng này và hạn mức token (0 = tắt). */
  today_tokens?: number;
  month_tokens?: number;
  token_daily_limit?: number;
  token_monthly_limit?: number;
  tokens_over?: boolean;
  tokens_blocked?: boolean;
  tokens_ratio?: number;
  tokens_message?: string | null;
  /** Hạn mức ngày đặt lại 0:00 (GMT+7); tháng luôn tính từ ngày 1. ISO có múi giờ. */
  timezone?: string;
  day_resets_at?: string;
  month_resets_at?: string;
}

export interface BudgetUpdate {
  daily_limit: number | null;
  monthly_limit: number | null;
  action: "block" | "warn";
  token_daily_limit: number | null;
  token_monthly_limit: number | null;
}

/** Khoảng thống kê chi phí: 24 giờ gần nhất (theo giờ) hoặc N ngày. */
export type UsageRange = "24h" | 7 | 30 | 90;

export interface UsageRow {
  calls: number;
  input_tokens?: number;
  output_tokens?: number;
  cached_tokens?: number;
  cost_usd: number | null;
}

export interface UsageSummary {
  budget: BudgetStatus;
  days: number;
  /** 24 khi xem theo giờ; khi đó by_day có "hour" = "YYYY-MM-DD HH" và since là giờ đầu tiên. */
  hours: number | null;
  since: string;
  by_day: (UsageRow & { day?: string; hour?: string })[];
  by_model: (UsageRow & {
    model_id: string | null;
    provider: string | null;
    unpriced_calls: number;
    /** Tên dễ đọc của model và nhà cung cấp (để hiện cùng logo). */
    label: string;
    provider_label: string;
    provider_kind?: CustomKind | null;
    /** Dòng gộp các model đã ngừng / đã xoá ("Không rõ/Đã xóa"), luôn ở cuối. */
    unknown?: boolean;
  })[];
  by_kind: (UsageRow & { kind: string })[];
  /** Notebook còn tồn tại, cuối cùng là MỘT dòng deleted = true: notebook đã xoá / không rõ. */
  by_notebook: (UsageRow & { notebook_id: string | null; title: string | null; deleted: boolean })[];
}

export interface BackupInfo {
  name: string;
  size_bytes: number;
  created_at: string;
  /** Tự sao lưu trước khi cập nhật (chỉ database). */
  auto?: boolean;
  to_version?: string | null;
}

// ------------------------------------------------------------------ chat

export interface Citation {
  n: number;
  chunk_id: number;
  source_id: string;
  source_title: string;
  source_type: string;
  page: number | null;
  page_end: number | null;
  page_label: string | null;
  heading: string | null;
  char_start: number;
  char_end: number;
  quote: string;
}

export interface Usage {
  input_tokens?: number;
  output_tokens?: number;
  thinking_tokens?: number;
  cached_input_tokens?: number;
  cache_write_tokens?: number;
  cost_usd?: number;
  [key: string]: unknown;
}

export type MessageStatus = "streaming" | "done" | "error" | "stopped";

export interface ChatMessage {
  id: string;
  notebook_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[] | null;
  model_id: string | null;
  model_label: string | null;
  reasoning_level: ReasoningLevel | null;
  thinking: string | null;
  suggestions: string[] | null;
  note_id: string | null;
  reply_to: string | null;
  session_id?: string | null;
  status: MessageStatus;
  usage: Usage | null;
  created_at: string;
}

export interface ChatRequestBody {
  question: string;
  model?: string | null;
  reasoning_level?: ReasoningLevel | null;
  retrieval_mode?: RetrievalMode;
  retry_of?: string | null;
  session_id?: string | null;
}

export interface ChatSession {
  id: string;
  notebook_id: string;
  title: string | null;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface Alternative {
  id: string;
  label: string;
  provider: string;
}

// Các event SSE của POST /notebooks/{id}/chat
export type ChatEvent =
  | {
      type: "start";
      message_id: string;
      user_message_id: string;
      session_id?: string | null;
      model_id: string;
      model_label: string;
      provider: string;
      reasoning_level: ReasoningLevel | null;
      supports_reasoning: boolean;
      retry_of: string | null;
      retrieval: {
        mode: string;
        reason: string;
        source_count: number;
        chunk_count: number;
        /** Câu hỏi khác ngôn ngữ tài liệu: bản dịch đã dùng kèm để tìm (chat/translate.py). */
        translated_query?: string | null;
      };
      context: ContextEstimate | null;
    }
  | { type: "thinking"; text: string }
  | { type: "token"; text: string }
  | { type: "citations"; citations: Citation[]; invalid: number[] }
  | { type: "suggestions"; questions: string[] }
  | ({ type: "usage" } & Usage)
  | { type: "done"; message_id: string; status: string; finish_reason: string }
  | {
      type: "error";
      code: string;
      message: string;
      message_id: string | null;
      user_message_id?: string;
      retry_with_other_model: boolean;
      alternatives: Alternative[];
    };

// ------------------------------------------------------------------ ghi chú

export type NoteKind =
  | "manual"
  | "chat"
  | "summary"
  | "faq"
  | "outline"
  | "timeline"
  | "briefing"
  | "study_guide"
  | "quiz"
  | "mindmap"
  | "flashcards"
  | "audio"
  | "report"
  | "presentation"
  | "custom";
/** "outline" / "timeline": ô Studio đã bỏ ở 1.9.11, giữ lại để ghi chú cũ và máy chủ cũ vẫn khớp kiểu. */
export type StudioTaskKey =
  | "summary"
  | "faq"
  | "outline"
  | "timeline"
  | "report"
  | "presentation"
  | "study_guide"
  | "quiz"
  | "mindmap"
  | "flashcards"
  | "audio"
  | "custom";

export interface GlobalSearchHit {
  notebook_id: string;
  notebook_title: string;
  notebook_emoji: string | null;
  chunk_id: number;
  source_id: string;
  source_title: string;
  source_type: string;
  source_url: string | null;
  page: number | null;
  page_end: number | null;
  page_label: string | null;
  heading: string | null;
  content: string;
  score: number;
}

export interface GlobalSearchResponse {
  query: string;
  notebooks_searched: number;
  locked_skipped: number;
  retrievers: string[];
  results: GlobalSearchHit[];
}

export interface AskCitation extends Citation {
  notebook_id: string;
  notebook_title: string;
  notebook_emoji: string | null;
  source_url: string | null;
}

export type AskEvent =
  | { type: "start"; model_id: string; reasoning_level: string | null }
  | { type: "plan"; queries: string[] }
  | { type: "sources"; notebooks_searched: number; locked_skipped: number; sources: AskCitation[] }
  | { type: "thinking"; text: string }
  | { type: "token"; text: string }
  | { type: "citations"; citations: AskCitation[]; invalid: number[] }
  | { type: "usage"; input_tokens?: number; output_tokens?: number; cost_usd?: number }
  | { type: "done"; status: "done" | "no_sources"; finish_reason?: string }
  | { type: "error"; code: string; message: string; retry_with_other_model: boolean; alternatives: Alternative[] };

export interface PromptTemplate {
  id: string;
  name: string;
  description: string;
  prompt: string;
  builtin: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface PromptTemplateInput {
  name: string;
  description?: string | null;
  prompt: string;
}

/** Định dạng tải ghi chú về (GET /notes/{id}/export.{định dạng}); "pptx" chỉ cho ghi chú Bản trình bày. */
export type NoteExportFormat = "md" | "txt" | "docx" | "pptx";

/**
 * Tuỳ chọn thêm khi chạy tác vụ Studio: yêu cầu / chủ đề, số câu / số thẻ / số slide, thông số tóm tắt âm thanh,
 * `source_ids` = chỉ đọc các nguồn này trong lần chạy (thu hẹp nguồn; không đổi nguồn đang bật ở cột Nguồn).
 */
export interface StudioOptions {
  topic?: string | null;
  count?: number | null;
  minutes?: number | null;
  audio_style?: "dialogue" | "narration" | null;
  voices?: Record<string, string> | null;
  tts_model?: string | null;
  template_id?: string | null;
  source_ids?: string[] | null;
  /** Báo cáo: Ngắn hơn / Mặc định / Dài hơn. */
  length?: ReportLength | null;
  /** Bản trình bày: giao diện có sẵn hoặc "custom" + mô tả (AI thiết kế màu / phông). */
  theme?: DeckThemeId | null;
  theme_prompt?: string | null;
}

export type ReportLength = "short" | "default" | "long";

/** Giao diện Bản trình bày: 4 mẫu có sẵn + Tuỳ chỉnh. */
export type DeckThemeId = "clean" | "midnight" | "editorial" | "vivid" | "custom";
export type DeckThemeBase = Exclude<DeckThemeId, "custom">;

/** Màu (hex không có #) và phông của một giao diện (backend studio/deck_design.py Theme.as_dict()). */
export interface DeckTheme {
  id: DeckThemeId;
  base: DeckThemeBase;
  bg: string;
  surface: string;
  title: string;
  text: string;
  muted: string;
  line: string;
  accent: string;
  accent2: string;
  on_accent: string;
  cover_bg: string;
  cover_bg2: string | null;
  cover_title: string;
  cover_text: string;
  title_font: string;
  body_font: string;
  title_bold: boolean;
  rounded: boolean;
  name: string;
}

/** Lựa chọn lưu trong meta của ghi chú Bản trình bày. spec: màu / phông AI đã chọn cho giao diện Tuỳ chỉnh. */
export interface DeckThemeChoice {
  id: DeckThemeId;
  prompt?: string;
  spec?: Record<string, string | null>;
  /** AI không thiết kế được: đang dùng giao diện gần nhất theo mô tả. */
  fallback?: boolean;
}

export interface AutoTemplate {
  template_id: string | null;
  template_name: string | null;
  running: number;
  last_error: string | null;
}

/** Ngôn ngữ kết quả Studio (vi / en / fr / zh / es / de). */
export type StudioLangCode = "vi" | "en" | "fr" | "zh" | "es" | "de";

/** GET /notebooks/{id}/studio/lang: ngôn ngữ kết quả Studio khi không nhập mô tả + tên hai người dẫn podcast. */
export interface StudioLang {
  lang: StudioLangCode;
  /** "Ngôn ngữ trả lời" của notebook; "auto": mô tả viết bằng tiếng nào thì kết quả theo tiếng đó. */
  setting: AnswerLang;
  /** Ngôn ngữ chính của các nguồn đang bật (chỉ khi setting = "auto"; null = trộn nhiều tiếng / chưa rõ). */
  doc_lang: StudioLangCode | null;
  /** Vai -> tên người dẫn: { Minh: "James", Lan: "Emma" }. */
  hosts: Record<string, string>;
}

/** GET /studio/audio: tuỳ chọn cho hộp thoại Tóm tắt âm thanh. */
export interface AudioOptions {
  available: boolean;
  reason: string | null;
  lengths: number[];
  models: { id: string; label: string; hint: string; estimates: Record<string, number> }[];
  default_model: string;
  voices: { id: string; label: string }[];
  default_voices: Record<string, string>;
  price_note: string;
}

export interface Note {
  id: string;
  notebook_id: string;
  kind: NoteKind;
  title: string;
  content: string;
  citations: Citation[] | null;
  message_id: string | null;
  meta: {
    model_id?: string;
    reasoning?: ReasoningLevel | null;
    strategy?: "single" | "map_reduce";
    parts?: number;
    calls?: number;
    usage?: Usage;
    source_count?: number;
    topic?: string;
    count?: number;
    minutes?: number;
    style?: "dialogue" | "narration";
    /** Ngôn ngữ kết quả Studio (vi / en / fr). */
    lang?: StudioLangCode;
    /** Tóm tắt âm thanh: tệp MP3 đã đọc xong. */
    audio?: {
      seconds: number;
      bytes: number;
      tts_model: string;
      voices?: Record<string, string> | null;
      tts_cost_usd?: number;
    };
    /** Tóm tắt âm thanh: đọc giọng lỗi (kịch bản vẫn lưu; bấm Đọc lại). */
    audio_error?: string;
    /** Báo cáo: độ dài đã chọn. */
    length?: ReportLength;
    /** Bản trình bày: giao diện slide. */
    deck_theme?: DeckThemeChoice;
  } | null;
  created_at: string;
  updated_at: string;
}

export type StudioEvent =
  | {
      type: "start";
      task: StudioTaskKey;
      title: string;
      model_id: string;
      model_label: string;
      reasoning_level: ReasoningLevel | null;
      strategy: "single" | "map_reduce";
      parts: number;
      source_count: number;
      lang?: StudioLangCode;
    }
  | {
      type: "progress";
      stage: "map" | "reduce" | "design" | "write" | "audio" | "encode";
      done: number;
      total: number;
      message: string;
    }
  | { type: "token"; text: string }
  | { type: "citations"; citations: Citation[]; invalid: number[] }
  | ({ type: "usage"; calls?: number } & Usage)
  | { type: "done"; note_id: string; note: { id: string; title: string; kind: NoteKind } }
  | { type: "error"; code: string; message: string; retry_with_other_model: boolean; alternatives: Alternative[] };

export interface ChunkDetail extends ChunkInfo {
  source_id: string;
  notebook_id: string;
  content: string;
}
