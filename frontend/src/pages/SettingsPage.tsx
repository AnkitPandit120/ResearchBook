import { useEffect } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, BrainCircuit, HardDrive, Info, KeyRound, PackagePlus, PiggyBank, Plug, Smartphone } from "lucide-react";
import { ThemeToggle } from "../components/common/ThemeToggle";
import { LanguagePicker } from "../components/common/LanguagePicker";
import { AboutPanel } from "../components/settings/AboutPanel";
import { AddonsPanel } from "../components/settings/AddonsPanel";
import { AIProvidersPanel } from "../components/settings/AIProvidersPanel";
import { EmbeddingPanel } from "../components/settings/EmbeddingPanel";
import { McpPanel } from "../components/settings/McpPanel";
import { RemotePanel } from "../components/settings/RemotePanel";
import { useRemoteView } from "../components/remote/RemoteLoginGate";
import { StoragePanel } from "../components/settings/StoragePanel";
import { UsageBackupPanel } from "../components/settings/UsageBackupPanel";
import { N, t } from "../i18n";

// label = tên đầy đủ (tooltip, nơi khác nhắc tới tab); tab = tên trên hàng tab: tiếng Việt giống hệt, ngôn ngữ dài hơn
// (Pháp, Tây Ban Nha...) dùng tên gọn để cả hàng luôn vừa MỘT dòng như tiếng Việt (đã đo: mọi ngôn ngữ <= bản tiếng Việt).
const TABS = [
  { key: "ai", label: N("AI & API key"), tab: N("AI & API key||tab"), icon: KeyRound },
  { key: "embedding", label: N("Đọc hiểu nguồn"), tab: N("Đọc hiểu nguồn||tab"), icon: BrainCircuit },
  { key: "usage", label: N("Chi phí & sao lưu"), tab: N("Chi phí & sao lưu||tab"), icon: PiggyBank },
  { key: "storage", label: N("Lưu trữ"), tab: N("Lưu trữ||tab"), icon: HardDrive },
  { key: "addons", label: N("Bộ cài"), tab: N("Bộ cài||tab"), icon: PackagePlus },
  { key: "mcp", label: "MCP", tab: "MCP", icon: Plug },
  { key: "remote", label: N("Điện thoại"), tab: N("Điện thoại||tab"), icon: Smartphone },
  { key: "about", label: N("Giới thiệu"), tab: N("Giới thiệu||tab"), icon: Info },
] as const;
type TabKey = (typeof TABS)[number]["key"];

/** Trang Cài đặt (biểu tượng bánh răng): AI & API key, Đọc hiểu nguồn, Chi phí & sao lưu, Lưu trữ, Bộ cài, MCP, Điện thoại, Giới thiệu. */
export default function SettingsPage() {
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const remoteView = useRemoteView();
  const requested = params.get("tab");
  const tab: TabKey = TABS.some((item) => item.key === requested) ? (requested as TabKey) : "ai";

  // Mở từ trong ứng dụng (notebook / trang đầu) -> quay lại đúng trang đó; mở thẳng bằng
  // đường dẫn (không có trang trước) -> về danh sách notebook.
  const from = (location.state as { from?: string } | null)?.from;
  const fromNotebook = !!from?.startsWith("/notebook/");
  const backLabel = fromNotebook ? t("Quay lại notebook") : t("Về danh sách notebook");
  const goBack = () => navigate(from?.startsWith("/") ? from : "/");

  useEffect(() => {
    document.title = t("Cài đặt · ResearchBook");
  }, []);

  return (
    <div className="min-h-full">
      <header className="sticky top-0 z-10 border-b border-line/85 bg-canvas/88 backdrop-blur-md">
        <div className="mx-auto flex max-w-[76rem] items-center gap-2 px-4 py-3 sm:px-6 lg:px-8">
          <button
            type="button"
            onClick={goBack}
            className="inline-flex size-8 cursor-pointer items-center justify-center rounded-lg text-fg-2 transition hover:bg-subtle hover:text-fg"
            aria-label={backLabel}
            title={backLabel}
          >
            <ArrowLeft className="size-[18px]" />
          </button>
          <h1 className="font-serif text-[19px] font-medium tracking-tight text-fg">{t("Cài đặt")}</h1>
          <div className="ml-auto flex items-center gap-2">
            <LanguagePicker />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[76rem] px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
        {/* Luôn một hàng, trải hết bề ngang (các tab chia đều); màn hẹp (điện thoại) thì cuộn ngang. */}
        <div
          role="tablist"
          aria-label={t("Mục cài đặt")}
          className="mb-6 flex w-full gap-0.5 overflow-x-auto rounded-xl border border-line bg-subtle/75 p-0.5"
        >
          {TABS.map(({ key, label, tab: short, icon: Icon }) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              title={t(label)}
              // Giữ nguyên state (trang đã mở Cài đặt) khi đổi tab để nút quay lại vẫn đúng.
              onClick={() => setParams(key === "ai" ? {} : { tab: key }, { replace: true, state: location.state })}
              className={`inline-flex shrink-0 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[12.5px] transition sm:flex-1 sm:px-3.5 sm:text-[13px] ${
                tab === key
                  ? "bg-raised font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.06)]"
                  : "text-fg-2 hover:text-fg"
              }`}
            >
              <Icon className={`size-3.5 ${tab === key ? "text-accent-text" : ""}`} />
              {/* Màn rất hẹp: tab chưa chọn chỉ hiện biểu tượng (tên ở tooltip). */}
              <span className={tab === key ? "" : "max-[379px]:sr-only"}>{t(short)}</span>
            </button>
          ))}
        </div>
        {remoteView && (
          <p className="mb-4 rounded-xl border border-line bg-subtle/60 px-3.5 py-2.5 text-[13px] leading-relaxed text-fg-2">
            {t(
              "Đang mở từ thiết bị khác: chỉ xem được cài đặt. Đổi API key, sao lưu, Bộ cài, cập nhật… làm trên máy tính chạy ResearchBook.",
            )}
          </p>
        )}
        <div role="tabpanel">
          {tab === "ai" ? (
            <AIProvidersPanel />
          ) : tab === "embedding" ? (
            <EmbeddingPanel />
          ) : tab === "usage" ? (
            <UsageBackupPanel />
          ) : tab === "storage" ? (
            <StoragePanel />
          ) : tab === "addons" ? (
            <AddonsPanel />
          ) : tab === "mcp" ? (
            <McpPanel />
          ) : tab === "remote" ? (
            <RemotePanel />
          ) : (
            <AboutPanel />
          )}
        </div>
      </main>
    </div>
  );
}
