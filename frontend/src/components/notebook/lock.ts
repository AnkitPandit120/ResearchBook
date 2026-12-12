import type { QueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { keys } from "../../api/hooks";
import { forgetToken, tokenFor } from "../../lib/unlock";

/**
 * Khoá lại notebook trong tab này: huỷ vé ở máy chủ, quên vé, xoá dữ liệu đã tải của notebook khỏi bộ
 * nhớ đệm (nguồn, chat, ghi chú, nội dung tài liệu) để quay lại là phải nhập mật khẩu.
 */
export async function lockNotebookNow(qc: QueryClient, notebookId: string): Promise<void> {
  if (tokenFor(notebookId)) {
    try {
      await api.lockNotebook(notebookId);
    } catch {
      /* máy chủ đã tắt / vé đã hết hạn: vẫn quên vé ở dưới */
    }
  }
  forgetToken(notebookId);
  qc.removeQueries({ queryKey: keys.notebook(notebookId) });
  qc.removeQueries({ queryKey: ["sources"] });
  void qc.invalidateQueries({ queryKey: keys.notebooks, exact: true });
}
