import { useEffect, useMemo, useRef, useState } from "react";
import { Clock, Search, X } from "lucide-react";
import { N, t } from "../../i18n";

/**
 * Bộ chọn emoji đầy đủ (~1.900 emoji, Unicode tới 15.1 - Windows 10/11 hiển thị được), tên & từ khoá
 * tiếng Việt (tìm được cả không dấu và tiếng Anh). Dữ liệu: emojibase-data 18.0.0 (MIT), nằm sẵn trong
 * public/emoji-vi.json (~260 KB) - chỉ tải khi mở bộ chọn lần đầu, chạy offline.
 *
 * Emoji hiển thị bằng font emoji của hệ điều hành (Segoe UI Emoji trên Windows).
 */

type EmojiRow = [emoji: string, label: string, keywords: string, group: number];
interface EmojiData {
  groups: [order: number, name: string][];
  emojis: EmojiRow[];
}

const RECENT_KEY = "rb-emoji-recent";
const RECENT_MAX = 16;
const GROUP_ICONS: Record<number, string> = { 0: "😀", 1: "🧑", 3: "🐻", 4: "🍜", 5: "✈️", 6: "⚽", 7: "💡", 8: "💠", 9: "🏁" };
/** Tên nhóm (đúng như trong emoji-vi.json) để dịch lúc hiển thị: t(GROUP_NAMES[order] ?? name). */
const GROUP_NAMES: Record<number, string> = {
  0: N("mặt cười & cảm xúc"),
  1: N("người & cơ thể"),
  3: N("động vật & thiên nhiên"),
  4: N("thức ăn & đồ uống"),
  5: N("du lịch & địa điểm"),
  6: N("hoạt động"),
  7: N("đồ vật"),
  8: N("ký hiệu"),
  9: N("cờ"),
};
const groupName = (order: number, name: string) => t(GROUP_NAMES[order] ?? name);

let dataPromise: Promise<EmojiData> | null = null;
function loadData(): Promise<EmojiData> {
  dataPromise ??= fetch(`${import.meta.env.BASE_URL}emoji-vi.json`)
    .then((r) => {
      if (!r.ok) throw new Error(String(r.status));
      return r.json() as Promise<EmojiData>;
    })
    .catch((e) => {
      dataPromise = null; // lần sau thử lại
      throw e;
    });
  return dataPromise;
}

/** Bỏ dấu tiếng Việt để tìm "meo" ra "mèo", "do an" ra "đồ ăn". */
function fold(s: string): string {
  return s.normalize("NFD").replace(/\p{Diacritic}/gu, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase();
}

function readRecent(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string").slice(0, RECENT_MAX) : [];
  } catch {
    return [];
  }
}

function pushRecent(e: string): void {
  try {
    const next = [e, ...readRecent().filter((x) => x !== e)].slice(0, RECENT_MAX);
    localStorage.setItem(RECENT_KEY, JSON.stringify(next));
  } catch {
    /* trình duyệt chặn lưu trữ */
  }
}

export function EmojiPicker({
  value,
  onPick,
  autoFocus = true,
}: {
  value?: string | null;
  onPick: (emoji: string) => void;
  autoFocus?: boolean;
}) {
  const [data, setData] = useState<EmojiData | null>(null);
  const [error, setError] = useState(false);
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState<number | "recent">(() => (readRecent().length ? "recent" : 0));
  const [hover, setHover] = useState<EmojiRow | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const recent = useMemo(readRecent, []);

  useEffect(() => {
    let alive = true;
    loadData()
      .then((d) => alive && setData(d))
      .catch(() => alive && setError(true));
    return () => {
      alive = false;
    };
  }, []);
  useEffect(() => {
    if (autoFocus) inputRef.current?.focus();
  }, [autoFocus]);

  // [emoji, chữ đã bỏ dấu (tên + từ khoá), tên đã bỏ dấu, chữ thường còn dấu]
  const index = useMemo(
    () =>
      data
        ? data.emojis.map((r) => {
            const raw = `${r[1]} ${r[2]}`.normalize("NFC").toLowerCase();
            return [r, fold(raw), fold(r[1]), raw] as const;
          })
        : [],
    [data],
  );
  const byEmoji = useMemo(() => new Map(data?.emojis.map((r) => [r[0], r]) ?? []), [data]);

  const rawQuery = query.trim().normalize("NFC").toLowerCase();
  const q = fold(rawQuery);
  const shown: EmojiRow[] = useMemo(() => {
    if (!data) return [];
    if (q) {
      const words = q.split(/\s+/).filter(Boolean);
      const rawWords = rawQuery.split(/\s+/).filter(Boolean);
      /** Vị trí khớp nguyên từ / đầu từ / giữa từ của `w` trong `text` (3 / 2 / 1, 0 = không có). */
      const fit = (text: string, w: string) => {
        let best = 0;
        for (let i = text.indexOf(w); i >= 0; i = text.indexOf(w, i + 1)) {
          const start = i === 0 || text[i - 1] === " ";
          const end = i + w.length === text.length || text[i + w.length] === " ";
          best = Math.max(best, start && end ? 3 : start ? 2 : 1);
          if (best === 3) break;
        }
        return best;
      };
      // Điểm: khớp nguyên từ > đầu từ > giữa từ ("cat" -> mèo trước "complicated"); khớp trong TÊN cộng
      // thêm; khớp đúng cả dấu cộng thêm ("rồng" -> 🐉 trước "trồng cây", "cat" -> 😺 trước "cắt tóc");
      // tên trùng hẳn câu tìm ("rồng" -> 🐉 "rồng") đứng đầu.
      const score = (text: string, label: string, raw: string) => {
        let sum = 0;
        for (let k = 0; k < words.length; k++) {
          const f = fit(text, words[k]);
          if (!f) return 0;
          sum += f + (fit(label, words[k]) === 3 ? 2 : 0);
          const rf = rawWords[k] ? fit(raw, rawWords[k]) : 0;
          sum += rf === 3 ? 3 : rf ? 1 : 0;
        }
        if (label === q) sum += 10;
        else if (label.startsWith(q + " ")) sum += 4;
        return sum;
      };
      return index
        .map(([r, text, label, raw], order) => [r, score(text, label, raw), order] as const)
        .filter(([, sc]) => sc > 0)
        .sort((a, b) => b[1] - a[1] || a[2] - b[2])
        .map(([r]) => r)
        .slice(0, 400);
    }
    if (group === "recent") return recent.map((e) => byEmoji.get(e) ?? ([e, e, "", -1] as EmojiRow));
    return data.emojis.filter((r) => r[3] === group);
  }, [data, index, q, rawQuery, group, recent, byEmoji]);

  const pick = (e: string) => {
    pushRecent(e);
    onPick(e);
  };
  const groupRow = data?.groups.find(([o]) => o === group);

  return (
    <div className="flex w-[19.5rem] max-w-[calc(100vw-2rem)] flex-col" role="dialog" aria-label={t("Chọn biểu tượng")}>
      <div className="relative px-1 pb-1.5 pt-0.5">
        <Search className="pointer-events-none absolute left-3.5 top-1/2 size-3.5 -translate-y-1/2 text-fg-3" aria-hidden />
        <input
          ref={inputRef}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t("Tìm emoji: sách, mèo, tim, cat…")}
          aria-label={t("Tìm emoji")}
          className="h-8 w-full rounded-lg border border-line-strong/80 bg-raised pl-8 pr-7 text-[13px] text-fg outline-none placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft"
        />
        {query && (
          <button
            type="button"
            onClick={() => setQuery("")}
            aria-label={t("Xoá tìm kiếm")}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 cursor-pointer rounded p-0.5 text-fg-3 hover:text-fg"
          >
            <X className="size-3.5" />
          </button>
        )}
      </div>

      {!q && data && (
        <div role="tablist" aria-label={t("Nhóm emoji")} className="flex items-center gap-0.5 border-b border-line px-1 pb-1">
          {recent.length > 0 && (
            <GroupTab active={group === "recent"} title={t("Dùng gần đây")} onClick={() => setGroup("recent")}>
              <Clock className="size-3.5" />
            </GroupTab>
          )}
          {data.groups.map(([order, name]) => (
            <GroupTab key={order} active={group === order} title={groupName(order, name)} onClick={() => setGroup(order)}>
              <span className="font-emoji text-[15px] leading-none">{GROUP_ICONS[order] ?? "•"}</span>
            </GroupTab>
          ))}
        </div>
      )}

      <div className="h-64 overflow-y-auto px-1 pt-1.5" onMouseLeave={() => setHover(null)}>
        {error ? (
          <p className="px-2 py-6 text-center text-xs text-fg-3">{t("Không tải được danh sách emoji. Hãy thử lại.")}</p>
        ) : !data ? (
          <p className="px-2 py-6 text-center text-xs text-fg-3">{t("Đang tải emoji…")}</p>
        ) : shown.length === 0 ? (
          <p className="px-2 py-6 text-center text-xs text-fg-3">{t("Không tìm thấy emoji phù hợp.")}</p>
        ) : (
          <div className="grid grid-cols-8 gap-0.5">
            {shown.map((r) => (
              <button
                key={r[0]}
                type="button"
                title={r[1]}
                aria-label={r[1]}
                onMouseEnter={() => setHover(r)}
                onFocus={() => setHover(r)}
                onClick={() => pick(r[0])}
                className={`font-emoji flex aspect-square cursor-pointer items-center justify-center rounded-lg text-[21px] leading-none transition hover:bg-subtle ${
                  value === r[0] ? "bg-accent-soft ring-1 ring-accent/40" : ""
                }`}
              >
                {r[0]}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="flex h-9 items-center gap-2 border-t border-line px-2.5 text-xs text-fg-2">
        {hover ? (
          <>
            <span className="font-emoji text-lg leading-none">{hover[0]}</span>
            <span className="truncate first-letter:uppercase">{hover[1]}</span>
          </>
        ) : (
          <span className="text-fg-3">
            {q
              ? t("{n} kết quả", { n: shown.length })
              : group === "recent"
                ? t("Dùng gần đây")
                : groupRow
                  ? groupName(groupRow[0], groupRow[1])
                  : ""}
          </span>
        )}
      </div>
    </div>
  );
}

function GroupTab({
  active,
  title,
  onClick,
  children,
}: {
  active: boolean;
  title: string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      title={title}
      aria-label={title}
      onClick={onClick}
      className={`flex size-7 flex-1 cursor-pointer items-center justify-center rounded-md transition ${
        active ? "bg-accent-soft text-accent-text" : "text-fg-3 hover:bg-subtle hover:text-fg-2"
      }`}
    >
      {children}
    </button>
  );
}
