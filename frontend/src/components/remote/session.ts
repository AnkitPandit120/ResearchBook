import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/client";

export const REMOTE_SESSION_KEY = ["remote-session"] as const;

/**
 * Trạng thái đăng nhập (và đã cài bộ logo theo dịp lễ chưa: RemoteLoginGate đợi câu trả lời này rồi mới vẽ giao diện nên
 * logo đúng ngay từ đầu, không nháy). Trên điện thoại hỏi lại máy chủ mỗi 30 giây và mỗi khi quay lại tab: bị đăng xuất
 * từ máy tính (hoặc đổi mật khẩu) thì điện thoại về màn hình đăng nhập ngay, không đợi tới lần bấm tiếp theo.
 */
export function useRemoteSession() {
  return useQuery({
    queryKey: REMOTE_SESSION_KEY,
    queryFn: api.remoteSession,
    retry: false,
    staleTime: 20_000,
    refetchOnWindowFocus: (q) => !!q.state.data?.remote,
    refetchInterval: (q) => (q.state.data?.remote && q.state.data.authenticated ? 30_000 : false),
  });
}

/** Đang mở từ điện thoại (cổng HTTPS cho điện thoại) hay trên chính máy tính chạy ResearchBook. */
export function useRemoteView(): boolean {
  return !!useRemoteSession().data?.remote;
}
