import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ChevronLeft,
  FileText,
  KeyRound,
  LayoutGrid,
  List,
  LockKeyhole,
  MoreVertical,
  Pencil,
  Pin,
  PinOff,
  Plus,
  Quote,
  FileSearch,
  Search,
  SearchX,
  SmilePlus,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { useDeleteNotebook, useNotebooks, usePinNotebook, useUpdateNotebook } from "../api/hooks";
import type { Notebook } from "../api/types";
import { Popover } from "../components/common/Popover";
import { SettingsLink } from "../components/common/SettingsLink";
import { ErrorState, Spinner } from "../components/common/Status";
import { ThemeToggle } from "../components/common/ThemeToggle";
import { LanguagePicker } from "../components/common/LanguagePicker";
import { EmojiButton } from "../components/common/EmojiButton";
import { EmojiPicker } from "../components/common/EmojiPicker";
import { ShutdownButton, VersionBadge } from "../components/common/SystemControls";
import { TitleEditor } from "../components/common/TitleEditor";
import { WhatsNewButton } from "../components/common/WhatsNew";
import { EV_NEW_NOTEBOOK } from "../lib/shortcuts";
import { Button, askConfirm, toast } from "../components/common/ui";
import { CreateNotebookDialog } from "../components/notebook/CreateNotebookDialog";
import { PasswordDialog } from "../components/notebook/NotebookSettingsDialogs";
import { WelcomeWizard } from "../components/onboarding/WelcomeWizard";
import { useRemoteView } from "../components/remote/RemoteLoginGate";
import { GlobalSearchDialog } from "../components/search/GlobalSearchDialog";
import { fmtDate, t } from "../i18n";
import { nbTitle } from "../lib/notebookTitle";

type View = "grid" | "list";
const VIEW_KEY = "rb-notebook-view";

function readView(): View {
  try {
    return localStorage.getItem(VIEW_KEY) === "list" ? "list" : "grid";
  } catch {
    return "grid";
  }
}

/** Bỏ dấu tiếng Việt để tìm "can choi" vẫn ra "Căn chòi". */
function fold(s: string): string {
  return s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[đĐ]/g, "d").toLowerCase();
}

export default function NotebookListPage() {
  const notebooks = useNotebooks();
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState("");
  const [deepSearch, setDeepSearch] = useState<string | null>(null);
  const [view, setView] = useState<View>(readView);
  // Hướng dẫn lần đầu: tự hiện khi chưa hãng AI nào dùng được; ?welcome=1 (từ Cài đặt → Giới thiệu) mở lại.
  // Mở từ điện thoại: không có hướng dẫn lần đầu, nút tắt / cập nhật (chỉ làm trên máy tính chạy ResearchBook).
  const remoteView = useRemoteView();
  const onboarding = useQuery({
    queryKey: ["onboarding"],
    queryFn: api.onboarding,
    staleTime: Infinity,
    retry: false,
    enabled: !remoteView,
  });
  const [params, setParams] = useSearchParams();
  const [wizardClosed, setWizardClosed] = useState(false);
  const wizardOpen = !remoteView && !wizardClosed && (params.get("welcome") === "1" || !!onboarding.data?.show);
  const closeWizard = (createNotebook: boolean) => {
    setWizardClosed(true);
    if (params.has("welcome")) setParams({}, { replace: true });
    if (createNotebook) setCreating(true);
  };

  useEffect(() => {
    document.title = "ResearchBook";
  }, []);

  // Phím N / Alt+N (components/common/Shortcuts.tsx): mở hộp thoại tạo notebook.
  useEffect(() => {
    const open = () => setCreating(true);
    window.addEventListener(EV_NEW_NOTEBOOK, open);
    return () => window.removeEventListener(EV_NEW_NOTEBOOK, open);
  }, []);

  // Bấm "Tạo notebook" ở bất kỳ đâu: mở hộp thoại Tên / Biểu tượng / Mô tả / Mật khẩu (đều không bắt buộc).
  const handleCreate = () => setCreating(true);

  const changeView = (next: View) => {
    setView(next);
    try {
      localStorage.setItem(VIEW_KEY, next);
    } catch {
      /* trình duyệt chặn lưu trữ */
    }
  };

  const all = notebooks.data ?? [];
  const hasNotebooks = all.length > 0;
  const q = fold(query.trim());
  const shown = q ? all.filter((nb) => fold(nbTitle(nb.title)).includes(q)) : all;

  return (
    <div className="min-h-full">
      <header className="sticky top-0 z-10 border-b border-line/85 bg-canvas/88 backdrop-blur-md">
        <div className="mx-auto flex max-w-[88rem] items-center gap-2.5 px-4 py-3 sm:px-6 lg:px-8">
          {/* Logo + tên: không bôi đen / kéo được (kéo chuột chọn chữ trên thanh đầu trang không tô vào đây). */}
          <img
            src={`${import.meta.env.BASE_URL}favicon.svg`}
            alt=""
            aria-hidden
            draggable={false}
            className="size-9 shrink-0 select-none"
          />
          <span className="select-none font-serif text-[20px] font-medium tracking-tight text-fg max-sm:hidden">ResearchBook</span>

          <div className="ml-auto flex min-w-0 flex-1 items-center justify-end gap-2">
            {hasNotebooks && <SearchBox value={query} onChange={setQuery} />}
            {hasNotebooks && (
              <button
                type="button"
                onClick={() => setDeepSearch(query.trim())}
                title={t("Tìm trong nội dung mọi notebook")}
                aria-label={t("Tìm trong nội dung mọi notebook")}
                className="inline-flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-xl border border-line bg-surface/80 text-fg-2 transition hover:border-line-strong hover:bg-subtle hover:text-fg"
              >
                <FileSearch className="size-4" />
              </button>
            )}
            <WhatsNewButton holdAutoOpen={(!remoteView && onboarding.isPending) || wizardOpen} />
            <LanguagePicker />
            <ThemeToggle />
            <SettingsLink />
            {!remoteView && <ShutdownButton />}
          </div>
        </div>
      </header>

      <WelcomeWizard open={wizardOpen} onDone={closeWizard} />

      {/* Phiên bản + nút Cập nhật: chỉ ở trang này (góc dưới bên trái). */}
      {!remoteView && <VersionBadge />}

      {/* pb-20: hàng thẻ cuối không bị viên phiên bản (cố định góc dưới trái) che khi cuộn hết trang. */}
      <main className="mx-auto max-w-[88rem] px-4 pb-20 pt-8 sm:px-6 sm:pt-10 lg:px-8">
        {/* Màn rộng: chữ tự xuống dòng để hai nút luôn ở bên phải (câu tiếng Pháp / Tây Ban Nha dài hơn tiếng Việt).
            Điện thoại: nút xuống dưới chữ. */}
        <div className="mb-7 flex flex-wrap items-end justify-between gap-4 sm:flex-nowrap">
          <div className="min-w-0 sm:flex-1">
            <h1 className="font-serif text-[28px] font-medium leading-tight tracking-tight text-fg sm:text-[32px]">
              {t("Notebook của bạn")}
            </h1>
            <p className="mt-1 text-sm text-fg-2">
              {t("Mỗi notebook là một bộ tài liệu riêng để đọc sâu, hỏi đáp có trích dẫn và lưu ghi chú.")}
            </p>
          </div>
          {/* Đã có notebook: nút cam ở đây. Chưa có: chỉ có ô viền đứt bên dưới. */}
          {hasNotebooks && (
            <div className="flex shrink-0 items-center gap-2">
              <ViewToggle value={view} onChange={changeView} />
              <Button variant="primary" onClick={handleCreate}>
                <Plus className="size-4" />
                {t("Tạo notebook")}
              </Button>
            </div>
          )}
        </div>

        {notebooks.isPending ? (
          <Spinner />
        ) : notebooks.isError ? (
          <ErrorState message={notebooks.error.message} onRetry={() => notebooks.refetch()} />
        ) : !hasNotebooks ? (
          <EmptyState onCreate={handleCreate} />
        ) : shown.length === 0 ? (
          <NoResults query={query.trim()} onClear={() => setQuery("")} onDeep={() => setDeepSearch(query.trim())} />
        ) : (
          <>
            {q && (
              <p className="mb-3 text-xs text-fg-3" role="status">
                {t("Tìm thấy {n} notebook khớp “{query}”", { n: shown.length, query: query.trim() })}{" "}
                <button
                  type="button"
                  onClick={() => setDeepSearch(query.trim())}
                  className="cursor-pointer font-medium text-accent-text underline-offset-2 hover:underline"
                >
                  {t("Tìm “{query}” trong nội dung", { query: query.trim() })}
                </button>
              </p>
            )}
            {/* Notebook đã ghim đứng đầu thành một nhóm riêng (chỉ ghi tiêu đề nhóm khi có cả hai nhóm). */}
            {groupByPin(shown).map((g) => (
              <section key={g.key} className="mb-7 last:mb-0" aria-label={g.label ?? undefined}>
                {g.label && (
                  <h2 className="mb-2.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-fg-3">
                    {g.key === "pinned" && <Pin className="size-3" aria-hidden />} {g.label}
                  </h2>
                )}
                {view === "grid" ? (
                  <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5">
                    {g.items.map((nb) => (
                      <NotebookCard key={nb.id} nb={nb} />
                    ))}
                  </ul>
                ) : (
                  <NotebookTable notebooks={g.items} />
                )}
              </section>
            ))}
          </>
        )}
      </main>
      {creating && <CreateNotebookDialog onClose={() => setCreating(false)} />}
      {deepSearch !== null && <GlobalSearchDialog initialQuery={deepSearch} onClose={() => setDeepSearch(null)} />}
    </div>
  );
}

// ------------------------------------------------------------------ tìm kiếm & chế độ xem

function SearchBox({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const ref = useRef<HTMLInputElement>(null);

  // Phím "/" để nhảy vào ô tìm kiếm (khi không đang gõ ở ô khác).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
      if (el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))) return;
      e.preventDefault();
      ref.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="relative w-full min-w-0 max-w-sm">
      <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-fg-3" aria-hidden />
      <input
        ref={ref}
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            onChange("");
            e.currentTarget.blur();
          }
        }}
        placeholder={t("Tìm notebook…")}
        aria-label={t("Tìm notebook")}
        className="h-8 w-full rounded-xl border border-line bg-surface/80 pl-8 pr-8 text-[13px] text-fg outline-none transition placeholder:text-fg-3 hover:border-line-strong focus:border-accent focus:bg-surface focus:ring-3 focus:ring-accent-soft [&::-webkit-search-cancel-button]:hidden"
      />
      {value ? (
        <button
          type="button"
          onClick={() => {
            onChange("");
            ref.current?.focus();
          }}
          aria-label={t("Xoá từ khoá")}
          className="absolute right-1.5 top-1/2 -translate-y-1/2 cursor-pointer rounded-md p-1 text-fg-3 transition hover:bg-subtle hover:text-fg"
        >
          <X className="size-3.5" />
        </button>
      ) : (
        <kbd className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 rounded border border-line bg-subtle px-1.5 font-mono text-[10px] leading-4 text-fg-3 max-sm:hidden">
          /
        </kbd>
      )}
    </div>
  );
}

function ViewToggle({ value, onChange }: { value: View; onChange: (v: View) => void }) {
  const options: { key: View; label: string; icon: typeof List }[] = [
    { key: "grid", label: t("Xem dạng thẻ"), icon: LayoutGrid },
    { key: "list", label: t("Xem dạng danh sách"), icon: List },
  ];
  return (
    <div role="group" aria-label={t("Chế độ xem")} className="inline-flex items-center gap-0.5 rounded-xl border border-line bg-subtle/75 p-0.5">
      {options.map(({ key, label, icon: Icon }) => (
        <button
          key={key}
          type="button"
          onClick={() => onChange(key)}
          aria-pressed={value === key}
          aria-label={label}
          title={label}
          className={`inline-flex size-8 cursor-pointer items-center justify-center rounded-lg transition ${
            value === key ? "bg-raised text-accent-text shadow-[0_1px_2px_rgba(25,24,21,0.08)]" : "text-fg-3 hover:text-fg-2"
          }`}
        >
          <Icon className="size-4" />
        </button>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ trạng thái trống

function EmptyState({ onCreate }: { onCreate: () => void }) {
  return (
    <div className="mx-auto mt-2 max-w-2xl">
      <button
        type="button"
        onClick={onCreate}
        className="group flex w-full cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-line-strong/85 bg-surface/55 px-6 py-14 text-center transition hover:border-accent/65 hover:bg-surface focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-60"
      >
        <span className="flex size-12 items-center justify-center rounded-2xl border border-accent/25 bg-accent-soft text-accent-text transition group-hover:bg-accent group-hover:text-accent-fg">
          <Plus className="size-6" />
        </span>
        <span className="font-serif text-[21px] font-medium tracking-tight text-fg">{t("Tạo notebook")}</span>
        <span className="max-w-md text-sm leading-relaxed text-fg-2">{t("Chưa có notebook nào. Hãy tạo notebook đầu tiên để bắt đầu.")}</span>
      </button>

      <div className="mt-8 grid gap-4 text-left sm:grid-cols-3">
        <Feature icon={FileText} title={t("Đa dạng nguồn đọc")}>
          {t("Tải PDF (kể cả bản scan), Word, PowerPoint, Excel, EPUB, OpenDocument, trang web hoặc dán văn bản.")}
        </Feature>
        <Feature icon={Quote} title={t("Đối chiếu trích dẫn")}>
          {t("Mọi luận điểm đều đính kèm mốc [1][2], bấm là mở và tô sáng đoạn gốc.")}
        </Feature>
        <Feature icon={Sparkles} title={t("Tổng hợp tại Studio")}>
          {t("Tạo tóm tắt, báo cáo, slide, bài kiểm tra, thẻ ghi nhớ; tải về Word, PowerPoint hoặc Markdown.")}
        </Feature>
      </div>
    </div>
  );
}

function Feature({ icon: Icon, title, children }: { icon: typeof FileText; title: string; children: string }) {
  return (
    <div className="space-y-1">
      <div className="flex items-center gap-1.5 text-xs font-medium text-fg">
        <Icon className="size-3.5 text-accent-text" /> {title}
      </div>
      <p className="text-xs leading-relaxed text-fg-3">{children}</p>
    </div>
  );
}

function NoResults({ query, onClear, onDeep }: { query: string; onClear: () => void; onDeep: () => void }) {
  return (
    <div className="mx-auto mt-4 flex max-w-md flex-col items-center gap-2.5 py-10 text-center" role="status">
      <span className="flex size-10 items-center justify-center rounded-xl border border-line bg-subtle text-fg-3">
        <SearchX className="size-5" aria-hidden />
      </span>
      <p className="text-sm text-fg-2">{t("Không có notebook nào khớp “{query}”.", { query })}</p>
      <div className="flex flex-wrap justify-center gap-2">
        <Button size="sm" variant="secondary" onClick={onDeep}>
          <FileSearch className="size-3.5" /> {t("Tìm “{query}” trong nội dung", { query })}
        </Button>
        <Button size="sm" variant="ghost" onClick={onClear}>
          {t("Xoá tìm kiếm")}
        </Button>
      </div>
    </div>
  );
}

function groupByPin(list: Notebook[]): { key: string; label: string | null; items: Notebook[] }[] {
  const pinned = list.filter((n) => n.pinned);
  const rest = list.filter((n) => !n.pinned);
  if (!pinned.length || !rest.length) return [{ key: "all", label: null, items: list }];
  return [
    { key: "pinned", label: t("Đã ghim"), items: pinned },
    { key: "rest", label: t("Notebook khác"), items: rest },
  ];
}

/** Nút ghim ở góc thẻ / dòng: đã ghim thì luôn hiện, chưa ghim thì hiện khi rê chuột. Dùng được cả khi đang khoá. */
function PinButton({ nb }: { nb: Notebook }) {
  const pin = usePinNotebook();
  const label = nb.pinned ? t("Bỏ ghim {title}", { title: nbTitle(nb.title) }) : t("Ghim {title} lên đầu", { title: nbTitle(nb.title) });
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        pin.mutate({ id: nb.id, pinned: !nb.pinned });
      }}
      aria-label={label}
      aria-pressed={!!nb.pinned}
      title={nb.pinned ? t("Bỏ ghim") : t("Ghim lên đầu")}
      className={`cursor-pointer rounded-lg p-1.5 transition hover:bg-subtle ${
        nb.pinned
          ? "text-accent-text"
          : "text-fg-3 hover:text-fg sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100 [@media(hover:none)]:opacity-100"
      }`}
    >
      <Pin className={`size-4 ${nb.pinned ? "fill-current" : ""}`} />
    </button>
  );
}

// ------------------------------------------------------------------ thao tác trên một notebook

function useNotebookActions(nb: Notebook) {
  const update = useUpdateNotebook();
  const remove = useDeleteNotebook();
  const onError = (e: Error) => toast(e.message, "error");
  return {
    rename: (title: string) => update.mutate({ id: nb.id, title }, { onError }),
    setEmoji: (emoji: string) => update.mutate({ id: nb.id, emoji }, { onError }),
    remove: async () => {
      const ok = await askConfirm({
        title: t("Xoá notebook?"),
        message: t("Xoá notebook “{title}”? Toàn bộ nguồn, cuộc trò chuyện và ghi chú bên trong sẽ bị xoá vĩnh viễn.", { title: nbTitle(nb.title) }),
        confirmLabel: t("Xoá vĩnh viễn"),
        danger: true,
      });
      if (ok) remove.mutate(nb.id, { onError });
    },
  };
}

/**
 * Menu "⋮" trên thẻ / dòng: gọn, chỉ vài mục. "Đổi biểu tượng" chuyển menu sang bộ chọn emoji (có nút quay
 * lại). "Đặt mật khẩu" chỉ có khi notebook CHƯA có mật khẩu; đổi / gỡ mật khẩu phải vào trong notebook.
 */
function NotebookMenu({ nb, onRename }: { nb: Notebook; onRename: () => void }) {
  const actions = useNotebookActions(nb);
  const pin = usePinNotebook();
  const [view, setView] = useState<"menu" | "emoji">("menu");
  const [settingPassword, setSettingPassword] = useState(false);
  const item =
    "flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left text-[13px] text-fg transition hover:bg-subtle";
  return (
    <>
      <Popover
        align="right"
        side="bottom"
        trigger={(isOpen, toggle) => (
          <button
            type="button"
            aria-label={t("Tuỳ chọn cho {title}", { title: nbTitle(nb.title) })}
            aria-haspopup="menu"
            aria-expanded={isOpen}
            onClick={() => {
              setView("menu");
              toggle();
            }}
            className={`cursor-pointer rounded-lg p-1.5 text-fg-3 transition hover:bg-subtle hover:text-fg ${
              isOpen ? "bg-subtle text-fg" : "sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100 [@media(hover:none)]:opacity-100"
            }`}
          >
            <MoreVertical className="size-4" />
          </button>
        )}
      >
        {(close) =>
          view === "emoji" ? (
            <div>
              <button
                type="button"
                onClick={() => setView("menu")}
                className="mb-1 inline-flex cursor-pointer items-center gap-1 rounded-lg px-1.5 py-1 text-xs font-medium text-fg-3 transition hover:bg-subtle hover:text-fg"
              >
                <ChevronLeft className="size-3.5" /> {t("Đổi biểu tượng")}
              </button>
              <EmojiPicker
                value={nb.emoji}
                onPick={(e) => {
                  close();
                  if (e !== nb.emoji) actions.setEmoji(e);
                }}
              />
            </div>
          ) : (
            <div className="w-48">
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  close();
                  pin.mutate({ id: nb.id, pinned: !nb.pinned });
                }}
                className={item}
              >
                {nb.pinned ? (
                  <PinOff className="size-4 text-fg-3" aria-hidden />
                ) : (
                  <Pin className="size-4 text-fg-3" aria-hidden />
                )}
                {nb.pinned ? t("Bỏ ghim") : t("Ghim lên đầu")}
              </button>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  close();
                  onRename();
                }}
                className={item}
              >
                <Pencil className="size-4 text-fg-3" aria-hidden /> {t("Đổi tên")}
              </button>
              <button type="button" role="menuitem" onClick={() => setView("emoji")} className={item}>
                <SmilePlus className="size-4 text-fg-3" aria-hidden />
                <span className="flex-1">{t("Đổi biểu tượng")}</span>
                <span className="font-emoji text-sm leading-none" aria-hidden>
                  {nb.emoji || "📒"}
                </span>
              </button>
              {!nb.has_password && (
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    close();
                    setSettingPassword(true);
                  }}
                  className={item}
                >
                  <KeyRound className="size-4 text-fg-3" aria-hidden /> {t("Đặt mật khẩu")}
                </button>
              )}
              <div className="my-1 border-t border-line" />
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  close();
                  void actions.remove();
                }}
                className={`${item} text-danger hover:bg-danger-soft`}
              >
                <Trash2 className="size-4" aria-hidden /> {t("Xoá")}
              </button>
            </div>
          )
        }
      </Popover>
      {settingPassword && <PasswordDialog nb={nb} lockAfter onClose={() => setSettingPassword(false)} />}
    </>
  );
}

/** Mở notebook khi bấm / Enter (trừ lúc đang đổi tên). */
function useOpen(nb: Notebook, editing: boolean) {
  const navigate = useNavigate();
  const open = () => {
    if (!editing) navigate(`/notebook/${nb.id}`);
  };
  return {
    role: "link" as const,
    tabIndex: 0,
    onClick: open,
    onKeyDown: (e: React.KeyboardEvent) => e.key === "Enter" && e.target === e.currentTarget && open(),
  };
}

// ------------------------------------------------------------------ dạng thẻ

function NotebookCard({ nb }: { nb: Notebook }) {
  const [editing, setEditing] = useState(false);
  const actions = useNotebookActions(nb);
  const openProps = useOpen(nb, editing);

  return (
    <li
      {...openProps}
      className="rb-card-interactive group relative flex h-48 cursor-pointer flex-col rounded-2xl border border-line bg-surface p-4 hover:-translate-y-0.5 hover:border-line-strong focus-visible:outline-2 focus-visible:outline-accent"
    >
      <div className="flex items-start justify-between">
        {nb.locked ? (
          <LockedEmoji emoji={nb.emoji} className="size-10 rounded-xl text-xl" />
        ) : (
          <EmojiButton
            value={nb.emoji}
            onChange={actions.setEmoji}
            className="flex size-10 items-center justify-center rounded-xl border border-line/80 bg-subtle/70 text-xl leading-none"
          />
        )}
        <div className="flex items-center" onClick={(e) => e.stopPropagation()}>
          <PinButton nb={nb} />
          {!nb.locked && <NotebookMenu nb={nb} onRename={() => setEditing(true)} />}
        </div>
      </div>

      <div className="mt-auto">
        {editing ? (
          <div onClick={(e) => e.stopPropagation()}>
            <TitleEditor
              initial={nbTitle(nb.title)}
              onSave={(title) => {
                setEditing(false);
                actions.rename(title);
              }}
              onCancel={() => setEditing(false)}
              className="font-serif text-base font-medium"
            />
          </div>
        ) : (
          <h2 className="line-clamp-2 font-serif text-[18.5px] font-medium leading-snug text-fg">{nbTitle(nb.title)}</h2>
        )}
        <div className="mt-2.5 flex items-center justify-between border-t border-line/65 pt-2 text-xs text-fg-3">
          <span>{fmtDate(nb.updated_at)}</span>
          {nb.locked ? (
            <LockBadge />
          ) : (
            <span className="rounded-md bg-subtle px-1.5 py-0.5 text-[11px] font-medium text-fg-2">
              {t("{n} nguồn", { n: nb.source_count })}
            </span>
          )}
        </div>
      </div>
    </li>
  );
}

/**
 * Biểu tượng của notebook đang khoá: chỉ hiển thị (đổi biểu tượng / tên / xoá phải mở khoá trước,
 * vào notebook rồi dùng Tuỳ chỉnh).
 */
function LockedEmoji({ emoji, className }: { emoji: string | null; className: string }) {
  return (
    <span className={`font-emoji relative flex shrink-0 items-center justify-center border border-line/80 bg-subtle/70 leading-none ${className}`}>
      {emoji || "📒"}
      <span className="absolute -bottom-1 -right-1 flex size-[18px] items-center justify-center rounded-full border-2 border-surface bg-fg-2 text-surface">
        <LockKeyhole className="size-2.5" aria-hidden />
      </span>
    </span>
  );
}

/** Notebook có mật khẩu, chưa mở khoá: không hiện số nguồn. */
function LockBadge() {
  return (
    <span
      title={t("Notebook có mật khẩu - bấm để mở")}
      className="inline-flex items-center gap-1 rounded-md bg-subtle px-1.5 py-0.5 text-[11px] font-medium text-fg-2"
    >
      <LockKeyhole className="size-3" /> {t("Đang khoá")}
    </span>
  );
}

// ------------------------------------------------------------------ dạng danh sách (hàng ngang)

const ROW_COLS = "grid-cols-[minmax(0,1fr)_4.5rem] sm:grid-cols-[minmax(0,1fr)_6.5rem_8.5rem_4.5rem]";

function NotebookTable({ notebooks }: { notebooks: Notebook[] }) {
  return (
    <div className="rb-card overflow-hidden rounded-2xl border border-line bg-surface">
      <div
        className={`hidden items-center gap-3 border-b border-line bg-subtle/45 px-4 py-2 text-[11px] font-semibold uppercase tracking-wider text-fg-3 sm:grid ${ROW_COLS}`}
        aria-hidden
      >
        <span>{t("Tên")}</span>
        <span>{t("Nguồn")}</span>
        <span>{t("Cập nhật")}</span>
        <span />
      </div>
      <ul className="divide-y divide-line">
        {notebooks.map((nb) => (
          <NotebookRow key={nb.id} nb={nb} />
        ))}
      </ul>
    </div>
  );
}

function NotebookRow({ nb }: { nb: Notebook }) {
  const [editing, setEditing] = useState(false);
  const actions = useNotebookActions(nb);
  const openProps = useOpen(nb, editing);
  const date = fmtDate(nb.updated_at);

  return (
    <li
      {...openProps}
      className={`group grid cursor-pointer items-center gap-3 px-4 py-2.5 transition hover:bg-subtle/50 focus-visible:bg-subtle/50 focus-visible:outline-none ${ROW_COLS}`}
    >
      <div className="flex min-w-0 items-center gap-3">
        {nb.locked ? (
          <LockedEmoji emoji={nb.emoji} className="size-9 rounded-lg text-lg" />
        ) : (
          <EmojiButton
            value={nb.emoji}
            onChange={actions.setEmoji}
            className="flex size-9 items-center justify-center rounded-lg border border-line/80 bg-subtle/70 text-lg leading-none"
          />
        )}
        <div className="min-w-0 flex-1">
          {editing ? (
            <div onClick={(e) => e.stopPropagation()}>
              <TitleEditor
                initial={nbTitle(nb.title)}
                onSave={(title) => {
                  setEditing(false);
                  actions.rename(title);
                }}
                onCancel={() => setEditing(false)}
                className="font-serif text-[15px] font-medium"
              />
            </div>
          ) : (
            <span className="flex min-w-0 items-center gap-1.5">
              <span className="truncate font-serif text-[15.5px] font-medium text-fg">{nbTitle(nb.title)}</span>
              {nb.has_password && <LockKeyhole className="size-3.5 shrink-0 text-fg-3" aria-label={t("Có mật khẩu")} />}
            </span>
          )}
          <span className="block text-xs text-fg-3 sm:hidden">
            {nb.locked ? t("Đang khoá") : t("{n} nguồn", { n: nb.source_count })} · {date}
          </span>
        </div>
      </div>
      <span className="hidden text-xs text-fg-2 sm:block">
        {nb.locked ? <LockBadge /> : t("{n} nguồn", { n: nb.source_count })}
      </span>
      <span className="hidden text-xs tabular-nums text-fg-3 sm:block">{date}</span>
      <div className="flex justify-end" onClick={(e) => e.stopPropagation()}>
        <PinButton nb={nb} />
        {!nb.locked && <NotebookMenu nb={nb} onRename={() => setEditing(true)} />}
      </div>
    </li>
  );
}
