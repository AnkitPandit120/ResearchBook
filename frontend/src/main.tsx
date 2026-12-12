import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { ConnectionBanner, ErrorBoundary } from "./components/common/AppGuards";
import { ConfirmHost, Toaster } from "./components/common/ui";
import { SystemOverlay } from "./components/common/SystemControls";
import { NotebookLockGuard } from "./components/notebook/NotebookLockGuard";
import { initFont } from "./lib/font";
import { initTheme } from "./lib/theme";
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

initTheme(); // đặt sáng/tối trước khi render để không bị nháy màu
initFont(); // font chữ đã chọn (Tuỳ chỉnh → Font chữ)

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 10_000 },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ErrorBoundary>
          <App />
        </ErrorBoundary>
        <ConnectionBanner />
        <ConfirmHost />
        <Toaster />
        <SystemOverlay />
        <NotebookLockGuard />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
