import { useId } from "react";
import type { Lang } from "./index";

/**
 * Cờ vẽ bằng SVG (Windows không hiển thị emoji cờ 🇻🇳 mà chỉ hiện chữ "VN").
 * Mọi cờ cùng khung 3:2, bo góc nhẹ, có viền mảnh để cờ nền trắng / sáng vẫn rõ trên nền sáng.
 */
export function Flag({ lang, className = "h-3.5 w-5" }: { lang: Lang; className?: string }) {
  const clip = useId();
  return (
    <svg
      viewBox="0 0 30 20"
      preserveAspectRatio="xMidYMid slice"
      className={`shrink-0 overflow-hidden rounded-[3px] ring-1 ring-black/10 dark:ring-white/15 ${className}`}
      aria-hidden
    >
      {lang === "vi" && (
        <>
          <rect width="30" height="20" fill="#DA251D" />
          <polygon
            fill="#FFFF00"
            points="15,4 16.347,8.146 20.706,8.146 17.18,10.708 18.527,14.854 15,12.292 11.473,14.854 12.82,10.708 9.294,8.146 13.653,8.146"
          />
        </>
      )}
      {lang === "en" && <UnionJack id={clip} />}
      {lang === "fr" && (
        <>
          <rect width="10" height="20" fill="#000091" />
          <rect x="10" width="10" height="20" fill="#FFFFFF" />
          <rect x="20" width="10" height="20" fill="#E1000F" />
        </>
      )}
      {lang === "zh" && (
        <>
          <rect width="30" height="20" fill="#EE1C25" />
          <g fill="#FFFF00">
            <polygon points="5,2 5.674,4.073 7.853,4.073 6.09,5.354 6.763,7.427 5,6.146 3.237,7.427 3.91,5.354 2.147,4.073 4.326,4.073" />
            <polygon points="9.143,2.514 9.62,1.966 9.246,1.343 9.914,1.628 10.391,1.08 10.328,1.803 10.996,2.088 10.288,2.251 10.224,2.975 9.851,2.352" />
            <polygon points="11.01,4.141 11.662,3.821 11.56,3.102 12.065,3.624 12.718,3.304 12.378,3.946 12.884,4.467 12.168,4.343 11.829,4.985 11.726,4.266" />
            <polygon points="11.038,6.725 11.765,6.699 11.964,6.001 12.213,6.683 12.939,6.657 12.367,7.105 12.616,7.787 12.014,7.382 11.442,7.83 11.641,7.131" />
            <polygon points="9.219,8.375 9.899,8.632 10.353,8.064 10.319,8.79 10.999,9.046 10.298,9.239 10.265,9.964 9.865,9.357 9.165,9.55 9.618,8.982" />
          </g>
        </>
      )}
      {lang === "es" && (
        <>
          <rect width="30" height="20" fill="#AA151B" />
          <rect y="5" width="30" height="10" fill="#F1BF00" />
        </>
      )}
      {lang === "de" && (
        <>
          <rect width="30" height="20" fill="#000000" />
          <rect y="6.667" width="30" height="6.667" fill="#DD0000" />
          <rect y="13.333" width="30" height="6.667" fill="#FFCE00" />
        </>
      )}
    </svg>
  );
}

/** Cờ Vương quốc Anh vẽ trong khung 3:2 (dải chéo đỏ lệch theo chiều kim đồng hồ như cờ thật). */
function UnionJack({ id }: { id: string }) {
  const diag = `${id}-d`;
  return (
    <>
      <defs>
        <clipPath id={diag}>
          <path d="M15,10 h15 v10 z v10 h-15 z h-15 v-10 z v-10 h15 z" />
        </clipPath>
      </defs>
      <rect width="30" height="20" fill="#012169" />
      <path d="M0,0 L30,20 M30,0 L0,20" stroke="#FFFFFF" strokeWidth="4" />
      <path d="M0,0 L30,20 M30,0 L0,20" stroke="#C8102E" strokeWidth="2.6" clipPath={`url(#${diag})`} />
      <path d="M15,0 v20 M0,10 h30" stroke="#FFFFFF" strokeWidth="6.6" />
      <path d="M15,0 v20 M0,10 h30" stroke="#C8102E" strokeWidth="4" />
    </>
  );
}
