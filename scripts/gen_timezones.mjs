#!/usr/bin/env node
/*
 * Tạo frontend/src/lib/timeZones.ts: quốc gia -> các múi giờ (kể cả tên cũ như Asia/Saigon) từ bảng IANA tzdata.
 *
 *   node scripts/gen_timezones.mjs backend/.venv/Lib/site-packages/tzdata/zoneinfo
 *
 * Danh sách quốc gia: 193 nước thành viên Liên Hợp Quốc + Vatican. Vùng lãnh thổ và nơi đang tranh chấp không có trong
 * danh sách; múi giờ của những nơi đó (DISPUTED) không gán cho nước nào.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const COUNTRIES = `AF AL DZ AD AO AG AR AM AU AT AZ BS BH BD BB BY BE BZ BJ BT BO BA BW BR BN BG BF BI CV KH CM CA CF TD
CL CN CO KM CG CD CR CI HR CU CY CZ DK DJ DM DO EC EG SV GQ ER EE SZ ET FJ FI FR GA GM GE DE GH GR GD GT GN GW GY HT HN
HU IS IN ID IR IQ IE IL IT JM JP JO KZ KE KI KP KR KW KG LA LV LB LS LR LY LI LT LU MG MW MY MV ML MT MH MR MU MX FM MD
MC MN ME MA MZ MM NA NR NP NL NZ NI NE NG MK NO OM PK PW PA PG PY PE PH PL PT QA RO RU RW KN LC VC WS SM ST SA SN RS SC
SL SG SK SI SB SO ZA SS ES LK SD SR SE CH SY TJ TZ TH TL TG TO TT TN TR TM TV UG UA AE GB US UY UZ VU VE VN YE ZM ZW VA`
  .split(/\s+/);
const DISPUTED = new Set(["Europe/Simferopol", "Europe/Tiraspol", "Asia/Famagusta"]);
// Tên không gắn với một nước (WET, EST5EDT, Etc/GMT+7...).
const GENERIC = /^(Etc\/.*|[CEMW]E?T|EET|EST|MST|HST|(EST5EDT|CST6CDT|MST7MDT|PST8PDT)|GMT.*|UCT|UTC|Universal|Greenwich|Zulu|Factory)$/;

const dir = process.argv[2];
if (!dir) {
  console.error("Cách dùng: node scripts/gen_timezones.mjs <thư mục tzdata/zoneinfo>");
  process.exit(1);
}
const lines = (name) => readFileSync(join(dir, name), "utf8").split(/\r?\n/);
if (new Set(COUNTRIES).size !== 194) throw new Error(`Danh sách quốc gia: ${new Set(COUNTRIES).size}, phải là 194`);

const countryOf = new Map(); // múi giờ trong zone.tab -> mã nước
for (const line of lines("zone.tab")) {
  const [code, , zone] = line.split("\t");
  if (zone && !line.startsWith("#")) countryOf.set(zone, code);
}
// Tên cũ: lấy nước theo nhóm tên tương đương của trình duyệt (ICU / CLDR, không gộp hai nước khác nhau). Không dùng đích
// của liên kết trong tzdata: vd. Atlantic/Jan_Mayen (Na Uy) trỏ tới Europe/Berlin.
const canon = (zone) => {
  try {
    return new Intl.DateTimeFormat("en", { timeZone: zone }).resolvedOptions().timeZone;
  } catch {
    return null;
  }
};
const byCanon = new Map([...countryOf].map(([zone, code]) => [canon(zone), code]));
for (const line of lines("tzdata.zi")) {
  const [kind, , alias] = line.split(" ");
  if (kind !== "L" || countryOf.has(alias) || GENERIC.test(alias)) continue;
  const code = byCanon.get(canon(alias));
  if (code) countryOf.set(alias, code);
}

const zones = Object.fromEntries(COUNTRIES.sort().map((c) => [c, []]));
for (const [zone, code] of countryOf) if (zones[code] && !DISPUTED.has(zone)) zones[code].push(zone);
const empty = COUNTRIES.filter((c) => !zones[c].length);
if (empty.length) throw new Error(`Nước không có múi giờ: ${empty.join(" ")}`);

const out = `/**
 * Quốc gia (mã ISO) -> các múi giờ của nước đó, kể cả tên cũ mà trình duyệt còn trả về (Asia/Saigon, Asia/Calcutta...).
 * TỆP TẠO TỰ ĐỘNG bằng scripts/gen_timezones.mjs (IANA tzdata), không sửa tay.
 *
 * 193 nước thành viên Liên Hợp Quốc + Vatican. Vùng lãnh thổ và nơi đang tranh chấp không có trong danh sách, múi giờ của
 * những nơi đó (vd. Europe/Simferopol) không thuộc nước nào.
 */
export const COUNTRY_ZONES: Record<string, string> = {
${COUNTRIES.map((c) => `  ${c}: "${zones[c].sort().join(" ")}",`).join("\n")}
};
`;
const dest = join(resolve(dirname(fileURLToPath(import.meta.url)), ".."), "frontend", "src", "lib", "timeZones.ts");
writeFileSync(dest, out);
console.log(`${COUNTRIES.length} nước, ${Object.values(zones).flat().length} múi giờ -> ${dest}`);
