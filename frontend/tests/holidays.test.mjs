import assert from "node:assert/strict";
import test from "node:test";
import { COUNTRIES, countryOfZone } from "../src/lib/country.ts";
import { FESTIVE_COUNTRIES, easter, festiveIcon, orthodoxEaster } from "../src/lib/holidays.ts";
import { julianDay, toLunar } from "../src/lib/lunar.ts";
import { COUNTRY_ZONES } from "../src/lib/timeZones.ts";

// "ngày/tháng/năm" -> { y, m, d }; không ghi năm thì là 2027.
const day = (text) => {
  const [d, m, y = 2027] = text.split("/").map(Number);
  return { y, m, d };
};
const icon = (text, country) => festiveIcon(day(text), country);
const jd = (text) => {
  const { y, m, d } = day(text);
  return julianDay(y, m, d);
};
const OTHERS = [...FESTIVE_COUNTRIES, "CA", "TH", null];

function* daysOf(year) {
  for (const at = new Date(Date.UTC(year, 0, 1)); at.getUTCFullYear() === year; at.setUTCDate(at.getUTCDate() + 1)) {
    yield { y: year, m: at.getUTCMonth() + 1, d: at.getUTCDate() };
  }
}

test("lunar dates of 2027 in each country's own time zone", () => {
  const cases = [
    [7, "30/1", 23, 12], [7, "6/2", 1, 1], [7, "16/4", 10, 3], [7, "20/5", 15, 4], [7, "9/6", 5, 5], [7, "16/8", 15, 7], [7, "15/9", 15, 8],
    [8, "6/2", 1, 1], [8, "20/2", 15, 1],
    [9, "7/2", 1, 1], [9, "15/9", 15, 8],
  ];
  for (const [tz, solar, d, m] of cases) {
    const { y, m: sm, d: sd } = day(solar);
    const lunar = toLunar(y, sm, sd, tz);
    assert.deepEqual([lunar.day, lunar.month, lunar.leap], [d, m, false], `UTC+${tz} ${solar}`);
  }
});

test("Lunar New Year of other years, including leap months and Vietnam/China differences", () => {
  // Mùng 1 Tết đã biết; 2007 và 2030 Việt Nam đón Tết trước Trung Quốc một ngày.
  const tet = { 7: ["17/2/2007", "10/2/2024", "29/1/2025", "17/2/2026", "26/1/2028", "13/2/2029", "2/2/2030"], 8: ["18/2/2007", "10/2/2024", "29/1/2025", "17/2/2026", "26/1/2028", "13/2/2029", "3/2/2030"] };
  for (const [tz, dates] of Object.entries(tet)) {
    for (const text of dates) {
      const { y, m, d } = day(text);
      assert.deepEqual(toLunar(y, m, d, Number(tz)), { day: 1, month: 1, year: y, leap: false }, `UTC+${tz} ${text}`);
    }
  }
  assert.deepEqual(toLunar(2025, 7, 25, 7), { day: 1, month: 6, year: 2025, leap: true }); // tháng 6 nhuận năm 2025
});

test("Easter, Maslenitsa and Thanksgiving", () => {
  assert.equal(easter(2027), jd("28/3"));
  assert.equal(orthodoxEaster(2027) - 55, jd("8/3"));
  assert.equal(orthodoxEaster(2027) - 49, jd("14/3"));
  assert.equal(orthodoxEaster(2028) - 55, jd("21/2/2028"));
  assert.equal(orthodoxEaster(2028) - 49, jd("27/2/2028"));
  assert.equal(icon("28/3", "JP"), "24");
  assert.equal(icon("9/2", "US"), "31");
  assert.equal(icon("25/11", "US"), "29");
  assert.equal(icon("18/11", "US"), "00");
  assert.deepEqual(["20/2/2028", "21/2/2028", "27/2/2028", "28/2/2028"].map((d) => icon(d, "RU")), ["00", "62", "62", "00"]);
});

test("Tet 2027 is national: Vietnam, China and Korea only", () => {
  const expected = { "2/2": "00", "3/2": "01", "8/2": "01", "9/2": "02", "10/2": "02", "11/2": "00" };
  for (const [d, want] of Object.entries(expected)) {
    assert.equal(icon(d, "VN"), want, `VN ${d}`);
    assert.equal(icon(d, "CN"), want, `CN ${d}`);
  }
  for (const [d, want] of Object.entries({ "3/2": "01", "9/2": "01", "10/2": "02", "11/2": "02", "12/2": "00" })) {
    assert.equal(icon(d, "KR"), want, `KR ${d}`);
  }
  assert.equal(icon("6/2", "US"), "00");
  assert.equal(icon("6/2", "JP"), "00");
  // Hình 02 chỉ dành cho năm Đinh Mùi.
  for (const y of [2026, 2028, 2029, 2039]) for (const at of daysOf(y)) assert.notEqual(festiveIcon(at, "VN"), "02");
});

test("Tet covers the 27th of the last month to the 5th, whether that month has 29 or 30 days", () => {
  const lengths = new Set();
  for (let y = 2027; y <= 2045; y++) {
    const run = [...daysOf(y)].filter((at) => {
      const lunar = toLunar(at.y, at.m, at.d, 7);
      return !lunar.leap && ((lunar.month === 12 && lunar.day >= 27) || (lunar.month === 1 && lunar.day <= 5));
    });
    for (const at of run) assert.ok(["01", "02"].includes(festiveIcon(at, "VN")), `${at.d}/${at.m}/${at.y}`);
    lengths.add(run.length);
  }
  assert.deepEqual([...lengths].sort(), [8, 9]);
});

test("national holidays stay in their country", () => {
  for (const c of OTHERS) {
    assert.equal(icon("2/9", c), c === "VN" ? "15" : "00", `2/9 ${c}`);
    assert.equal(icon("14/2", c), "22", `14/2 ${c}`);
    assert.equal(icon("25/12", c), "30", `25/12 ${c}`);
  }
  assert.equal(icon("4/7", "US"), "41");
  assert.equal(icon("4/7", "VN"), "00");
  assert.deepEqual(["FR", "VN", "DE"].map((c) => icon("1/5", c)), ["44", "08", "08"]);
  assert.deepEqual(["JP", "VN"].map((c) => icon("5/5", c)), ["53", "00"]);
  assert.equal(icon("2/9", countryOfZone("Asia/Saigon", "en")), "15"); // máy tiếng Anh ở Việt Nam
});

test("Russia: Women's Day beats Maslenitsa, no Pride Month", () => {
  assert.deepEqual(["8/3", "9/3", "14/3", "15/3"].map((d) => icon(d, "RU")), ["04", "62", "62", "00"]);
  assert.deepEqual(["RU", "VN"].map((c) => icon("15/6", c)), ["00", "26"]);
  assert.equal(icon("1/6", "RU"), "10");
  assert.equal(icon("20/6", "RU"), "37");
});

test("every national date from the list", () => {
  const list = {
    VN: { "28/1": "03", "30/1": "03", "31/1": "00", "16/4": "05", "21/4": "06", "30/4": "07", "20/5": "09", "9/6": "11", "21/6": "12", "27/7": "13", "16/8": "14", "1/9": "15", "3/9": "15", "4/9": "00", "5/9": "16", "12/9": "00", "13/9": "17", "15/9": "17", "16/9": "00", "20/10": "18", "20/11": "19", "22/12": "20" },
    US: { "19/6": "42" },
    GB: { "12/6": "57", "5/11": "58" },
    FR: { "14/7": "43" },
    DE: { "17/9": "00", "18/9": "47", "2/10": "47", "3/10": "48", "18/9/2028": "00" },
    IT: { "2/6": "51", "15/8": "52" },
    ES: { "6/1": "50", "12/10": "49" },
    PT: { "25/4": "59", "10/6": "60" },
    RU: { "12/6": "61" },
    CN: { "20/2": "46", "1/10": "45", "15/9": "00" },
    JP: { "7/7": "54" },
    KR: { "13/9": "00", "14/9": "56", "16/9": "56", "17/9": "00", "9/10": "55" },
  };
  for (const [c, dates] of Object.entries(list)) for (const [d, want] of Object.entries(dates)) assert.equal(icon(d, c), want, `${c} ${d}`);
});

test("international dates, including tables that stop when a year is missing", () => {
  const list = {
    "30/12/2026": "00", "31/12/2026": "21", "2/1": "21", "3/1": "00", "31/12/2028": "00", "1/1/2029": "00",
    "8/3": "04", "17/3": "23", "1/4": "32", "22/4": "25", "23/4": "35", "1/5": "08", "9/5": "36", "1/6": "10", "2/6": "26", "20/6": "37", "30/6": "26",
    "30/10": "27", "31/10": "27", "1/11": "38", "2/11": "38", "10/11": "39", "22/12": "00", "23/12": "30", "26/12": "30",
    "9/3": "34", "10/3": "34", "22/3": "33", "29/10": "28", "17/10/2028": "28", "27/12": "40", "31/12": "40", "1/1/2028": "40", "2/1/2028": "00",
    "24/12/2028": "30", "27/12/2028": "00",
  };
  for (const [d, want] of Object.entries(list)) assert.equal(icon(d, "CA"), want, d);
});

test("holidays on the same day: national, then single-day, then movable", () => {
  assert.equal(icon("1/4/2029", "CA"), "24"); // Phục sinh thắng Cá tháng Tư
  assert.equal(icon("5/9/2036", "VN"), "14"); // Vu Lan thắng Khai giảng
  assert.equal(icon("14/2/2040", "CA"), "31"); // Carnival thắng Valentine
  assert.equal(icon("3/9/2028", "VN"), "14"); // Vu Lan (đúng ngày) thắng Quốc khánh (1-3/9)
  assert.equal(icon("14/2/2029", "VN"), "01"); // Tết thắng Valentine
});

test("country from the time zone", () => {
  const zones = {
    "Asia/Ho_Chi_Minh": "VN", "Asia/Saigon": "VN", "America/New_York": "US", "America/Anchorage": "US", "Pacific/Honolulu": "US",
    "America/Indianapolis": "US", "Europe/London": "GB", "Europe/Paris": "FR", "Europe/Berlin": "DE", "Europe/Busingen": "DE",
    "Europe/Rome": "IT", "Africa/Ceuta": "ES", "Atlantic/Canary": "ES", "Atlantic/Madeira": "PT", "Atlantic/Azores": "PT",
    "Europe/Kaliningrad": "RU", "Asia/Kamchatka": "RU", "Asia/Shanghai": "CN", "Asia/Urumqi": "CN", "Asia/Chongqing": "CN", "Asia/Kashgar": "CN",
    "Asia/Tokyo": "JP", "Asia/Seoul": "KR", "America/Toronto": "CA", "America/Mexico_City": "MX", "America/Sao_Paulo": "BR",
    "Europe/Simferopol": null, "Asia/Taipei": null, "Asia/Hong_Kong": null, "Atlantic/Jan_Mayen": null, UTC: null, "Khong/Co": null, "": null,
  };
  for (const [zone, want] of Object.entries(zones)) for (const lang of ["vi", "en"]) assert.equal(countryOfZone(zone, lang), want, zone);
  assert.equal(countryOfZone("Asia/Bangkok", "vi"), "VN");
  assert.equal(countryOfZone("Asia/Bangkok", "en"), "TH");
});

test("country list: UN members and the Vatican, nothing disputed", () => {
  assert.equal(COUNTRIES.length, 194);
  for (const c of FESTIVE_COUNTRIES) assert.ok(COUNTRIES.includes(c));
  for (const c of ["TW", "PS", "XK", "EH", "HK", "MO", "PR"]) assert.ok(!COUNTRIES.includes(c), c);
});

test("old zone names that browsers still return are known, and no zone belongs to two countries", () => {
  const old = { "Asia/Calcutta": "IN", "Asia/Katmandu": "NP", "Asia/Rangoon": "MM", "Europe/Kiev": "UA", "America/Buenos_Aires": "AR", "Pacific/Truk": "FM" };
  for (const [zone, want] of Object.entries(old)) assert.equal(countryOfZone(zone, "en"), want, zone);
  const all = Object.values(COUNTRY_ZONES).flatMap((zones) => zones.split(" "));
  assert.equal(new Set(all).size, all.length);
});
