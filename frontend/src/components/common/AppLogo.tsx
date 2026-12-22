import { useEffect, useState } from "react";
import { useFestiveLogo } from "../../lib/festiveLogo";
import { useRemoteSession } from "../remote/session";

// Trong hình lễ hội (khung 128 x 128), quyển sách chỉ chiếm phần dưới, phần trên chừa cho trang trí: tâm sách ở 85,5.
// Vẽ hình to hơn ô logo SCALE lần và kéo lên để tâm SÁCH nằm đúng giữa ô: sách thẳng hàng với chữ bên cạnh, phần trang
// trí tràn ra ngoài ô mà không làm ô (và thanh đầu trang) cao thêm.
// 44 / 36: ở thanh đầu trang (ô 36 px) phần trang trí vừa chạm tới mép trên của trang, to hơn là bị cắt.
const SCALE = 44 / 36;
const BOOK_CENTER = 85.5 / 128;

/**
 * Logo ResearchBook. Đã cài "Logo theo dịp lễ" (Cài đặt → Bộ cài) và đang bật: hình của hôm nay; không thì logo mặc định.
 * `size`: cạnh của ô logo (px), cũng là chỗ logo chiếm trong hàng.
 */
export function AppLogo({ size }: { size: number }) {
  const installed = useRemoteSession().data?.festive_logos ?? false;
  const { enabled, icon } = useFestiveLogo();
  const [broken, setBroken] = useState<string | null>(null);
  useEffect(() => setBroken(null), [installed]);

  const rem = (px: number) => `${px / 16}rem`;
  const box = { width: rem(size), height: rem(size) };
  if (!installed || !enabled || broken === icon) {
    return (
      <img
        src={`${import.meta.env.BASE_URL}favicon.svg`}
        alt=""
        aria-hidden
        draggable={false}
        className="shrink-0 select-none"
        style={box}
      />
    );
  }
  const drawn = size * SCALE;
  return (
    <span aria-hidden className="relative block shrink-0 select-none" style={box}>
      <img
        src={`${import.meta.env.BASE_URL}holiday-logos/${icon}.svg`}
        alt=""
        draggable={false}
        onError={() => setBroken(icon)}
        className="pointer-events-none absolute max-w-none"
        style={{
          width: rem(drawn),
          height: rem(drawn),
          left: rem((size - drawn) / 2),
          top: rem(size / 2 - drawn * BOOK_CENTER),
        }}
      />
    </span>
  );
}
