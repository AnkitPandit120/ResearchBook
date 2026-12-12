import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { unlockedIds } from "../../lib/unlock";
import { lockNotebookNow } from "./lock";

/**
 * Tự khoá lại notebook có mật khẩu khi rời khỏi nó (về trang đầu, mở notebook khác).
 * Mở Cài đặt từ trong notebook rồi quay lại thì KHÔNG phải nhập lại mật khẩu.
 * Tải lại trang (F5) trong notebook cũng không bị khoá (vé lưu trong sessionStorage của tab).
 */
export function NotebookLockGuard() {
  const { pathname } = useLocation();
  const qc = useQueryClient();
  useEffect(() => {
    if (pathname.startsWith("/settings")) return;
    const m = pathname.match(/^\/notebook\/([^/]+)/);
    const current = m ? decodeURIComponent(m[1]) : null;
    for (const id of unlockedIds()) {
      if (id !== current) void lockNotebookNow(qc, id);
    }
  }, [pathname, qc]);
  return null;
}
