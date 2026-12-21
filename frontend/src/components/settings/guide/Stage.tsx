import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from "react";
import type { LucideIcon } from "lucide-react";
import "./guide.css";

/**
 * Khung vẽ ảnh minh hoạ động cho "Hướng dẫn dùng sổ tay" (Cài đặt → Giới thiệu).
 *
 * Mỗi cảnh là giao diện thu gọn vẽ bằng chính màu / class của app (chữ qua t() nên tự đổi theo ngôn ngữ),
 * dàn trên khung thiết kế cố định w x h px rồi phóng theo bề rộng thật (transform: scale) nên luôn sắc nét,
 * bố cục không xô lệch dù màn hẹp hay hộp thoại xem to. Chuyển động chia thành các bước (beats, ms): cảnh đổi
 * class theo bước hiện tại, CSS lo phần chuyển tiếp. Hết vòng thì mờ dần rồi lặp lại.
 * - Giảm chuyển động (prefers-reduced-motion - vd. Windows tắt "Hiệu ứng hoạt ảnh" cho máy yếu): vẫn đi qua từng bước
 *   như trình chiếu (con trỏ nhảy tới nút, hộp thoại hiện ra) nhưng không có hiệu ứng trượt / mờ / gõ chữ (guide.css).
 *   Đứng yên hẳn ở một khung thì người xem không thấy được các bước - đó mới là nội dung của ảnh minh hoạ.
 * - Khuất khỏi màn hình, tab bị ẩn hoặc `paused`: dừng hẳn bộ đếm và các hiệu ứng CSS (đỡ tốn CPU máy yếu).
 * - Con trỏ chuột tự tìm phần tử đích theo data-c="…" nên vẫn trỏ đúng nút dù chữ dịch dài ngắn khác nhau.
 */

/** Con trỏ ở một bước: trỏ vào phần tử data-c="at" (hoặc toạ độ x, y trong khung), có thể bấm hoặc kéo theo vật. */
export interface Cur {
  at?: string;
  x?: number;
  y?: number;
  /** Vị trí trên phần tử đích (0..1), mặc định giữa phần tử. */
  ax?: number;
  ay?: number;
  press?: boolean;
  carry?: ReactNode;
}

export interface StageProps {
  /** Khung thiết kế [rộng, cao] px (sizes.ts). */
  size: readonly [number, number];
  beats: readonly number[];
  /** Khung có ý nghĩa nhất: hiện khi bật giảm chuyển động mà ảnh chưa chạy (khuất màn hình, đang tạm dừng). */
  still: number;
  /** Mô tả cho trình đọc màn hình (đã dịch). */
  label: string;
  paused?: boolean;
  cursor?: (s: number) => Cur | null;
  /** Nền của khung (mặc định nền trang). */
  className?: string;
  children: (s: number) => ReactNode;
}

const FADE_MS = 380;

function useReducedMotion(): boolean {
  const query = "(prefers-reduced-motion: reduce)";
  const [reduced, setReduced] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(query).matches);
  useEffect(() => {
    const m = window.matchMedia?.(query);
    if (!m) return;
    const on = () => setReduced(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return reduced;
}

/** Khung đang nằm trong màn hình và tab đang mở. */
function useOnScreen(ref: RefObject<HTMLElement | null>): boolean {
  const [inView, setInView] = useState(false);
  const [tabShown, setTabShown] = useState(() => typeof document === "undefined" || !document.hidden);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setInView(true);
      return;
    }
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { threshold: 0.08 });
    io.observe(el);
    return () => io.disconnect();
  }, [ref]);
  useEffect(() => {
    const on = () => setTabShown(!document.hidden);
    document.addEventListener("visibilitychange", on);
    return () => document.removeEventListener("visibilitychange", on);
  }, []);
  return inView && tabShown;
}

type Phase = "play" | "fade" | "reset";

/** Bước hiện tại của vòng lặp. "fade": mờ dần cuối vòng; "reset": về bước 0 tức thì (không chạy hiệu ứng ngược). */
function useTimeline(beats: readonly number[], running: boolean) {
  const [st, setSt] = useState<{ step: number; phase: Phase }>({ step: 0, phase: "play" });
  useEffect(() => {
    if (!running) return;
    if (st.phase === "reset") {
      let inner = 0;
      const outer = requestAnimationFrame(() => {
        inner = requestAnimationFrame(() => setSt({ step: 0, phase: "play" }));
      });
      return () => {
        cancelAnimationFrame(outer);
        cancelAnimationFrame(inner);
      };
    }
    const ms = st.phase === "fade" ? FADE_MS : beats[st.step];
    const id = window.setTimeout(() => {
      setSt((cur) =>
        cur.phase === "fade"
          ? { step: 0, phase: "reset" }
          : cur.step < beats.length - 1
            ? { step: cur.step + 1, phase: "play" }
            : { step: cur.step, phase: "fade" },
      );
    }, ms);
    return () => window.clearTimeout(id);
  }, [st, running, beats]);
  return st;
}

export function Stage({ size, beats, still, label, paused, cursor, className = "bg-canvas", children }: StageProps) {
  const [w, h] = size;
  const boxRef = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(0);
  const reduced = useReducedMotion();
  const onScreen = useOnScreen(boxRef);
  const running = onScreen && !paused;
  const tl = useTimeline(beats, running);
  const step = reduced && !running ? still : tl.step;
  const fading = !reduced && tl.phase !== "play";
  const instant = reduced || tl.phase === "reset";

  useLayoutEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const fit = () => setScale(el.clientWidth / w);
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, [w]);

  const cur = cursor?.(step) ?? null;

  return (
    <div
      ref={boxRef}
      role="img"
      aria-label={label}
      className={`relative w-full overflow-hidden ${className}`}
      style={{ aspectRatio: `${w} / ${h}` }}
    >
      <div
        aria-hidden
        className="g-stage absolute left-0 top-0 origin-top-left"
        style={{ width: w, height: h, transform: `scale(${scale})`, visibility: scale ? "visible" : "hidden" }}
        data-g-paused={running ? undefined : ""}
      >
        <div className="size-full transition-opacity duration-300" style={{ opacity: fading ? 0 : 1 }}>
          <div data-g-instant={instant ? "" : undefined} className="relative size-full">
            {children(step)}
            {cur && <Cursor cur={reduced ? { ...cur, press: false } : cur} step={step} />}
          </div>
        </div>
      </div>
    </div>
  );
}

/** Vị trí bố cục (không tính transform) của phần tử so với khung. */
function offsetIn(el: HTMLElement, root: HTMLElement): { x: number; y: number } {
  let x = 0;
  let y = 0;
  let n: HTMLElement | null = el;
  while (n && n !== root) {
    x += n.offsetLeft;
    y += n.offsetTop;
    n = n.offsetParent as HTMLElement | null;
  }
  return { x, y };
}

function Cursor({ cur, step }: { cur: Cur; step: number }) {
  const self = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null);
  // Lần đặt vị trí đầu tiên: hiện ngay tại chỗ, không bay từ góc khung vào.
  const [placed, setPlaced] = useState(false);
  const { at, x, y, ax = 0.5, ay = 0.55 } = cur;
  useLayoutEffect(() => {
    // Khung = phần tử cha của con trỏ (ref của chính nó đã gắn trước effect này, ref của cha thì chưa).
    const box = self.current?.parentElement;
    const place = (nx: number, ny: number) => setPos((p) => (p && p.x === nx && p.y === ny ? p : { x: nx, y: ny }));
    const measure = () => {
      const el = at ? box?.querySelector<HTMLElement>(`[data-c="${at}"]`) : null;
      if (box && el) {
        const p = offsetIn(el, box);
        place(p.x + el.offsetWidth * ax, p.y + el.offsetHeight * ay);
      } else if (x != null && y != null) {
        place(x, y);
      }
    };
    measure();
    // Font tải xong thì chữ đổi bề rộng: đo lại để con trỏ vẫn trúng nút.
    let live = true;
    void document.fonts?.ready.then(() => live && measure());
    return () => {
      live = false;
    };
  }, [at, x, y, ax, ay, step]);
  useEffect(() => {
    if (!pos || placed) return;
    const id = requestAnimationFrame(() => setPlaced(true));
    return () => cancelAnimationFrame(id);
  }, [pos, placed]);
  return (
    <div
      ref={self}
      className="g-cursor pointer-events-none absolute left-0 top-0 z-50"
      style={{
        transform: pos ? `translate(${pos.x}px, ${pos.y}px)` : undefined,
        opacity: pos ? 1 : 0,
        transition: placed ? undefined : "none",
      }}
    >
      {cur.press && <span key={step} className="g-ripple" />}
      {cur.carry && <div className="absolute left-2.5 top-3.5">{cur.carry}</div>}
      <svg
        width="15"
        height="20"
        viewBox="0 0 15 20"
        className="absolute -left-px -top-px"
        style={{ transform: cur.press ? "scale(0.86)" : undefined, transformOrigin: "1px 1px" }}
      >
        <path
          d="M1 1v15.2l3.7-3.5 2.6 6 2.5-1.1-2.6-5.9h5.1z"
          fill="#fff"
          stroke="#1c1b18"
          strokeWidth="1.15"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
}

// ------------------------------------------------------------------ mảnh giao diện dùng chung

/** Props chung của mọi cảnh. */
export interface SceneProps {
  paused?: boolean;
}

/** Hiện / ẩn mềm (cả hai chiều) cho hộp thoại, bảng nổi, thông báo. */
export function vis(on: boolean): string {
  return `transition duration-300 ease-out ${on ? "opacity-100" : "pointer-events-none translate-y-1 scale-[0.97] opacity-0"}`;
}

const LOGO_FILES = { gemini: "gemini-color.svg", openai: "openai-color.svg", voyage: "voyage.svg" } as const;

/** Logo hãng (ảnh trong public/logos, chạy offline) trong ô viền như ProviderLogo. */
export function Logo({ id, box = 26 }: { id: keyof typeof LOGO_FILES; box?: number }) {
  const tile = id === "openai";
  return (
    <span
      className="flex shrink-0 items-center justify-center overflow-hidden rounded-[7px] border border-line bg-raised"
      style={{ width: box, height: box }}
    >
      <img
        src={`${import.meta.env.BASE_URL}logos/${LOGO_FILES[id]}`}
        alt=""
        draggable={false}
        className={`object-contain ${tile ? "size-full" : "size-[72%]"} ${id === "voyage" ? "dark:invert" : ""}`}
      />
    </span>
  );
}

/** Một dòng chữ giả (không cần đọc), thay cho nội dung tài liệu / câu trả lời. */
export function Line({
  w,
  tone = "bg-fg-3/30",
  h = 5,
  className = "",
}: {
  w: number | string;
  /** Màu dòng (class bg-…): đậm hơn cho chữ chính, nhạt hơn cho chữ phụ. */
  tone?: string;
  h?: number;
  className?: string;
}) {
  return <span className={`block rounded-full ${tone} ${className}`} style={{ width: typeof w === "number" ? `${w}%` : w, height: h }} />;
}

/** Số trích dẫn [n] trong câu trả lời. */
export function Chip({ n, on, c }: { n: number; on?: boolean; c?: string }) {
  return (
    <span
      data-c={c}
      className={`inline-flex h-[13px] min-w-[13px] shrink-0 items-center justify-center rounded-[4px] border px-[3px] font-sans text-[8.5px] font-semibold leading-none tabular-nums transition-colors duration-200 ${
        on ? "border-accent bg-accent text-accent-fg" : "border-accent/25 bg-accent-soft text-accent-text"
      }`}
    >
      {n}
    </span>
  );
}

/** Ô tick như .rb-checkbox. */
export function Tick({ on = true, className = "" }: { on?: boolean; className?: string }) {
  return (
    <span
      className={`flex size-[11px] shrink-0 items-center justify-center rounded-[3px] border-[1.4px] transition-colors duration-200 ${
        on ? "border-accent/65 bg-accent/20" : "border-line-strong"
      } ${className}`}
    >
      {on && (
        <svg viewBox="0 0 10 10" className="size-[8px]">
          <path d="M2 5.2 4.1 7.2 8 2.8" fill="none" stroke="var(--rb-accent-text)" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )}
    </span>
  );
}

/** Khung một cột (Nguồn / Trò chuyện / Studio) như trong notebook. */
export function Panel({ className = "", children }: { className?: string; children: ReactNode }) {
  return (
    <div className={`rb-card absolute flex flex-col overflow-hidden rounded-[13px] border border-line bg-surface ${className}`}>
      {children}
    </div>
  );
}

/** Đầu cột: biểu tượng + tên cột, bên phải tuỳ ý. */
export function Head({ icon: Icon, label, children }: { icon: LucideIcon; label: string; children?: ReactNode }) {
  return (
    <div className="flex h-[30px] shrink-0 items-center gap-1.5 border-b border-line px-2.5">
      <Icon className="size-3 shrink-0 text-accent-text" />
      <span className="min-w-0 flex-1 truncate text-[10.5px] font-semibold tracking-tight text-fg-2">{label}</span>
      {children}
    </div>
  );
}

/** Kiểu lộ chữ dần như đang gõ (--g-n nấc trong ms). */
export function typing(ms: number, steps = 18, delay = 0): CSSProperties {
  return { "--g-d": `${ms}ms`, "--g-n": steps, animationDelay: `${delay}ms` } as CSSProperties;
}

/** Thời lượng cho hiệu ứng dùng --g-d (thanh tiến trình .g-fill), có thể chờ trước `delay` ms. */
export function dur(ms: number, delay = 0): CSSProperties {
  return { "--g-d": `${ms}ms`, animationDelay: `${delay}ms` } as CSSProperties;
}
