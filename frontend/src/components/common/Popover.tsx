import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

interface Props {
  trigger: (open: boolean, toggle: () => void) => ReactNode;
  children: (close: () => void) => ReactNode;
  align?: "left" | "right";
  side?: "top" | "bottom";
  /** "menu" cho danh sách lựa chọn, "dialog" cho bảng điều khiển (vd. thanh kéo). */
  role?: "menu" | "dialog";
  /** Menu rộng bằng nút mở (nút trải hết bề ngang như ở Studio). */
  matchWidth?: boolean;
  className?: string;
  triggerClassName?: string;
}

const EDGE = 10;
const OFFSET = 6;

/**
 * Menu nổi vẽ qua Portal trên document.body:
 * - Không bao giờ bị cắt (clip) hay sinh thanh cuộn ngang bởi overflow-hidden của cột bên.
 * - Tự căn lề trong khung nhìn và tự lật lên/xuống nếu thiếu chỗ.
 */
export function Popover({
  trigger,
  children,
  align = "left",
  side = "top",
  role = "menu",
  matchWidth = false,
  className = "",
  triggerClassName = "",
}: Props) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ left: number; top: number; maxH: number; width?: number } | null>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (triggerRef.current?.contains(target) || menuRef.current?.contains(target)) return;
      setOpen(false);
    };
    // Esc chỉ đóng menu nổi đang mở (bắt ở pha capture và chặn lan tiếp): menu nằm trong hộp thoại
    // thì hộp thoại không bị đóng theo, không mất dữ liệu đang nhập.
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopPropagation();
      setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey, true);
    };
  }, [open]);

  useLayoutEffect(() => {
    if (!open) {
      setPos(null);
      return;
    }
    const place = () => {
      const anchor = triggerRef.current;
      const menu = menuRef.current;
      if (!anchor || !menu) return;
      const a = anchor.getBoundingClientRect();
      const width = matchWidth ? Math.min(Math.max(a.width, 272), window.innerWidth - 2 * EDGE) : undefined;
      const mw = width ?? menu.offsetWidth;
      const mh = menu.scrollHeight;

      const rawLeft = align === "right" ? a.right - mw : a.left;
      const left = Math.min(Math.max(EDGE, rawLeft), Math.max(EDGE, window.innerWidth - mw - EDGE));

      const spaceAbove = a.top - EDGE - OFFSET;
      const spaceBelow = window.innerHeight - a.bottom - EDGE - OFFSET;
      const openUp =
        side === "top"
          ? spaceAbove >= Math.min(mh, 200) || spaceAbove >= spaceBelow
          : spaceBelow < Math.min(mh, 200) && spaceAbove > spaceBelow;

      const maxH = Math.max(140, Math.min(420, openUp ? spaceAbove : spaceBelow));
      const actualH = Math.min(mh, maxH);
      const top = openUp ? Math.max(EDGE, a.top - OFFSET - actualH) : a.bottom + OFFSET;

      setPos({ left, top, maxH, width });
    };

    place();
    const onScroll = (e: Event) => {
      if (menuRef.current && e.target instanceof Node && menuRef.current.contains(e.target)) return;
      place();
    };
    // Nội dung đổi kích thước (vd. mở danh sách model từ nhà cung cấp) thì căn lại vị trí.
    const ro = new ResizeObserver(() => place());
    if (menuRef.current) ro.observe(menuRef.current);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", onScroll, true);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", onScroll, true);
    };
  }, [open, align, side, matchWidth]);

  return (
    <div ref={triggerRef} className={`relative ${triggerClassName}`}>
      {trigger(open, () => setOpen((v) => !v))}
      {open &&
        createPortal(
          <div
            ref={menuRef}
            role={role}
            style={{
              left: pos?.left ?? -9999,
              top: pos?.top ?? -9999,
              width: pos?.width,
              maxHeight: pos?.maxH ? `${pos.maxH}px` : "min(70vh, 26rem)",
            }}
            className={`rb-float rb-pop fixed z-[65] overflow-y-auto overflow-x-hidden rounded-2xl border border-line-strong/70 bg-raised p-1.5 text-sm ${className}`}
          >
            {children(() => setOpen(false))}
          </div>,
          document.body,
        )}
    </div>
  );
}
