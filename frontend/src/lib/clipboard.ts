/** Chép chữ vào bộ nhớ tạm. Trả về false khi trình duyệt chặn (vd. trang mở bằng http từ máy khác). */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Trình duyệt không cho dùng Clipboard API: chép kiểu cũ qua một ô chữ ẩn.
    const box = document.createElement("textarea");
    box.value = text;
    box.setAttribute("readonly", "");
    box.style.cssText = "position:fixed;top:0;left:0;opacity:0";
    document.body.appendChild(box);
    const focused = document.activeElement as HTMLElement | null;
    box.select();
    try {
      return document.execCommand("copy");
    } catch {
      return false;
    } finally {
      box.remove();
      focused?.focus?.();
    }
  }
}
