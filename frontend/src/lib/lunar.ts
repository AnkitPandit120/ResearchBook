/**
 * Âm lịch tính bằng thuật toán của Hồ Ngọc Đức (www.informatik.uni-leipzig.de/~duc/amlich), theo múi giờ của từng nước:
 * Việt Nam UTC+7, Trung Quốc UTC+8, Hàn Quốc UTC+9. Ngày âm của các nước có thể lệch nhau 1 ngày, đó là đúng.
 * Không dùng lịch "chinese" của Intl: chỉ có giờ Trung Quốc, và có năm lệch ngày mùng 1.
 */

export interface LunarDate {
  day: number;
  month: number;
  year: number;
  leap: boolean;
}

const { floor, sin, PI } = Math;
const RAD = PI / 180;
/** Độ dài trung bình của một tháng âm (ngày). */
const SYNODIC = 29.530588853;

/** Số ngày Julius của một ngày dương lịch. */
export function julianDay(y: number, m: number, d: number): number {
  const a = floor((14 - m) / 12);
  const yy = y + 4800 - a;
  const mm = m + 12 * a - 3;
  return d + floor((153 * mm + 2) / 5) + 365 * yy + floor(yy / 4) - floor(yy / 100) + floor(yy / 400) - 32045;
}

/** Thời điểm (ngày Julius, giờ UTC) của kỳ trăng mới thứ k tính từ 1/1/1900. */
function newMoon(k: number): number {
  const t = k / 1236.85;
  const t2 = t * t;
  const t3 = t2 * t;
  const mean =
    2415020.75933 + 29.53058868 * k + 0.0001178 * t2 - 0.000000155 * t3 +
    0.00033 * sin((166.56 + 132.87 * t - 0.009173 * t2) * RAD);
  const m = (359.2242 + 29.10535608 * k - 0.0000333 * t2 - 0.00000347 * t3) * RAD; // độ lệch trung bình của mặt trời
  const mpr = (306.0253 + 385.81691806 * k + 0.0107306 * t2 + 0.00001236 * t3) * RAD; // của mặt trăng
  const f = (21.2964 + 390.67050646 * k - 0.0016528 * t2 - 0.00000239 * t3) * RAD;
  const c =
    (0.1734 - 0.000393 * t) * sin(m) + 0.0021 * sin(2 * m) - 0.4068 * sin(mpr) + 0.0161 * sin(2 * mpr) -
    0.0004 * sin(3 * mpr) + 0.0104 * sin(2 * f) - 0.0051 * sin(m + mpr) - 0.0074 * sin(m - mpr) +
    0.0004 * sin(2 * f + m) - 0.0004 * sin(2 * f - m) - 0.0006 * sin(2 * f + mpr) + 0.001 * sin(2 * f - mpr) +
    0.0005 * sin(2 * mpr + m);
  const delta = -0.000278 + 0.000265 * t + 0.000262 * t2;
  return mean + c - delta;
}

/** Kinh độ mặt trời (radian, 0..2π) tại một thời điểm. */
function sunLongitude(jd: number): number {
  const t = (jd - 2451545) / 36525;
  const t2 = t * t;
  const m = (357.5291 + 35999.0503 * t - 0.0001559 * t2 - 0.00000048 * t * t2) * RAD;
  const l0 = 280.46645 + 36000.76983 * t + 0.0003032 * t2;
  const dl = (1.9146 - 0.004817 * t - 0.000014 * t2) * sin(m) + (0.019993 - 0.000101 * t) * sin(2 * m) + 0.00029 * sin(3 * m);
  const l = (l0 + dl) * RAD;
  return l - 2 * PI * floor(l / (2 * PI));
}

/** Cung hoàng đạo (0..11) của mặt trời lúc 0 giờ địa phương. */
const sunSector = (day: number, tz: number) => floor((sunLongitude(day - 0.5 - tz / 24) / PI) * 6);
/** Ngày (giờ địa phương) có trăng mới thứ k = ngày mùng 1. */
const newMoonDay = (k: number, tz: number) => floor(newMoon(k) + 0.5 + tz / 24);

/** Ngày bắt đầu tháng 11 âm (tháng chứa Đông chí) của một năm dương. */
function month11Start(year: number, tz: number): number {
  const k = floor((julianDay(year, 12, 31) - 2415021) / SYNODIC);
  const start = newMoonDay(k, tz);
  return sunSector(start, tz) >= 9 ? newMoonDay(k - 1, tz) : start;
}

/** Tháng nhuận là tháng thứ mấy sau tháng 11 (tháng đầu tiên không chứa trung khí). */
function leapOffset(month11: number, tz: number): number {
  const k = floor((month11 - 2415021.076998695) / SYNODIC + 0.5);
  let i = 1;
  let last: number;
  let sector = sunSector(newMoonDay(k + i, tz), tz);
  do {
    last = sector;
    i += 1;
    sector = sunSector(newMoonDay(k + i, tz), tz);
  } while (sector !== last && i < 14);
  return i - 1;
}

/** Đổi ngày dương sang ngày âm ở múi giờ UTC+tz. */
export function toLunar(y: number, m: number, d: number, tz: number): LunarDate {
  const today = julianDay(y, m, d);
  const k = floor((today - 2415021.076998695) / SYNODIC);
  let start = newMoonDay(k + 1, tz);
  if (start > today) start = newMoonDay(k, tz);
  // from, to: đầu tháng 11 âm trước và sau ngày đang xét.
  let from = month11Start(y, tz);
  let to = from;
  let year: number;
  if (from >= start) {
    year = y;
    from = month11Start(y - 1, tz);
  } else {
    year = y + 1;
    to = month11Start(y + 1, tz);
  }
  const diff = floor((start - from) / 29);
  let month = diff + 11;
  let leap = false;
  if (to - from > 365) {
    const offset = leapOffset(from, tz);
    if (diff >= offset) {
      month = diff + 10;
      leap = diff === offset;
    }
  }
  if (month > 12) month -= 12;
  if (month >= 11 && diff < 4) year -= 1;
  return { day: today - start + 1, month, year, leap };
}
