/**
 * Nhãn định dạng trong kết quả Studio do AI viết. Kết quả viết theo "Ngôn ngữ trả lời" của notebook (Việt / Anh /
 * Pháp): backend/app/studio/prompts.py (WORDS) và studio/audio.py (HOST_NAMES). Bộ đọc ở đây nhận nhãn của MỌI ngôn
 * ngữ, kể cả nhãn tiếng Việt cũ - ghi chú đã lưu từ các bản trước vẫn đọc được. Đổi / thêm nhãn: chỉ THÊM chữ mới.
 *
 *   Bài kiểm tra  vi "### Câu 1. …"     "**Đáp án:** B"   "**Giải thích:** …"
 *                 en "### Question 1. …" "**Answer:** B"    "**Explanation:** …"
 *                 fr "### Question 1. …" "**Réponse :** B"  "**Explication :** …"
 *   Thẻ ghi nhớ   vi "### Thẻ 1"   "**Hỏi:** …"       "**Đáp:** …"
 *                 en "### Card 1"  "**Question:** …"  "**Answer:** …"
 *                 fr "### Fiche 1" "**Question :** …" "**Réponse :** …"
 *   Podcast       Minh / Lan, James / Emma, Hugo / Léa
 *
 * Tiếng Pháp có dấu cách (thường hoặc không ngắt) trước dấu hai chấm: mọi chỗ dùng \s* trước ":".
 */

/** Tách bài kiểm tra thành từng câu: "### Câu 3." / "### Question 3 :" (nhóm 1 = số câu). */
export const QUIZ_SPLIT = /^#{2,4}\s*(?:Câu(?:[ \t]+hỏi)?|Question|Q)\s*(\d+)\s*[.:)\-–]?\s*/im;

/** Đếm tiêu đề câu khi bài kiểm tra đang được viết (thanh tiến trình). */
export const QUIZ_COUNT = /#{2,4}\s*(?:Câu|Question|Q)\s*(\d+)/gi;

/** Dòng đáp án: "**Đáp án:** B", "**Answer:** B", "**Réponse :** B" (nhóm 1 = chữ cái). */
export const QUIZ_ANSWER =
  /^\*{0,2}(?:Đáp án(?: đúng)?|(?:Correct |Right )?Answer|(?:Bonne )?R[ée]ponse(?: correcte)?)\s*:?\*{0,2}\s*:?\s*\*{0,2}([ABCD])\b/i;

/** Dòng giải thích: "**Giải thích:** …", "**Explanation:** …", "**Explication :** …" (nhóm 1 = phần còn lại). */
export const QUIZ_EXPLAIN = /^\*{0,2}(?:Giải thích|Explanation|Explication)\s*:?\*{0,2}\s*:?\s*(.*)$/i;

/** Tách thẻ ghi nhớ: "### Thẻ 1" / "### Card 1" / "### Fiche 1" (nhóm 1 = số thẻ). */
export const CARD_SPLIT = /^#{2,4}\s*(?:Thẻ|Card|Carte|Fiche|Flashcard)\s*(\d+)[^\n]*$/im;

/** Đếm tiêu đề thẻ khi đang viết. */
export const CARD_COUNT = /#{2,4}\s*(?:Thẻ|Card|Carte|Fiche|Flashcard)\s*(\d+)/gi;

/**
 * Hai mặt của thẻ: "**Hỏi:** … **Đáp:** …", "**Question:** … **Answer:** …", "**Question :** … **Réponse :** …"
 * (nhóm 1 = mặt trước, nhóm 2 = mặt sau). Nhãn một chữ (Q / A / R) phải có dấu hai chấm để không nhầm chữ in đậm.
 */
export const CARD_SIDES =
  /\*\*\s*(?:(?:Hỏi|Mặt trước|Question|Front|Recto)\s*:?\s*\*\*\s*:?|Q\s*(?::\s*\*\*|\*\*\s*:))\s*([\s\S]*?)\*\*\s*(?:(?:Đáp|Mặt sau|Answer|Back|R[ée]ponse|Verso)\s*:?\s*\*\*\s*:?|[AR]\s*(?::\s*\*\*|\*\*\s*:))\s*([\s\S]*)/i;

/** Đầu một lượt lời trong kịch bản podcast: "Minh: …", "**Emma:** …", "Léa : …" (nhóm 1 = tên người nói). */
export const SPEAKER = /^[*_]*\s*(Minh|Lan|James|Emma|Hugo|L[ée]a)\s*[*_]*\s*:\s*[*_]*\s*/i;
