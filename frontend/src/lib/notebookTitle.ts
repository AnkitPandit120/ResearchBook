import { N, t } from "../i18n";

/**
 * Tên máy chủ lưu khi tạo notebook mà không đặt tên. Tính năng tự đặt tên (backend/app/services/autotitle.py)
 * so khớp ĐÚNG chuỗi tiếng Việt này, nên khi lưu / so sánh luôn dùng nguyên văn; chỉ dịch lúc hiển thị (nbTitle).
 */
export const UNTITLED_NOTEBOOK = N("Notebook chưa đặt tên");

/** Tên notebook để hiển thị: tên mặc định thì dịch theo ngôn ngữ đang chọn, tên người dùng đặt giữ nguyên. */
export function nbTitle(title: string): string;
export function nbTitle(title: string | null | undefined): string | null | undefined;
export function nbTitle(title: string | null | undefined): string | null | undefined {
  return title === UNTITLED_NOTEBOOK ? t(UNTITLED_NOTEBOOK) : title;
}
