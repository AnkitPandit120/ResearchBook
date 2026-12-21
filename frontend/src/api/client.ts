import type {
  AddonAction,
  AnswerLang,
  AddonStatus,
  AIConfig,
  AISettings,
  ChatConfig,
  CustomModelCreate,
  CustomProviderInput,
  CustomProviderTestResult,
  ImportModelsResult,
  KeyResult,
  ModelTestResult,
  ProviderSettings,
  ChatMessage,
  ChatSession,
  ChunkDetail,
  PromptTemplate,
  AutoTemplate,
  PromptTemplateInput,
  GlobalSearchResponse,
  DeckTheme,
  DeckThemeId,
  Note,
  NoteExportFormat,
  Source,
  SourceContent,
  StorageInfo,
  CleanupKey,
  CleanupResult,
  UploadResult,
  BackupInfo,
  AudioOptions,
  StudioLang,
  SourceFolder,
  Onboarding,
  RemoteSession,
  RemoteStatus,
  WhatsNew,
  BudgetStatus,
  BudgetUpdate,
  UsageRange,
  ContextEstimate,
  Health,
  EmbeddingKeyResult,
  EmbeddingOption,
  EmbeddingSettings,
  EmbeddingStorageItem,
  IndexStatus,
  SystemAction,
  SystemStatus,
  UsageSummary,
  ModelsResponse,
  Notebook,
  NotebookCreate,
  NotebookCreated,
  NotebookPasswordResult,
  NotebookUpdate,
  RemoteModelsResponse,
  RerankResult,
  RetrievalMode,
} from "./types";
import { LOCKED_EVENT, UNLOCK_HEADER, unlockHeaderValue, withUnlock } from "../lib/unlock";
import { LANG_HEADER, N, getLang, t } from "../i18n";

/** Mở từ điện thoại mà phiên đăng nhập hết hạn / bị thu hồi: hiện lại màn hình đăng nhập (RemoteLoginGate). */
export const REMOTE_LOGIN_EVENT = "rb-remote-login";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** Câu gốc (chưa dịch): hiển thị bằng t(STALE_SERVER_MESSAGE). */
export const STALE_SERVER_MESSAGE = N(
  "ResearchBook đang chạy bản cũ nên chưa có tính năng này. Hãy tắt rồi mở lại ResearchBook, sau đó tải lại trang.",
);

/**
 * Giao diện mới gọi API mà máy chủ cũ (chưa khởi động lại sau khi cập nhật) chưa có: FastAPI trả lỗi
 * mặc định tiếng Anh ("Not Found", "Method Not Allowed") hoặc khớp nhầm route cũ và từ chối trường lạ
 * ("Extra inputs are not permitted"). Các lỗi do ResearchBook tự trả luôn là tiếng Việt.
 */
function isStaleServerError(status: number, message: string): boolean {
  if (status === 405 || (status === 404 && message === "Not Found")) return true;
  return status === 422 && /extra inputs are not permitted/i.test(message);
}

/** Header vé mở khoá notebook có mật khẩu (nếu tab này đang mở khoá notebook nào). */
export function unlockHeaders(): Record<string, string> {
  const v = unlockHeaderValue();
  return v ? { [UNLOCK_HEADER]: v } : {};
}

/** Header chung của mọi request: vé mở khoá (nếu có) + ngôn ngữ giao diện (máy chủ trả thông báo đúng ngôn ngữ). */
export function apiHeaders(): Record<string, string> {
  return { ...unlockHeaders(), [LANG_HEADER]: getLang() };
}

/** Máy chủ trả 423: notebook đang khoá (vé hết hạn / máy chủ vừa khởi động lại) -> hiện màn hình khoá. */
export function reportLocked(status: number, data: unknown): void {
  if (status === 423 && (data as { locked?: boolean } | null)?.locked) {
    window.dispatchEvent(new CustomEvent(LOCKED_EVENT));
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  const isForm = init?.body instanceof FormData;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: {
        ...(init?.body && !isForm ? { "Content-Type": "application/json" } : {}),
        ...apiHeaders(),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError(0, t("Không kết nối được tới ResearchBook. Hãy kiểm tra ResearchBook còn đang mở không."));
  }
  if (!res.ok) {
    let message = t("Lỗi {status}", { status: res.status });
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") message = data.detail;
      reportLocked(res.status, data);
      if (res.status === 401 && data?.code === "remote_login") window.dispatchEvent(new CustomEvent(REMOTE_LOGIN_EVENT));
    } catch {
      /* phản hồi không phải JSON */
    }
    if (isStaleServerError(res.status, message)) message = t(STALE_SERVER_MESSAGE);
    throw new ApiError(res.status, message);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<Health>("/health"),
  systemStatus: (fresh = false) => request<SystemStatus>(`/system${fresh ? "?fresh=true" : ""}`),
  shutdownApp: () => request<SystemAction>("/system/shutdown", { method: "POST" }),
  updateApp: () => request<SystemAction>("/system/update", { method: "POST" }),
  remoteSession: () => request<RemoteSession>("/remote/session"),
  remoteLogin: (password: string) =>
    request<RemoteSession>("/remote/login", { method: "POST", body: JSON.stringify({ password }) }),
  remoteLogout: () => request<RemoteSession>("/remote/logout", { method: "POST" }),
  remoteStatus: () => request<RemoteStatus>("/remote"),
  updateRemote: (body: { enabled?: boolean; password?: string }) =>
    request<RemoteStatus>("/remote", { method: "PUT", body: JSON.stringify(body) }),
  logoutRemoteDevice: (id: string) =>
    request<RemoteStatus>(`/remote/sessions/${encodeURIComponent(id)}`, { method: "DELETE" }),
  logoutAllRemoteDevices: () => request<RemoteStatus>("/remote/sessions", { method: "DELETE" }),
  whatsNew: () => request<WhatsNew>("/whatsnew"),
  /** versions = null: tất cả. */
  readNotes: (versions: string[] | null) =>
    request<WhatsNew>("/whatsnew/read", { method: "POST", body: JSON.stringify({ versions }) }),
  hideNotes: (versions: string[] | null) =>
    request<WhatsNew>("/whatsnew/hide", { method: "POST", body: JSON.stringify({ versions }) }),
  restoreNotes: () => request<WhatsNew>("/whatsnew/restore", { method: "POST" }),
  notesOpened: () => request<WhatsNew>("/whatsnew/opened", { method: "POST" }),
  onboarding: () => request<Onboarding>("/onboarding"),
  finishOnboarding: () => request<Onboarding>("/onboarding/done", { method: "POST" }),
  addons: () => request<AddonStatus[]>("/addons"),
  installAddon: (id: string) => request<AddonAction>(`/addons/${encodeURIComponent(id)}/install`, { method: "POST" }),
  uninstallAddon: (id: string) =>
    request<AddonAction>(`/addons/${encodeURIComponent(id)}/uninstall`, { method: "POST" }),

  listNotebooks: () => request<Notebook[]>("/notebooks"),
  getNotebook: (id: string) => request<Notebook>(`/notebooks/${encodeURIComponent(id)}`),
  createNotebook: (body: NotebookCreate) =>
    request<NotebookCreated>("/notebooks", { method: "POST", body: JSON.stringify(body) }),
  setAnswerLang: (id: string, answer_lang: AnswerLang) =>
    request<Notebook>(`/notebooks/${encodeURIComponent(id)}/answer-lang`, {
      method: "PUT",
      body: JSON.stringify({ answer_lang }),
    }),
  pinNotebook: (id: string, pinned: boolean) =>
    request<Notebook>(`/notebooks/${encodeURIComponent(id)}/pin`, { method: "PUT", body: JSON.stringify({ pinned }) }),
  updateNotebook: (id: string, body: NotebookUpdate) =>
    request<Notebook>(`/notebooks/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  unlockNotebook: (id: string, password: string) =>
    request<{ token: string }>(`/notebooks/${encodeURIComponent(id)}/unlock`, {
      method: "POST",
      body: JSON.stringify({ password }),
    }),
  lockNotebook: (id: string) => request<void>(`/notebooks/${encodeURIComponent(id)}/lock`, { method: "POST" }),
  setNotebookPassword: (id: string, body: { current_password?: string | null; new_password?: string | null }) =>
    request<NotebookPasswordResult>(`/notebooks/${encodeURIComponent(id)}/password`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  deleteNotebook: (id: string) =>
    request<void>(`/notebooks/${encodeURIComponent(id)}`, { method: "DELETE" }),

  listModels: () => request<ModelsResponse>("/models"),

  // ---- cài đặt AI & API key (key KHÔNG BAO GIỜ được trả về, chỉ 4 ký tự cuối)
  aiConfig: () => request<AIConfig>("/settings/ai"),
  setKey: (provider: string, key: string, verify = true) =>
    request<KeyResult>(`/settings/ai/${encodeURIComponent(provider)}/key`, {
      method: "PUT",
      body: JSON.stringify({ key, verify }),
    }),
  deleteKey: (provider: string) =>
    request<KeyResult>(`/settings/ai/${encodeURIComponent(provider)}/key`, { method: "DELETE" }),
  setEndpoint: (provider: string, endpoint: string) =>
    request<KeyResult>(`/settings/ai/${encodeURIComponent(provider)}/endpoint`, {
      method: "PUT",
      body: JSON.stringify({ endpoint }),
    }),
  setProviderEnabled: (provider: string, enabled: boolean) =>
    request<ProviderSettings>(`/settings/ai/${encodeURIComponent(provider)}/enabled`, {
      method: "PUT",
      body: JSON.stringify({ enabled }),
    }),
  pickModel: (provider: string, modelId: string, picked: boolean) =>
    request<ProviderSettings>(`/settings/ai/${encodeURIComponent(provider)}/picked`, {
      method: "PUT",
      body: JSON.stringify({ model_id: modelId, picked }),
    }),
  selectModel: (provider: string, modelId: string | null) =>
    request<ProviderSettings>(`/settings/ai/${encodeURIComponent(provider)}/model`, {
      method: "PUT",
      body: JSON.stringify({ model_id: modelId }),
    }),
  addCustomModel: (provider: string, body: CustomModelCreate) =>
    request<ProviderSettings>(`/settings/ai/${encodeURIComponent(provider)}/custom-models`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteCustomModel: (provider: string, model: string) =>
    request<ProviderSettings>(
      `/settings/ai/${encodeURIComponent(provider)}/custom-models/${model.split("/").map(encodeURIComponent).join("/")}`,
      { method: "DELETE" },
    ),
  deleteModel: (provider: string, modelId: string) =>
    request<ProviderSettings>(
      `/settings/ai/${encodeURIComponent(provider)}/models/${modelId.split("/").map(encodeURIComponent).join("/")}`,
      { method: "DELETE" },
    ),
  restoreModels: (provider: string) =>
    request<ProviderSettings>(`/settings/ai/${encodeURIComponent(provider)}/models/restore`, { method: "POST" }),
  testCustomProvider: (body: CustomProviderInput & { provider_id?: string }) =>
    request<CustomProviderTestResult>("/settings/ai/custom/test", {
      method: "POST",
      body: JSON.stringify({
        kind: body.kind,
        base_url: body.base_url,
        api_key: body.api_key,
        provider_id: body.provider_id ?? null,
        test_model: body.test_model || null,
      }),
    }),
  createCustomProvider: (body: CustomProviderInput) =>
    request<ProviderSettings>("/settings/ai/custom", { method: "POST", body: JSON.stringify(body) }),
  updateCustomProvider: (id: string, body: CustomProviderInput) =>
    request<ProviderSettings>(`/settings/ai/custom/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  deleteCustomProvider: (id: string) =>
    request<void>(`/settings/ai/custom/${encodeURIComponent(id)}`, { method: "DELETE" }),
  importModels: (provider: string, models: string[] = []) =>
    request<ImportModelsResult>(`/settings/ai/${encodeURIComponent(provider)}/import-models`, {
      method: "POST",
      body: JSON.stringify({ models }),
    }),
  testModel: (provider: string, modelId: string | null) =>
    request<ModelTestResult>(`/settings/ai/${encodeURIComponent(provider)}/test`, {
      method: "POST",
      body: JSON.stringify({ model_id: modelId }),
    }),
  listRemoteModels: (provider: string) =>
    request<RemoteModelsResponse>(`/models/remote/${encodeURIComponent(provider)}`),

  getChatConfig: (notebookId: string) =>
    request<ChatConfig>(`/notebooks/${encodeURIComponent(notebookId)}/chat-config`),
  updateChatConfig: (notebookId: string, body: ChatConfig) =>
    request<ChatConfig>(`/notebooks/${encodeURIComponent(notebookId)}/chat-config`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  getAISettings: (notebookId: string) =>
    request<AISettings>(`/notebooks/${encodeURIComponent(notebookId)}/ai-settings`),
  updateAISettings: (notebookId: string, body: Partial<AISettings>) =>
    request<AISettings>(`/notebooks/${encodeURIComponent(notebookId)}/ai-settings`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  contextEstimate: (
    notebookId: string,
    body: {
      model?: string | null;
      question?: string;
      retrieval_mode?: RetrievalMode;
      exact?: boolean;
      session_id?: string | null;
    },
  ) =>
    request<ContextEstimate>(`/notebooks/${encodeURIComponent(notebookId)}/context-estimate`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  listMessages: (notebookId: string, sessionId?: string | null) =>
    request<ChatMessage[]>(
      `/notebooks/${encodeURIComponent(notebookId)}/messages${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ""}`,
    ),
  clearMessages: (notebookId: string, sessionId?: string | null) =>
    request<void>(
      `/notebooks/${encodeURIComponent(notebookId)}/messages${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ""}`,
      { method: "DELETE" },
    ),
  listChatSessions: (notebookId: string) =>
    request<ChatSession[]>(`/notebooks/${encodeURIComponent(notebookId)}/chat-sessions`),
  createChatSession: (notebookId: string, title?: string | null) =>
    request<ChatSession>(`/notebooks/${encodeURIComponent(notebookId)}/chat-sessions`, {
      method: "POST",
      body: JSON.stringify(title ? { title } : {}),
    }),
  renameChatSession: (notebookId: string, sessionId: string, title: string) =>
    request<ChatSession>(
      `/notebooks/${encodeURIComponent(notebookId)}/chat-sessions/${encodeURIComponent(sessionId)}`,
      { method: "PATCH", body: JSON.stringify({ title }) },
    ),
  deleteChatSession: (notebookId: string, sessionId: string) =>
    request<void>(
      `/notebooks/${encodeURIComponent(notebookId)}/chat-sessions/${encodeURIComponent(sessionId)}`,
      { method: "DELETE" },
    ),
  chatUrl: (notebookId: string) => `/api/notebooks/${encodeURIComponent(notebookId)}/chat`,

  // ---- nguồn
  listSources: (notebookId: string) => request<Source[]>(`/notebooks/${encodeURIComponent(notebookId)}/sources`),
  uploadSources: (notebookId: string, files: File[]) => {
    const form = new FormData();
    for (const f of files) form.append("files", f, f.name);
    return request<UploadResult>(`/notebooks/${encodeURIComponent(notebookId)}/sources/upload`, { method: "POST", body: form });
  },
  addTextSource: (notebookId: string, body: { text: string; title?: string | null }) =>
    request<Source>(`/notebooks/${encodeURIComponent(notebookId)}/sources/text`, { method: "POST", body: JSON.stringify(body) }),
  addUrlSource: (notebookId: string, url: string) =>
    request<Source>(`/notebooks/${encodeURIComponent(notebookId)}/sources/url`, { method: "POST", body: JSON.stringify({ url }) }),
  setSourcesEnabled: (notebookId: string, enabled: boolean, sourceIds?: string[]) =>
    request<Source[]>(`/notebooks/${encodeURIComponent(notebookId)}/sources/enabled`, {
      method: "PATCH",
      body: JSON.stringify({ enabled, source_ids: sourceIds ?? null }),
    }),
  listFolders: (notebookId: string) => request<SourceFolder[]>(`/notebooks/${encodeURIComponent(notebookId)}/folders`),
  createFolder: (notebookId: string, name: string) =>
    request<SourceFolder>(`/notebooks/${encodeURIComponent(notebookId)}/folders`, {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  updateFolder: (notebookId: string, folderId: string, body: { name?: string; position?: number }) =>
    request<SourceFolder[]>(`/notebooks/${encodeURIComponent(notebookId)}/folders/${encodeURIComponent(folderId)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deleteFolder: (notebookId: string, folderId: string) =>
    request<void>(`/notebooks/${encodeURIComponent(notebookId)}/folders/${encodeURIComponent(folderId)}`, {
      method: "DELETE",
    }),
  setSourceFolders: (notebookId: string, sourceId: string, folderIds: string[]) =>
    request<SourceFolder[]>(
      `/notebooks/${encodeURIComponent(notebookId)}/sources/${encodeURIComponent(sourceId)}/folders`,
      { method: "PUT", body: JSON.stringify({ folder_ids: folderIds }) },
    ),
  updateSource: (id: string, body: { title?: string; enabled?: boolean }) =>
    request<Source>(`/sources/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteSource: (id: string) => request<void>(`/sources/${encodeURIComponent(id)}`, { method: "DELETE" }),
  reprocessSource: (id: string) =>
    request<Source>(`/sources/${encodeURIComponent(id)}/reprocess`, { method: "POST" }),
  freeSourceOriginal: (id: string) =>
    request<Source>(`/sources/${encodeURIComponent(id)}/free-original`, { method: "POST" }),
  storage: () => request<StorageInfo>("/storage"),
  setKeepOriginals: (keep: boolean) =>
    request<StorageInfo>("/storage/settings", { method: "PUT", body: JSON.stringify({ keep_originals: keep }) }),
  setCompactVectors: (on: boolean) =>
    request<StorageInfo>("/storage/settings", { method: "PUT", body: JSON.stringify({ compact_vectors: on }) }),
  freeOriginals: (notebookId?: string) =>
    request<{ freed_count: number; freed_bytes: number }>("/storage/free", {
      method: "POST",
      body: JSON.stringify({ notebook_id: notebookId ?? null }),
    }),
  storageCleanup: (keys: CleanupKey[]) =>
    request<CleanupResult>("/storage/cleanup", { method: "POST", body: JSON.stringify({ keys }) }),
  sourceContent: (id: string) => request<SourceContent>(`/sources/${encodeURIComponent(id)}/content`),
  getChunk: (id: number) => request<ChunkDetail>(`/chunks/${id}`),
  indexStatus: (notebookId: string) =>
    request<IndexStatus>(`/notebooks/${encodeURIComponent(notebookId)}/index-status`),
  embeddingOptions: (notebookId: string) =>
    request<EmbeddingOption[]>(`/notebooks/${encodeURIComponent(notebookId)}/embeddings`),
  setNotebookEmbedding: (notebookId: string, embedding: string | null) =>
    request<IndexStatus>(`/notebooks/${encodeURIComponent(notebookId)}/embedding`, {
      method: "PUT",
      body: JSON.stringify({ embedding }),
    }),

  // ---- Cài đặt → Đọc hiểu nguồn (embedding)
  embeddingSettings: () => request<EmbeddingSettings>("/settings/embedding"),
  setEmbeddingKey: (providerId: string, key: string) =>
    request<EmbeddingKeyResult>(`/settings/embedding/${encodeURIComponent(providerId)}/key`, {
      method: "PUT",
      body: JSON.stringify({ key }),
    }),
  deleteEmbeddingKey: (providerId: string) =>
    request<EmbeddingKeyResult>(`/settings/embedding/${encodeURIComponent(providerId)}/key`, { method: "DELETE" }),
  setNewNotebookEmbedding: (embedding: string | null) =>
    request<EmbeddingSettings>("/settings/embedding/new-notebooks", {
      method: "PUT",
      body: JSON.stringify({ embedding }),
    }),
  setRerank: (rerank: string | null) =>
    request<RerankResult>("/settings/embedding/rerank", {
      method: "PUT",
      body: JSON.stringify({ rerank }),
    }),
  embeddingStorage: () => request<EmbeddingStorageItem[]>("/settings/embedding/storage"),
  deleteEmbeddingStorage: (key: string) =>
    request<EmbeddingStorageItem[]>(`/settings/embedding/storage?key=${encodeURIComponent(key)}`, { method: "DELETE" }),

  // ---- ghi chú
  listNotes: (notebookId: string) => request<Note[]>(`/notebooks/${encodeURIComponent(notebookId)}/notes`),
  createNote: (notebookId: string, body: { title?: string; content?: string }) =>
    request<Note>(`/notebooks/${encodeURIComponent(notebookId)}/notes`, { method: "POST", body: JSON.stringify(body) }),
  updateNote: (id: string, body: { title?: string; content?: string }) =>
    request<Note>(`/notes/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteNote: (id: string) => request<void>(`/notes/${encodeURIComponent(id)}`, { method: "DELETE" }),
  audioOptions: () => request<AudioOptions>("/studio/audio"),
  studioLang: (notebookId: string) => request<StudioLang>(`/notebooks/${encodeURIComponent(notebookId)}/studio/lang`),
  // <audio> / tải về không gửi được header: vé mở khoá notebook (nếu có) đi theo tham số ?unlock=.
  noteAudioUrl: (id: string, download = false) =>
    withUnlock(`/api/notes/${encodeURIComponent(id)}/audio${download ? "?download=true" : ""}`),
  redoNoteAudio: (id: string, body: { tts_model?: string; voices?: Record<string, string> } = {}) =>
    request<Note>(`/notes/${encodeURIComponent(id)}/audio`, { method: "POST", body: JSON.stringify(body) }),
  /** Giao diện có sẵn của Bản trình bày (màu, phông) để vẽ bản xem trước. */
  deckThemes: () => request<{ presets: DeckTheme[]; default: DeckThemeId }>("/studio/deck-themes"),
  /** Đổi giao diện của một Bản trình bày; Tuỳ chỉnh với mô tả mới thì AI thiết kế lại (tốn một lần gọi nhỏ). */
  setDeckTheme: (id: string, body: { theme: DeckThemeId; prompt?: string | null; model?: string | null }) =>
    request<Note>(`/notes/${encodeURIComponent(id)}/deck-theme`, { method: "PUT", body: JSON.stringify(body) }),
  searchAll: (query: string, topK = 40) =>
    request<GlobalSearchResponse>("/search", { method: "POST", body: JSON.stringify({ query, top_k: topK }) }),
  listPromptTemplates: () => request<PromptTemplate[]>("/prompt-templates"),
  getAutoTemplate: (notebookId: string) =>
    request<AutoTemplate>(`/notebooks/${encodeURIComponent(notebookId)}/auto-template`),
  setAutoTemplate: (notebookId: string, templateId: string | null) =>
    request<AutoTemplate>(`/notebooks/${encodeURIComponent(notebookId)}/auto-template`, {
      method: "PUT",
      body: JSON.stringify({ template_id: templateId }),
    }),
  createPromptTemplate: (body: PromptTemplateInput) =>
    request<PromptTemplate>("/prompt-templates", { method: "POST", body: JSON.stringify(body) }),
  updatePromptTemplate: (id: string, body: PromptTemplateInput) =>
    request<PromptTemplate>(`/prompt-templates/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(body) }),
  deletePromptTemplate: (id: string) =>
    request<void>(`/prompt-templates/${encodeURIComponent(id)}`, { method: "DELETE" }),
  studioUrl: (notebookId: string, task: string) =>
    `/api/notebooks/${encodeURIComponent(notebookId)}/studio/${encodeURIComponent(task)}`,
  /** Tải ghi chú: .md / .txt / .docx (mọi ghi chú), .pptx (chỉ Bản trình bày). */
  noteExportUrl: (id: string, format: NoteExportFormat = "md") =>
    withUnlock(`/api/notes/${encodeURIComponent(id)}/export.${format}`),
  saveMessageAsNote: (messageId: string) =>
    request<Note>(`/messages/${encodeURIComponent(messageId)}/save-as-note`, { method: "POST" }),

  // ---- chi phí, ngân sách
  /** range: "24h" (24 giờ gần nhất, theo giờ) hoặc số ngày. */
  usage: (range: UsageRange = 30) =>
    request<UsageSummary>(range === "24h" ? "/usage?hours=24" : `/usage?days=${range}`),
  budget: () => request<BudgetStatus>("/budget"),
  updateBudget: (body: BudgetUpdate) =>
    request<BudgetStatus>("/budget", { method: "PUT", body: JSON.stringify(body) }),

  // ---- sao lưu, xuất / nhập notebook
  listBackups: () => request<{ folder: string; backups: BackupInfo[] }>("/backups"),
  createBackup: () => request<BackupInfo & { folder: string }>("/backups", { method: "POST" }),
  backupUrl: (name: string) => `/api/backups/${encodeURIComponent(name)}`,
  deleteBackup: (name: string) =>
    request<{ freed_bytes: number; backups: BackupInfo[] }>(`/backups/${encodeURIComponent(name)}`, { method: "DELETE" }),
  deleteAllBackups: () => request<{ freed_bytes: number; backups: BackupInfo[] }>("/backups", { method: "DELETE" }),
  notebookExportUrl: (id: string) => withUnlock(`/api/notebooks/${encodeURIComponent(id)}/export.zip`),
  importNotebook: (file: File) => {
    const form = new FormData();
    form.append("file", file, file.name);
    return request<{ notebook_id: string }>("/notebooks/import", { method: "POST", body: form });
  },
};
