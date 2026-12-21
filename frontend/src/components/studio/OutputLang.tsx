import { useQuery } from "@tanstack/react-query";
import { Languages } from "lucide-react";
import { api } from "../../api/client";
import type { StudioLang } from "../../api/types";
import { tr } from "../../i18n";

/**
 * Ngôn ngữ kết quả Studio (theo "Ngôn ngữ trả lời" của notebook) - dòng nhỏ trong hộp thoại Studio để người dùng biết
 * kết quả sẽ viết bằng tiếng gì. Máy chủ tính sẵn (GET /notebooks/{id}/studio/lang): cố định -> ngôn ngữ đó; Mặc định
 * -> ngôn ngữ của phần mô tả người dùng nhập, để trống thì ngôn ngữ chính của tài liệu, rồi tiếng Việt.
 */

/** Tên tự gọi của ngôn ngữ (như nút chọn ngôn ngữ: không dịch). */
// i18n-ignore: tên riêng (cả khối dưới)
const NATIVE: Record<string, string> = {
  vi: "Tiếng Việt", // i18n-ignore
  en: "English",
  fr: "Français", // i18n-ignore
  zh: "简体中文",
  es: "Español", // i18n-ignore
  de: "Deutsch",
};

/** Hộp thoại mở lại là hỏi lại (đổi Ngôn ngữ trả lời / bật tắt nguồn thì thấy ngay). */
export function useStudioLang(notebookId: string) {
  return useQuery({
    queryKey: ["studio-lang", notebookId],
    queryFn: () => api.studioLang(notebookId),
    staleTime: 0,
    retry: false,
  });
}

export function OutputLangNote({ info }: { info: StudioLang | undefined }) {
  if (!info) return null;
  const lang = <b className="font-medium text-fg-2">{NATIVE[info.lang] ?? info.lang}</b>;
  return (
    <p className="flex items-start gap-1.5 text-xs leading-relaxed text-fg-3">
      <Languages className="mt-0.5 size-3.5 shrink-0" aria-hidden />
      <span className="min-w-0">
        {info.setting === "auto"
          ? tr("Ngôn ngữ kết quả: theo ngôn ngữ phần mô tả của bạn; để trống hoặc không nhận ra thì dùng {lang}.", {
              lang,
            })
          : tr("Ngôn ngữ kết quả: {lang} (theo Ngôn ngữ trả lời của notebook).", { lang })}
      </span>
    </p>
  );
}
