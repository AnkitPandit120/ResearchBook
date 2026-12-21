# i18n-ignore-file: prompt gửi cho AI; tên và mô tả mẫu bọc N_() và dịch lúc trả về bằng tr()
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from ..i18n import N_, tr

NAME_MAX = 120
DESCRIPTION_MAX = 300
PROMPT_MAX = 8000
BUILTIN_PREFIX = "builtin-"


@dataclass(frozen=True)
class PromptTemplate:
    id: str
    name: str
    description: str
    prompt: str
    builtin: bool = False
    created_at: str | None = None
    updated_at: str | None = None

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": tr(self.name) if self.builtin else self.name,
            "description": tr(self.description) if self.builtin else self.description,
            "prompt": self.prompt,
            "builtin": self.builtin,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def display_name(self) -> str:
        return tr(self.name) if self.builtin else self.name


BUILTINS: tuple[PromptTemplate, ...] = (
    PromptTemplate(
        id="builtin-paper",
        name=N_("Phân tích bài báo khoa học"),
        description=N_("Mục tiêu, đóng góp, phương pháp, kết quả chính, ý nghĩa và hạn chế"),
        prompt=(
            "Phân tích tài liệu như một bài báo khoa học / báo cáo nghiên cứu. Trình bày theo đúng các mục sau, "
            "mỗi mục là tiêu đề cấp 3 (###):\n"
            "1. Mục tiêu nghiên cứu: câu hỏi hoặc mục tiêu chính (1-2 câu).\n"
            "2. Đóng góp: 2-4 gạch đầu dòng về điều mới mà tài liệu mang lại.\n"
            "3. Phương pháp: dữ liệu, cách làm, điểm mạnh hoặc điểm mới của phương pháp.\n"
            "4. Kết quả chính: 3-5 gạch đầu dòng, giữ nguyên số liệu quan trọng.\n"
            "5. Ý nghĩa: tác động tới lĩnh vực hoặc ứng dụng thực tế.\n"
            "6. Hạn chế và hướng mở: những điểm tác giả thừa nhận hoặc người đọc nên lưu ý.\n"
            "Nếu tài liệu không phải bài nghiên cứu, vẫn giữ các mục và ghi rõ mục nào không có thông tin."
        ),
        builtin=True,
    ),
    PromptTemplate(
        id="builtin-takeaways",
        name=N_("Ý chính cần nhớ"),
        description=N_("10 ý quan trọng nhất, mỗi ý một câu ngắn kèm trích dẫn"),
        prompt=(
            "Rút ra tối đa 10 ý quan trọng nhất cần nhớ từ các nguồn, xếp từ quan trọng nhất trở xuống. "
            "Mỗi ý là một gạch đầu dòng: câu đầu in đậm nêu ý, câu sau giải thích ngắn vì sao ý đó quan trọng. "
            "Không lặp ý, không viết mở đầu hay kết luận."
        ),
        builtin=True,
    ),
    PromptTemplate(
        id="builtin-concepts",
        name=N_("Thuật ngữ và khái niệm"),
        description=N_("Bảng thuật ngữ quan trọng kèm định nghĩa theo nguồn"),
        prompt=(
            "Lập bảng Markdown các thuật ngữ / khái niệm quan trọng trong nguồn với 3 cột: Thuật ngữ, "
            "Định nghĩa theo nguồn, Ví dụ hoặc ngữ cảnh. Sắp xếp theo thứ tự chữ cái. "
            "Chỉ dùng định nghĩa có trong nguồn; khái niệm nguồn không định nghĩa rõ thì ghi \"(nguồn không định nghĩa)\"."
        ),
        builtin=True,
    ),
    PromptTemplate(
        id="builtin-critique",
        name=N_("Phản biện lập luận"),
        description=N_("Luận điểm chính, bằng chứng, chỗ yếu và câu hỏi phản biện"),
        prompt=(
            "Đọc nguồn với tư cách người phản biện. Trình bày theo các mục (###):\n"
            "1. Luận điểm chính: tác giả muốn chứng minh điều gì.\n"
            "2. Bằng chứng: những dữ kiện, số liệu, lập luận được dùng để ủng hộ.\n"
            "3. Điểm mạnh: phần lập luận chặt chẽ, thuyết phục.\n"
            "4. Điểm yếu: giả định chưa được chứng minh, khoảng trống bằng chứng, mâu thuẫn hoặc khái quát hoá quá mức. "
            "Phần nhận định của bạn (không có trong nguồn) phải nói rõ là nhận định.\n"
            "5. Câu hỏi phản biện: 3-5 câu hỏi sắc bén để kiểm tra lại lập luận."
        ),
        builtin=True,
    ),
    PromptTemplate(
        id="builtin-questions",
        name=N_("Câu hỏi nghiên cứu mở"),
        description=N_("Các câu hỏi chưa được trả lời và hướng tìm hiểu tiếp"),
        prompt=(
            "Dựa trên nguồn, đề xuất 5-8 câu hỏi nghiên cứu hoặc câu hỏi tìm hiểu tiếp mà nguồn CHƯA trả lời trọn vẹn. "
            "Với mỗi câu hỏi: in đậm câu hỏi, sau đó 1-2 câu giải thích vì sao câu hỏi này đáng tìm hiểu, dẫn tới "
            "phần nguồn gợi ra nó bằng trích dẫn [số], và gợi ý ngắn cách có thể tìm câu trả lời."
        ),
        builtin=True,
    ),
)

_BY_ID = {t.id: t for t in BUILTINS}


def _row(r: sqlite3.Row) -> PromptTemplate:
    return PromptTemplate(id=r["id"], name=r["name"], description=r["description"] or "", prompt=r["prompt"],
                          created_at=r["created_at"], updated_at=r["updated_at"])


def list_templates(conn: sqlite3.Connection) -> list[PromptTemplate]:
    rows = conn.execute(
        "SELECT id, name, description, prompt, created_at, updated_at FROM prompt_templates"
        " ORDER BY name COLLATE NOCASE, created_at"
    ).fetchall()
    return [*(_row(r) for r in rows), *BUILTINS]


def get_template(conn: sqlite3.Connection, template_id: str) -> PromptTemplate | None:
    if template_id in _BY_ID:
        return _BY_ID[template_id]
    r = conn.execute(
        "SELECT id, name, description, prompt, created_at, updated_at FROM prompt_templates WHERE id = ?",
        (template_id,),
    ).fetchone()
    return _row(r) if r else None
