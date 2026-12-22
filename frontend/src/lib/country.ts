/**
 * Đoán quốc gia từ múi giờ của máy (Intl.DateTimeFormat().resolvedOptions().timeZone). Không gọi mạng, không tra IP,
 * không xin quyền vị trí. Không dựa vào ngôn ngữ: nhiều người Việt để máy tiếng Anh.
 */
import { COUNTRY_ZONES } from "./timeZones.ts";

export const COUNTRIES: readonly string[] = Object.keys(COUNTRY_ZONES);

const BY_ZONE = new Map(
  Object.entries(COUNTRY_ZONES).flatMap(([code, zones]) => zones.split(" ").map((zone) => [zone, code] as const)),
);

/** Mã nước của một múi giờ; null = không nhận ra (chỉ hiện lễ quốc tế). lang = ngôn ngữ giao diện. */
export function countryOfZone(timeZone: string, lang: string): string | null {
  // Windows đôi khi báo máy ở Việt Nam là Asia/Bangkok: app đang để tiếng Việt thì tính là Việt Nam.
  if (timeZone === "Asia/Bangkok" && lang === "vi") return "VN";
  return BY_ZONE.get(timeZone) ?? null;
}
