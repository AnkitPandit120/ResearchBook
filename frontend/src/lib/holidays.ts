/**
 * Logo theo dịp lễ: ngày + quốc gia -> số thứ tự hình ("00" = ngày thường). Hình nằm trong gói tải thêm ở Cài đặt →
 * Bộ cài (packages/researchbook-festive-logos); tệp này chỉ có quy tắc, không đụng tới trình duyệt nên test chạy được.
 *
 * - Lễ quốc tế hiện ở mọi nước. Lễ riêng chỉ hiện ở đúng nước đó, kể cả lễ Việt Nam.
 * - Trùng ngày: lễ riêng thắng lễ quốc tế; rồi lễ đúng ngày thắng lễ kéo dài nhiều ngày; rồi lễ có ngày thay đổi theo
 *   năm (âm lịch, Phục sinh...) thắng lễ ngày cố định.
 * - Lễ không tính được bằng công thức nằm trong DATED: năm chưa có trong bảng thì bỏ qua, không đoán. Thêm năm mới ở đó.
 */
import { julianDay, toLunar } from "./lunar.ts";

export interface Day {
  y: number;
  m: number;
  d: number;
}

interface Hit {
  icon: string;
  national: boolean;
  /** Lễ đúng một ngày (không kéo dài nhiều ngày). */
  exact: boolean;
  /** Ngày dương lịch thay đổi theo năm. */
  movable: boolean;
}

/** [hình, tháng, ngày, ngày cuối nếu kéo dài] - dương lịch hoặc âm lịch tuỳ bảng. */
type Row = readonly [icon: string, month: number, from: number, to?: number];
/** [hình, từ ngày, đến ngày], dạng yyyy-mm-dd. */
type Dated = readonly [icon: string, from: string, to: string];

export const EVERYDAY = "00";
const CHRISTMAS = "30";
const HANUKKAH = "40";
const PRIDE_MONTH = "26";
const WOMENS_DAY = "04";

const WORLD: readonly Row[] = [
  ["22", 2, 14],
  [WOMENS_DAY, 3, 8],
  ["23", 3, 17],
  ["32", 4, 1],
  ["25", 4, 22],
  ["35", 4, 23],
  ["08", 5, 1],
  ["10", 6, 1],
  [PRIDE_MONTH, 6, 1, 30],
  ["27", 10, 30, 31],
  ["38", 11, 1, 2],
  ["39", 11, 10],
  [CHRISTMAS, 12, 23, 26],
];

const WORLD_DATED: readonly Dated[] = [
  ["21", "2026-12-31", "2027-01-02"], // hình có số 2027: không dùng cho năm khác
  ["34", "2027-03-09", "2027-03-10"], // Eid al-Fitr
  ["33", "2027-03-22", "2027-03-22"], // Holi
  ["28", "2027-10-29", "2027-10-29"], // Diwali
  ["28", "2028-10-17", "2028-10-17"],
  [HANUKKAH, "2027-12-24", "2028-01-01"],
];

const NATIONAL: Readonly<Record<string, readonly Row[]>> = {
  VN: [
    ["06", 4, 21],
    ["07", 4, 30],
    ["12", 6, 21],
    ["13", 7, 27],
    ["15", 9, 1, 3],
    ["16", 9, 5],
    ["18", 10, 20],
    ["19", 11, 20],
    ["20", 12, 22],
  ],
  US: [["42", 6, 19], ["41", 7, 4]],
  GB: [["58", 11, 5]],
  FR: [["44", 5, 1], ["43", 7, 14]],
  DE: [["48", 10, 3]],
  IT: [["51", 6, 2], ["52", 8, 15]],
  ES: [["50", 1, 6], ["49", 10, 12]],
  PT: [["59", 4, 25], ["60", 6, 10]],
  RU: [["61", 6, 12]],
  CN: [["45", 10, 1]],
  JP: [["53", 5, 5], ["54", 7, 7]],
  KR: [["55", 10, 9]],
};

const NATIONAL_DATED: Readonly<Record<string, readonly Dated[]>> = {
  DE: [["47", "2027-09-18", "2027-10-02"]], // Oktoberfest
};

/** Nước có lễ âm lịch: múi giờ để tính ngày âm và các lễ (tháng, ngày âm). Tết Nguyên đán tính riêng (tet). */
const LUNAR: Readonly<Record<string, { tz: number; rows: readonly Row[] }>> = {
  VN: {
    tz: 7,
    rows: [
      ["03", 12, 21, 23],
      ["05", 3, 10],
      ["09", 4, 15],
      ["11", 5, 5],
      ["14", 7, 15],
      ["17", 8, 13, 15],
    ],
  },
  CN: { tz: 8, rows: [["46", 1, 15]] },
  KR: { tz: 9, rows: [["56", 8, 14, 16]] },
};

/** Các nước có lễ riêng (đứng đầu ô chọn quốc gia). */
export const FESTIVE_COUNTRIES = ["VN", "US", "GB", "FR", "DE", "IT", "ES", "PT", "RU", "CN", "JP", "KR"] as const;

const pad = (n: number) => String(n).padStart(2, "0");

function fromRows(rows: readonly Row[], m: number, d: number, national: boolean, movable: boolean): Hit[] {
  return rows
    .filter(([, month, from, to = from]) => month === m && d >= from && d <= to)
    .map(([icon, , from, to = from]) => ({ icon, national, exact: from === to, movable }));
}

function fromDated(rows: readonly Dated[], iso: string, national: boolean): Hit[] {
  return rows
    .filter(([, from, to]) => iso >= from && iso <= to)
    .map(([icon, from, to]) => ({ icon, national, exact: from === to, movable: true }));
}

/** Ngày trong tháng của thứ `weekday` (0 = Chủ nhật) lần thứ n. */
function nthWeekday(y: number, m: number, weekday: number, n: number): number {
  const first = (julianDay(y, m, 1) + 1) % 7;
  return 1 + ((weekday - first + 7) % 7) + 7 * (n - 1);
}

/** Phục sinh (lịch Gregory), số ngày Julius. */
export function easter(y: number): number {
  const f = Math.floor;
  const a = y % 19;
  const b = f(y / 100);
  const c = y % 100;
  const h = (19 * a + b - f(b / 4) - f((b - f((b + 8) / 25) + 1) / 3) + 15) % 30;
  const l = (32 + 2 * (b % 4) + 2 * f(c / 4) - h - (c % 4)) % 7;
  const n = h + l - 7 * f((a + 11 * h + 22 * l) / 451) + 114;
  return julianDay(y, f(n / 31), (n % 31) + 1);
}

/** Phục sinh Chính thống giáo (tính theo lịch Julius, đổi sang lịch Gregory: +13 ngày trong 1900-2099). */
export function orthodoxEaster(y: number): number {
  const d = (19 * (y % 19) + 15) % 30;
  const e = (2 * (y % 4) + 4 * (y % 7) - d + 34) % 7;
  const n = d + e + 114;
  return julianDay(y, Math.floor(n / 31), (n % 31) + 1) + 13;
}

function world({ y, m, d }: Day, iso: string): Hit[] {
  const movable = (icon: string): Hit => ({ icon, national: false, exact: true, movable: true });
  const hits = [...fromRows(WORLD, m, d, false, false), ...fromDated(WORLD_DATED, iso, false)];
  const sinceEaster = julianDay(y, m, d) - easter(y);
  if (sinceEaster === 0) hits.push(movable("24"));
  if (sinceEaster === -47) hits.push(movable("31")); // Carnival
  if (m === 5 && d === nthWeekday(y, 5, 0, 2)) hits.push(movable("36")); // Ngày của Mẹ
  if (m === 6 && d === nthWeekday(y, 6, 0, 3)) hits.push(movable("37")); // Ngày của Cha
  // Giáng sinh thắng Hanukkah.
  return hits.some((h) => h.icon === CHRISTMAS) ? hits.filter((h) => h.icon !== HANUKKAH) : hits;
}

/** Tết Nguyên đán: 27 tháng Chạp (tháng có thể chỉ 29 ngày) đến hết mùng 5 tháng Giêng. */
function tet(lunar: { year: number; month: number; day: number }): Hit[] {
  const { year, month, day } = lunar;
  if (!((month === 12 && day >= 27) || (month === 1 && day <= 5))) return [];
  // Mùng 4, mùng 5 năm Đinh Mùi 2027: hình con dê, chỉ năm đó.
  const icon = year === 2027 && month === 1 && day >= 4 ? "02" : "01";
  return [{ icon, national: true, exact: false, movable: true }];
}

function national({ y, m, d }: Day, iso: string, country: string): Hit[] {
  const hits = [
    ...fromRows(NATIONAL[country] ?? [], m, d, true, false),
    ...fromDated(NATIONAL_DATED[country] ?? [], iso, true),
  ];
  const calendar = LUNAR[country];
  if (calendar) {
    const lunar = toLunar(y, m, d, calendar.tz);
    if (!lunar.leap) hits.push(...fromRows(calendar.rows, lunar.month, lunar.day, true, true), ...tet(lunar));
  }
  const movable = (icon: string, exact = true): Hit => ({ icon, national: true, exact, movable: true });
  if (country === "US" && m === 11 && d === nthWeekday(y, 11, 4, 4)) hits.push(movable("29")); // Lễ Tạ ơn
  if (country === "GB" && m === 6 && d === nthWeekday(y, 6, 6, 2)) hits.push(movable("57")); // Sinh nhật Vua
  if (country === "RU") {
    const before = orthodoxEaster(y) - julianDay(y, m, d);
    if (before >= 49 && before <= 55) hits.push(movable("62", false)); // Maslenitsa
  }
  return hits;
}

const score = (h: Hit) => (h.national ? 4 : 0) + (h.exact ? 2 : 0) + (h.movable ? 1 : 0);

/** Số thứ tự hình của một ngày ở một nước (null = không rõ nước: chỉ có lễ quốc tế). */
export function festiveIcon(day: Day, country: string | null): string {
  const iso = `${day.y}-${pad(day.m)}-${pad(day.d)}`;
  let hits = [...world(day, iso), ...(country ? national(day, iso, country) : [])];
  if (country === "RU") {
    if (day.m === 3 && day.d === 8) return WOMENS_DAY; // kể cả khi trùng tuần Maslenitsa
    hits = hits.filter((h) => h.icon !== PRIDE_MONTH);
  }
  return hits.reduce<Hit | null>((best, h) => (best && score(best) >= score(h) ? best : h), null)?.icon ?? EVERYDAY;
}
