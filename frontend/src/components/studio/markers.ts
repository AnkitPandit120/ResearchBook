/**
 * Nhãn định dạng trong kết quả Studio do AI viết. Kết quả viết theo "Ngôn ngữ trả lời" của notebook (Việt / Anh /
 * Pháp / Trung / Tây Ban Nha / Đức): backend/app/studio/prompts.py (WORDS) và studio/audio.py (HOST_NAMES). Bộ đọc ở
 * đây nhận nhãn của MỌI ngôn ngữ, kể cả nhãn tiếng Việt cũ - ghi chú đã lưu từ các bản trước vẫn đọc được. Đổi /
 * thêm nhãn: chỉ THÊM chữ mới.
 *
 *   Bài kiểm tra  vi "### Câu 1. …"     "**Đáp án:** B"   "**Giải thích:** …"
 *                 en "### Question 1. …" "**Answer:** B"    "**Explanation:** …"
 *                 fr "### Question 1. …" "**Réponse :** B"  "**Explication :** …"
 *                 zh "### 第 1 题：…"     "**答案：** B"      "**解析：** …"
 *                 es "### Pregunta 1. …" "**Respuesta:** B" "**Explicación:** …"
 *                 de "### Frage 1. …"    "**Antwort:** B"   "**Erklärung:** …"
 *   Thẻ ghi nhớ   vi "### Thẻ 1"   "**Hỏi:** …"       "**Đáp:** …"
 *                 en "### Card 1"  "**Question:** …"  "**Answer:** …"
 *                 fr "### Fiche 1" "**Question :** …" "**Réponse :** …"
 *                 zh "### 卡片 1" "**问：** …"        "**答：** …"
 *                 es "### Tarjeta 1" "**Pregunta:** …" "**Respuesta:** …"
 *                 de "### Karte 1"   "**Frage:** …"    "**Antwort:** …"
 *   Podcast       Minh / Lan, James / Emma, Hugo / Léa, 小明 / 小雅, Carlos / Lucía, Jonas / Lena
 *
 * Tiếng Pháp có dấu cách (thường hoặc không ngắt) trước dấu hai chấm: mọi chỗ dùng \s* trước ":". Tiếng Trung dùng
 * dấu hai chấm toàn khổ "：": mọi chỗ nhận cả hai ([:：]).
 */

/**
 * Tách bài kiểm tra thành từng câu: "### Câu 3." / "### Question 3 :" / "### 第 3 题：" / "### Pregunta 3." /
 * "### Frage 3." (nhóm 1 = số câu; tiếng Trung: số nằm giữa "第" và "题").
 */
export const QUIZ_SPLIT =
  /^#{2,4}\s*(?:Câu(?:[ \t]+hỏi)?|Question|Pregunta|Frage|Aufgabe|Q|第|问题|題目|题目|题)\s*(\d+)\s*(?:题|題|道)?\s*[.:)\-–：。、．]?\s*/im;

/** Đếm tiêu đề câu khi bài kiểm tra đang được viết (thanh tiến trình). */
export const QUIZ_COUNT = /#{2,4}\s*(?:Câu|Question|Pregunta|Frage|Aufgabe|Q|第|问题|题目|题)\s*(\d+)/gi;

/**
 * Dòng đáp án: "**Đáp án:** B", "**Answer:** B", "**Réponse :** B", "**答案：** B", "**Respuesta:** B", "**Antwort:** B"
 * (nhóm 1 = chữ cái).
 */
export const QUIZ_ANSWER =
  /^\*{0,2}(?:Đáp án(?: đúng)?|(?:Correct |Right )?Answer|(?:Bonne )?R[ée]ponse(?: correcte)?|(?:正确)?答案|Respuesta(?: correcta)?|(?:Richtige |Korrekte )?Antwort|L[öo]sung)\s*[:：]?\*{0,2}\s*[:：]?\s*\*{0,2}([ABCD])\b/i;

/**
 * Dòng giải thích: "**Giải thích:** …", "**Explanation:** …", "**Explication :** …", "**解析：** …", "**Explicación:** …",
 * "**Erklärung:** …".
 */
export const QUIZ_EXPLAIN =
  /^\*{0,2}(?:Giải thích|Explanation|Explication|Explicaci[óo]n|Erkl[äa]rung|Begr[üu]ndung|解析|解释|說明|说明)\s*[:：]?\*{0,2}\s*[:：]?\s*(.*)$/i;

/**
 * Tách thẻ ghi nhớ: "### Thẻ 1" / "### Card 1" / "### Fiche 1" / "### 卡片 1" / "### Tarjeta 1" / "### Karte 1" (nhóm 1 =
 * số thẻ).
 */
export const CARD_SPLIT =
  /^#{2,4}\s*(?:Thẻ|Card|Carte|Fiche|Flashcard|Tarjeta|Lernkarte|Karteikarte|Karte|卡片|闪卡|卡)\s*(\d+)[^\n]*$/im;

/** Đếm tiêu đề thẻ khi đang viết. */
export const CARD_COUNT = /#{2,4}\s*(?:Thẻ|Card|Carte|Fiche|Flashcard|Tarjeta|Lernkarte|Karteikarte|Karte|卡片|闪卡|卡)\s*(\d+)/gi;

/**
 * Hai mặt của thẻ: "**Hỏi:** … **Đáp:** …", "**Question:** … **Answer:** …", "**Question :** … **Réponse :** …",
 * "**问：** … **答：** …", "**Pregunta:** … **Respuesta:** …", "**Frage:** … **Antwort:** …" (nhóm 1 = mặt trước,
 * nhóm 2 = mặt sau). Nhãn một chữ (Q / A / R) phải có dấu hai chấm để không nhầm chữ in đậm.
 */
export const CARD_SIDES =
  /\*\*\s*(?:(?:Hỏi|Mặt trước|Question|Front|Recto|Pregunta|Anverso|Frage|Vorderseite|问题|問題|问|問|正面)\s*[:：]?\s*\*\*\s*[:：]?|Q\s*(?:[:：]\s*\*\*|\*\*\s*[:：]))\s*([\s\S]*?)\*\*\s*(?:(?:Đáp|Mặt sau|Answer|Back|R[ée]ponse|Verso|Respuesta|Reverso|Antwort|R[üu]ckseite|答案|答|背面)\s*[:：]?\s*\*\*\s*[:：]?|[AR]\s*(?:[:：]\s*\*\*|\*\*\s*[:：]))\s*([\s\S]*)/i;

/** Đầu một lượt lời trong kịch bản podcast: "Minh: …", "**Emma:** …", "Léa : …", "小明：…" (nhóm 1 = tên người nói). */
export const SPEAKER =
  /^[*_]*\s*(Minh|Lan|James|Emma|Hugo|L[ée]a|小明|小雅|Carlos|Luc[íi]a|Jonas|Lena)\s*[*_]*\s*[:：]\s*[*_]*\s*/i;
