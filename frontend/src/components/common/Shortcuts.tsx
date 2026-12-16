import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  EV_ADD_SOURCE,
  EV_FOCUS_CHAT,
  EV_FOCUS_SOURCE_SEARCH,
  EV_NEW_NOTEBOOK,
  EV_TOGGLE_PANEL,
  fire,
  isTyping,
} from "../../lib/shortcuts";
import { Dialog } from "./ui";

/**
 * Phím tắt toàn ứng dụng. Phím một chữ (N, A, C, [, ], /) chỉ chạy khi không gõ trong ô nhập và không có hộp thoại mở;
 * mỗi phím có bản Alt+chữ dùng được cả khi đang gõ. Ctrl+N thường bị trình duyệt giữ để mở cửa sổ mới (trang web không
 * chặn được), nên tạo notebook dùng N hoặc Alt+N.
 */

const GROUPS: { title: string; items: [string[], string][] }[] = [
  {
    title: "Mọi nơi",
    items: [
      [["?"], "Xem bảng phím tắt này"],
      [["Ctrl", ","], "Mở Cài đặt"],
      [["Esc"], "Đóng hộp thoại / bảng đang mở"],
    ],
  },
  {
    title: "Trang danh sách notebook",
    items: [
      [["N"], "Tạo notebook mới (hoặc Alt+N)"],
      [["/"], "Tìm notebook"],
    ],
  },
  {
    title: "Trong notebook",
    items: [
      [["A"], "Thêm nguồn (hoặc Alt+A)"],
      [["/"], "Tìm nguồn"],
      [["C"], "Tới ô đặt câu hỏi (hoặc Alt+C)"],
      [["Enter"], "Gửi câu hỏi (Shift+Enter: xuống dòng)"],
      [["["], "Ẩn / hiện cột Nguồn"],
      [["]"], "Ẩn / hiện cột Studio"],
      [["Alt", "H"], "Về danh sách notebook"],
      [["Kéo thả tệp"], "Thả tệp vào bất kỳ đâu trong notebook để thêm nguồn"],
    ],
  },
];

export function GlobalShortcuts() {
  const navigate = useNavigate();
  const location = useLocation();
  const [help, setHelp] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing) return;
      const path = location.pathname;
      const inNotebook = path.startsWith("/notebook/");
      const onHome = path === "/";
      const key = e.key.toLowerCase();
      const plain = !e.ctrlKey && !e.metaKey && !e.altKey;
      const dialogOpen = !!document.querySelector('[role="dialog"], [role="alertdialog"]');
      const free = plain && !isTyping(e.target) && !dialogOpen;
      const alt = e.altKey && !e.ctrlKey && !e.metaKey;
      const run = (fn: () => void) => {
        e.preventDefault();
        fn();
      };

      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key === ",") return run(() => navigate("/settings"));
      if (e.key === "?" && !isTyping(e.target) && !dialogOpen) return run(() => setHelp(true));
      if (onHome && ((free && key === "n") || (alt && e.code === "KeyN") || ((e.ctrlKey || e.metaKey) && !e.altKey && key === "n"))) {
        return run(() => fire(EV_NEW_NOTEBOOK));
      }
      if (!inNotebook) return;
      if ((free && key === "a") || (alt && e.code === "KeyA")) return run(() => fire(EV_ADD_SOURCE));
      if ((free && key === "c") || (alt && e.code === "KeyC")) return run(() => fire(EV_FOCUS_CHAT));
      if (free && e.key === "/") return run(() => fire(EV_FOCUS_SOURCE_SEARCH));
      if (free && e.key === "[") return run(() => fire(EV_TOGGLE_PANEL, "sources"));
      if (free && e.key === "]") return run(() => fire(EV_TOGGLE_PANEL, "studio"));
      if (alt && e.code === "KeyH") return run(() => navigate("/"));
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [location.pathname, navigate]);

  return (
    <Dialog open={help} onClose={() => setHelp(false)} title="Phím tắt">
      <div className="space-y-4">
        {GROUPS.map((g) => (
          <section key={g.title}>
            <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-fg-3">{g.title}</h3>
            <ul className="divide-y divide-line rounded-xl border border-line">
              {g.items.map(([keys, label]) => (
                <li key={label} className="flex items-center justify-between gap-3 px-3 py-2 text-[13px]">
                  <span className="text-fg-2">{label}</span>
                  <span className="flex shrink-0 gap-1">
                    {keys.map((k) => (
                      <kbd
                        key={k}
                        className="rounded-md border border-line-strong/70 bg-subtle px-1.5 py-0.5 font-mono text-[11px] text-fg"
                      >
                        {k}
                      </kbd>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ))}
        <p className="text-xs text-fg-3">
          Ctrl+N thường bị trình duyệt dùng để mở cửa sổ mới, nên tạo notebook bằng phím N hoặc Alt+N.
        </p>
      </div>
    </Dialog>
  );
}
