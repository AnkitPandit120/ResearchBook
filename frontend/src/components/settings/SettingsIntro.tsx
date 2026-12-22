import type { ComponentType, ReactNode } from "react";

/**
 * Khối giới thiệu đầu mỗi tab Cài đặt (AI & API key, Đọc hiểu nguồn, Chi phí & sao lưu, Bộ cài, Điện thoại...).
 * Trang Cài đặt rộng (76rem): nếu chỉ giới hạn bề rộng chữ thì nửa phải của thẻ trống trơn. Màn rộng chia hai cột:
 * tiêu đề + mô tả (+ nút) bên trái, khung gợi ý (points) hoặc phần bên cạnh (aside: công tắc, số liệu...) bên phải;
 * không có gì để đặt bên phải thì mô tả trải hết bề ngang. Màn hẹp xếp chồng như cũ. children: phần thêm bên dưới,
 * trải hết bề ngang (vd. hàng "Thêm nhà cung cấp tuỳ chỉnh").
 */

export interface IntroPoint {
  icon: ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  text: ReactNode;
  /** Biểu tượng màu nhấn (mặc định) hoặc xám (ghi chú phụ như bảo mật). */
  muted?: boolean;
}

export function SettingsIntro({
  icon: Icon,
  title,
  description,
  points,
  aside,
  actions,
  children,
}: {
  icon: ComponentType<{ className?: string }>;
  title: ReactNode;
  description: ReactNode;
  points?: IntroPoint[];
  /** Phần bên phải thay cho khung gợi ý (vd. công tắc bật / tắt). */
  aside?: ReactNode;
  /** Nút thao tác ngay dưới mô tả. */
  actions?: ReactNode;
  children?: ReactNode;
}) {
  const side = points?.length ? (
    <ul className="space-y-2.5 rounded-xl border border-line bg-subtle/45 p-4 text-[13px] leading-relaxed text-fg-2">
      {points.map(({ icon: P, text, muted }, i) => (
        <li key={i} className="flex items-start gap-2.5">
          <P className={`mt-[3px] size-3.5 shrink-0 ${muted ? "text-fg-3" : "text-accent-text"}`} aria-hidden />
          <span className="min-w-0">{text}</span>
        </li>
      ))}
    </ul>
  ) : (
    aside
  );
  return (
    <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
      <div className={side ? "grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,24rem)] lg:items-start lg:gap-8" : ""}>
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
            <Icon className="size-5 shrink-0 text-accent-text" /> {title}
          </h2>
          <div className="mt-1.5 text-sm leading-relaxed text-fg-2">{description}</div>
          {actions && <div className="mt-4 flex flex-wrap gap-2.5">{actions}</div>}
        </div>
        {side && <div className="min-w-0 lg:pt-1">{side}</div>}
      </div>
      {children}
    </section>
  );
}
