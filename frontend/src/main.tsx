import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { ConnectionBanner, ErrorBoundary } from "./components/common/AppGuards";
import { ConfirmHost, Toaster } from "./components/common/ui";
import { SystemOverlay } from "./components/common/SystemControls";
import { NotebookLockGuard } from "./components/notebook/NotebookLockGuard";
import { RemoteLoginGate } from "./components/remote/RemoteLoginGate";
import { GlobalShortcuts } from "./components/common/Shortcuts";
import { initFont } from "./lib/font";
import { initTheme } from "./lib/theme";
import { LangRoot, initLang } from "./i18n";
import "@fontsource-variable/literata/opsz.css";
import "@fontsource-variable/literata/opsz-italic.css";
import "@fontsource-variable/inter/opsz.css";
import "@fontsource-variable/inter/opsz-italic.css";
import "@fontsource-variable/jetbrains-mono/wght.css";
// Font tuỳ chọn (Tuỳ chỉnh → Font chữ). Trình duyệt chỉ tải file .woff2 khi font đó thực sự được dùng.
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/400-italic.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "@fontsource-variable/lora/wght.css";
import "@fontsource-variable/lora/wght-italic.css";
import "./index.css";

// Chuyển trang trong ResearchBook THAY mục lịch sử hiện tại thay vì thêm mục mới. Nhờ vậy tab mở ResearchBook
// luôn chỉ có một mục lịch sử và nút Tắt đóng được tab: trình duyệt chỉ cho trang tự đóng tab khi tab chưa đi
// qua trang nào khác (còn không thì chỉ để lại trang trống about:blank). Quay lại dùng các nút ← trong app.
// Phải đặt TRƯỚC khi router chạy (router gọi window.history.pushState mỗi lần chuyển trang).
const replaceHistory = window.history.replaceState.bind(window.history);
window.history.pushState = (data: unknown, unused: string, url?: string | URL | null) => replaceHistory(data, unused, url);

initTheme(); // đặt sáng/tối trước khi render để không bị nháy màu
initFont(); // font chữ đã chọn (Tuỳ chỉnh → Font chữ)

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 10_000 },
  },
});

// Đổi ngôn ngữ: báo mọi query tải lại để chữ do máy chủ gửi (nhãn, thông báo) cũng đổi theo.
const refetchAll = () => void queryClient.invalidateQueries();

// Nạp bản dịch của ngôn ngữ đã chọn trước khi vẽ (tiếng Việt mặc định: không cần tải gì).
void initLang().finally(() =>
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <LangRoot onChange={refetchAll}>
          <BrowserRouter>
            <ErrorBoundary>
              <RemoteLoginGate>
                <App />
              </RemoteLoginGate>
            </ErrorBoundary>
            <ConnectionBanner />
            <ConfirmHost />
            <Toaster />
            <SystemOverlay />
            <NotebookLockGuard />
            <GlobalShortcuts />
          </BrowserRouter>
        </LangRoot>
      </QueryClientProvider>
    </StrictMode>,
  ),
);
