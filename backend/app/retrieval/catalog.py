"""Danh sách bộ đọc hiểu (embedding) chọn được: hãng, model, giá, số chiều, cách kích hoạt.

- Gemini, OpenAI, OpenRouter dùng CHUNG key với nhà cung cấp chat (nhập ở Cài đặt → AI & API key).
- Voyage AI, Cohere, Jina AI chỉ dùng để đọc hiểu: key riêng (VOYAGE_API_KEY, COHERE_API_KEY, JINA_API_KEY
  trong backend/.env, nhập được trên web).
- `dim` = số chiều vector lưu lại. Các model đều hỗ trợ cắt ngắn (Matryoshka): chọn 1024 (768 với Gemini,
  OpenAI Small để giữ vector đã có) - gần bằng bản đầy đủ về chất lượng mà nhẹ khi tìm trên máy yếu.
  `truncate` = API không nhận tham số số chiều, app tự cắt vector rồi chuẩn hoá lại.
- Đổi `dim`/model thì định danh vector đổi -> sổ tay dùng bộ đó phải đọc lại (vector cũ vẫn giữ).
- `contextual` = "đọc theo ngữ cảnh": mỗi đoạn được mã hoá CÙNG các đoạn liền trước / sau của tài liệu
  (gửi theo nhóm đoạn liền nhau), nên vector của đoạn "hiểu" được nó thuộc phần nào, đang bàn về điều gì -
  hợp với tài liệu dài nhiều chương / nhiều mục (giáo trình, sách, báo cáo, luận văn, văn bản luật...). Câu
  hỏi vẫn mã hoá riêng như thường.

Giá (USD / 1 triệu token) và tên model tra ngày 16/12/2026 trên trang chính thức của hãng (Jina: giá
gói token, tham khảo). Giá đổi nhanh - kiểm tra lại trước khi sửa.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..i18n import N_, tr
from . import local_embed, onnx_models

LOCAL = "local"
ONNX = onnx_models.ONNX


@dataclass(frozen=True)
class EmbedProvider:
    id: str
    label: str
    key_env: str
    base_url: str               # gốc API; đổi được bằng <ID>_BASE_URL trong backend/.env
    shared: bool = False        # dùng chung key với nhà cung cấp chat (nhập ở mục AI & API key)
    key_url: str | None = None  # nơi tạo key
    note: str | None = None     # lưu ý hiện dưới tên hãng


@dataclass(frozen=True)
class EmbedModel:
    provider: str
    model: str
    label: str
    dim: int                     # số chiều vector lưu lại
    price_per_m: float | None    # USD / 1 triệu token; None = miễn phí (chạy trên máy)
    max_tokens: int              # độ dài tối đa model đọc được trong một lần
    truncate: bool = False       # API không nhận tham số số chiều: tự cắt vector (Matryoshka) rồi chuẩn hoá
    note: str | None = None
    contextual: bool = False     # đọc theo ngữ cảnh: mã hoá đoạn cùng các đoạn liền kề của tài liệu

    @property
    def spec(self) -> str:
        return LOCAL if self.provider == LOCAL else f"{self.provider}:{self.model}"


PROVIDERS: dict[str, EmbedProvider] = {p.id: p for p in (
    EmbedProvider("gemini", "Gemini", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com", shared=True,
                  key_url="https://aistudio.google.com/apikey"),
    EmbedProvider("openai", "OpenAI", "OPENAI_API_KEY", "https://api.openai.com", shared=True,
                  key_url="https://platform.openai.com/api-keys"),
    EmbedProvider("openrouter", "OpenRouter", "OPENROUTER_API_KEY", "https://openrouter.ai/api/v1", shared=True,
                  key_url="https://openrouter.ai/settings/keys",
                  note=N_("Model miễn phí (:free) bị giới hạn số lượt gọi mỗi ngày và có thể cần bật cho phép lưu "
                          "dữ liệu trong cài đặt quyền riêng tư của OpenRouter.")),
    EmbedProvider("voyage", "Voyage AI", "VOYAGE_API_KEY", "https://api.voyageai.com/v1",
                  key_url="https://dashboard.voyageai.com/organization/api-keys",
                  note=N_("200 triệu token đầu của mỗi model Voyage 4 được miễn phí. Chưa thêm phương thức thanh "
                          "toán thì bị giới hạn tốc độ thấp (đọc chậm hơn, app tự chờ rồi đọc tiếp). Dùng key tạo ở "
                          "trang của Voyage AI (key tạo trong MongoDB Atlas không dùng được ở đây).")),
    EmbedProvider("cohere", "Cohere", "COHERE_API_KEY", "https://api.cohere.com",
                  key_url="https://dashboard.cohere.com/api-keys",
                  note=N_("Key dùng thử (Trial) miễn phí nhưng giới hạn tốc độ và không dùng cho mục đích "
                          "thương mại.")),
    EmbedProvider("jina", "Jina AI", "JINA_API_KEY", "https://api.jina.ai/v1",
                  key_url="https://jina.ai/api-dashboard/key-manager",
                  note=N_("Key mới được tặng sẵn một lượng token miễn phí; sau đó mua thêm theo gói token.")),
)}

CATALOG: tuple[EmbedModel, ...] = (
    EmbedModel(LOCAL, local_embed.MODEL_NAME, local_embed.LABEL, local_embed.DIM, None, local_embed.MAX_TOKENS),
    *(EmbedModel(ONNX, m.id, m.label, m.dim, None, m.context_tokens, note=m.note)
      for m in onnx_models.MODELS if m.kind == "embed"),
    EmbedModel("gemini", "gemini-embedding-2", "Gemini Embedding 2", 768, 0.20, 8192,
               note=N_("Đọc tiếng Việt tốt nhất trong các API trả phí (bảng xếp hạng cộng đồng). "
                       "Có gói miễn phí.")),
    EmbedModel("openai", "text-embedding-3-large", "OpenAI Embedding 3 Large", 1024, 0.13, 8192),
    EmbedModel("openai", "text-embedding-3-small", "OpenAI Embedding 3 Small", 768, 0.02, 8192),
    EmbedModel("voyage", "voyage-4-large", "Voyage 4 Large", 1024, 0.12, 32000),
    EmbedModel("voyage", "voyage-4", "Voyage 4", 1024, 0.06, 32000),
    EmbedModel("voyage", "voyage-4-lite", "Voyage 4 Lite", 1024, 0.02, 32000),
    EmbedModel("voyage", "voyage-context-4", N_("Voyage Context 4 (đọc theo ngữ cảnh)"), 1024, 0.12, 32000,
               contextual=True,
               note=N_("Mỗi đoạn được hiểu cùng các đoạn xung quanh trong cùng tài liệu: hợp với tài liệu dài "
                       "nhiều chương, nhiều mục (biết đoạn thuộc phần nào, đang bàn về điều gì).")),
    EmbedModel("cohere", "embed-v5.0-pro", "Cohere Embed 5 Pro", 1024, 0.12, 128000),
    EmbedModel("cohere", "embed-v5.0-fast", "Cohere Embed 5 Fast", 1024, 0.08, 128000),
    EmbedModel("jina", "jina-embeddings-v5-text-small", "Jina Embeddings v5 Small", 1024, 0.05, 32768),
    EmbedModel("openrouter", "nvidia/nemotron-3.5-embed-8b:free", N_("NVIDIA Nemotron 3.5 Embed 8B (miễn phí)"),
               1024, 0.0, 32768, truncate=True,
               note=N_("Miễn phí qua OpenRouter, đọc tiếng Việt rất tốt (bảng xếp hạng cộng đồng).")),
    EmbedModel("openrouter", "qwen/qwen3-embedding-8b", "Qwen3 Embedding 8B", 1024, 0.01, 32768, truncate=True),
    EmbedModel("openrouter", "perplexity/pplx-embed-v2-context-0.6b",
               N_("Perplexity Embed v2 Context (đọc theo ngữ cảnh)"), 1024, 0.02, 32000, truncate=True, contextual=True,
               note=N_("Đọc theo ngữ cảnh, rất rẻ; đọc tiếng Việt tốt (bảng xếp hạng cộng đồng).")),
)

# Model mặc định khi EMBEDDING_PROVIDER chọn thẳng một hãng mà không đặt EMBEDDING_MODEL.
DEFAULT_MODELS = {"gemini": "gemini-embedding-2", "openai": "text-embedding-3-small"}
DEFAULT_DIM = 768

# Câu dẫn cho câu hỏi (model cần hướng dẫn nhiệm vụ, theo tài liệu của model). Đoạn tài liệu thì không.
QUERY_INSTRUCTIONS = {
    "qwen/qwen3-embedding-8b": "Instruct: Given a question, retrieve passages from the user's documents "
                               "that answer the question\nQuery: ",
}


def find(spec: str) -> EmbedModel | None:
    return next((m for m in CATALOG if m.spec == spec), None)


def find_model(provider: str, model: str) -> EmbedModel | None:
    return next((m for m in CATALOG if m.provider == provider and m.model == model), None)


def provider_label(pid: str) -> str:
    if pid in (LOCAL, ONNX):
        return tr("Trên máy")
    p = PROVIDERS.get(pid)
    return p.label if p else pid


__all__ = ["CATALOG", "DEFAULT_DIM", "DEFAULT_MODELS", "LOCAL", "ONNX", "PROVIDERS", "QUERY_INSTRUCTIONS", "EmbedModel",
           "EmbedProvider", "find", "find_model", "provider_label"]
