import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Spinner } from "./components/common/Status";
import NotebookListPage from "./pages/NotebookListPage";

// Trang notebook (chat, markdown...) tải riêng: trang danh sách mở nhanh hơn trên máy yếu.
const NotebookPage = lazy(() => import("./pages/NotebookPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/" element={<NotebookListPage />} />
        <Route path="/notebook/:id" element={<NotebookPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        {/* Đường dẫn cũ của trang Chi phí & sao lưu (nay là một tab trong Cài đặt). */}
        <Route path="/usage" element={<Navigate to="/settings?tab=usage" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
