/** Định dạng số tiền USD ước tính (chi phí nhỏ cần nhiều chữ số lẻ). */
export function formatUsd(v: number | null | undefined): string {
  if (v == null) return "";
  if (v === 0) return "$0";
  if (v < 0.0001) return "<$0.0001";
  if (v < 0.01) return `$${v.toFixed(4)}`;
  if (v < 1) return `$${v.toFixed(3)}`;
  return `$${v.toFixed(2)}`;
}

const KEY = "rb-session-cost";

/** Cộng dồn chi phí ước tính trong phiên trình duyệt hiện tại (đóng tab là mất). */
export function addSessionCost(v: number | undefined): number {
  let total = 0;
  try {
    total = Number(sessionStorage.getItem(KEY) || 0) + (v || 0);
    sessionStorage.setItem(KEY, String(total));
  } catch {
    /* trình duyệt chặn lưu trữ */
  }
  return total;
}

export function getSessionCost(): number {
  try {
    return Number(sessionStorage.getItem(KEY) || 0);
  } catch {
    return 0;
  }
}
