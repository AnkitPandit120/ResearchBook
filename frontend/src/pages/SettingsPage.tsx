import { useEffect } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, BrainCircuit, HardDrive, Info, KeyRound, PackagePlus, PiggyBank, Smartphone } from "lucide-react";
import { ThemeToggle } from "../components/common/ThemeToggle";
import { AboutPanel } from "../components/settings/AboutPanel";
import { AddonsPanel } from "../components/settings/AddonsPanel";
import { AIProvidersPanel } from "../components/settings/AIProvidersPanel";
import { EmbeddingPanel } from "../components/settings/EmbeddingPanel";
import { RemotePanel } from "../components/settings/RemotePanel";
import { useRemoteView } from "../components/remote/RemoteLoginGate";
import { StoragePanel } from "../components/settings/StoragePanel";
import { UsageBackupPanel } from "../components/settings/UsageBackupPanel";

const TABS = [
  { key: "ai", label: "AI & API key", icon: KeyRound },
  { key: "embedding", label: "Đọc hiểu nguồn", icon: BrainCircuit },
  { key: "usage", label: "Chi phí & sao lưu", icon: PiggyBank },
  { key: "storage", label: "Lưu trữ", icon: HardDrive },
  { key: "addons", label: "Bộ cài", icon: PackagePlus },
  { key: "remote", label: "Điện thoại", icon: Smartphone },
  { key: "about", label: "Giới thiệu", icon: Info },
] as const;
type TabKey = (typeof TABS)[number]["key"];

/** Trang Cài đặt (biểu tượng bánh răng): AI & API key, Đọc hiểu nguồn, Chi phí & sao lưu, Lưu trữ, Bộ cài, Điện thoại, Giới thiệu. */
export default function SettingsPage() {
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const remoteView = useRemoteView();
  const requested = params.get("tab");
  const tab: TabKey = TABS.some((t) => t.key === requested) ? (requested as TabKey) : "ai";

  // Mở từ trong ứng dụng (notebook / trang đầu) -> quay lại đúng trang đó; mở thẳng bằng
  // đường dẫn (không có trang trước) -> về danh sách notebook.
  const from = (location.state as { from?: string } | null)?.from;
  const fromNotebook = !!from?.startsWith("/notebook/");
  const backLabel = fromNotebook ? "Quay lại notebook" : "Về danh sách notebook";
  const goBack = () => navigate(from?.startsWith("/") ? from : "/");

  useEffect(() => {
    document.title = "Cài đặt · ResearchBook";
  }, []);

  return (
    <div className="min-h-full">
      <header className="sticky top-0 z-10 border-b border-line/85 bg-canvas/88 backdrop-blur-md">
        <div className="mx-auto flex max-w-4xl items-center gap-2 px-4 py-3 sm:px-6">
          <button
            type="button"
            onClick={goBack}
            className="inline-flex size-8 cursor-pointer items-center justify-center rounded-lg text-fg-2 transition hover:bg-subtle hover:text-fg"
            aria-label={backLabel}
            title={backLabel}
          >
            <ArrowLeft className="size-[18px]" />
          </button>
          <h1 className="font-serif text-[19px] font-medium tracking-tight text-fg">Cài đặt</h1>
          <div className="ml-auto flex items-center gap-2">
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 py-6 sm:px-6 sm:py-8">
        <div
          role="tablist"
          aria-label="Mục cài đặt"
          className="mb-6 inline-flex max-w-full gap-0.5 overflow-x-auto rounded-xl border border-line bg-subtle/75 p-0.5"
        >
          {TABS.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              title={label}
              // Giữ nguyên state (trang đã mở Cài đặt) khi đổi tab để nút quay lại vẫn đúng.
              onClick={() => setParams(key === "ai" ? {} : { tab: key }, { replace: true, state: location.state })}
              className={`inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12.5px] transition sm:px-3.5 sm:text-[13px] ${
                tab === key
                  ? "bg-raised font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.06)]"
                  : "text-fg-2 hover:text-fg"
              }`}
            >
              <Icon className={`size-3.5 ${tab === key ? "text-accent-text" : ""}`} />
              {/* Màn rất hẹp: tab chưa chọn chỉ hiện biểu tượng (tên ở tooltip). */}
              <span className={tab === key ? "" : "max-[379px]:sr-only"}>{label}</span>
            </button>
          ))}
        </div>
        {remoteView && (
          <p className="mb-4 rounded-xl border border-line bg-subtle/60 px-3.5 py-2.5 text-[13px] leading-relaxed text-fg-2">
            Đang mở từ thiết bị khác: chỉ xem được cài đặt. Đổi API key, sao lưu, Bộ cài, cập nhật… làm trên máy tính chạy
            ResearchBook.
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
