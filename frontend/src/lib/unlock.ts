/**
 * Vé mở khoá notebook có mật khẩu (máy chủ cấp sau khi nhập đúng mật khẩu).
 *
 * - Lưu trong sessionStorage: chỉ tab này dùng được, đóng tab là mất (tab khác phải nhập lại).
 *   Tải lại trang (F5) khi đang ở trong notebook thì không phải nhập lại.
 * - Gửi kèm mọi request API trong header X-Notebook-Key (tải file: tham số ?unlock=...).
 * - Rời notebook (về trang đầu, mở notebook khác) -> khoá lại ngay: xem NotebookLockGuard.
 */

const KEY = "rb-unlock";
export const UNLOCK_HEADER = "X-Notebook-Key";
/** Phát ra khi máy chủ trả 423 (vé hết hạn, máy chủ vừa khởi động lại...). */
export const LOCKED_EVENT = "rb-notebook-locked";

let memory: Record<string, string> | null = null;

function read(): Record<string, string> {
  if (memory) return memory;
  try {
    const v = JSON.parse(sessionStorage.getItem(KEY) || "{}");
    memory = v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, string>) : {};
  } catch {
    memory = {};
  }
  return memory;
}

function write(next: Record<string, string>): void {
  memory = next;
  try {
    if (Object.keys(next).length) sessionStorage.setItem(KEY, JSON.stringify(next));
    else sessionStorage.removeItem(KEY);
  } catch {
    /* trình duyệt chặn lưu trữ: vẫn giữ trong bộ nhớ của tab */
  }
}

export function saveToken(notebookId: string, token: string): void {
  write({ ...read(), [notebookId]: token });
}

export function tokenFor(notebookId: string): string | null {
  return read()[notebookId] ?? null;
}

export function forgetToken(notebookId: string): void {
  const all = { ...read() };
  if (!(notebookId in all)) return;
  delete all[notebookId];
  write(all);
}

/** Các notebook đang được mở khoá trong tab này. */
export function unlockedIds(): string[] {
  return Object.keys(read());
}

/** Giá trị header gửi kèm request (rỗng nếu không mở khoá notebook nào). */
export function unlockHeaderValue(): string {
  return Object.values(read()).join(",");
}

/** Thêm vé vào đường dẫn tải file (thẻ <a> không gửi được header). */
export function withUnlock(url: string): string {
  const v = unlockHeaderValue();
  if (!v) return url;
  return `${url}${url.includes("?") ? "&" : "?"}unlock=${encodeURIComponent(v)}`;
}
