import { N, locale, t } from "../../i18n";
import { COUNTRIES } from "../../lib/country";
import { setFestiveCountry, setFestiveEnabled, useFestiveLogo } from "../../lib/festiveLogo";
import { FESTIVE_COUNTRIES } from "../../lib/holidays";
import { Switch } from "./UsageBackupPanel";

/** Tên gọi quen thuộc của các nước có lễ riêng; nước khác lấy tên theo ngôn ngữ giao diện từ trình duyệt (Intl). */
const NAMES: Record<(typeof FESTIVE_COUNTRIES)[number], string> = {
  VN: N("Việt Nam||quốc gia"),
  US: N("Mỹ||quốc gia"),
  GB: N("Anh||quốc gia"),
  FR: N("Pháp||quốc gia"),
  DE: N("Đức||quốc gia"),
  IT: N("Ý||quốc gia"),
  ES: N("Tây Ban Nha||quốc gia"),
  PT: N("Bồ Đào Nha||quốc gia"),
  RU: N("Nga||quốc gia"),
  CN: N("Trung Quốc||quốc gia"),
  JP: N("Nhật Bản||quốc gia"),
  KR: N("Hàn Quốc||quốc gia"),
};

/** Các nước không có lễ riêng, tên theo ngôn ngữ giao diện, xếp theo bảng chữ cái của ngôn ngữ đó. */
function otherCountries(): { code: string; name: string }[] {
  const names = new Intl.DisplayNames(locale(), { type: "region" });
  return COUNTRIES.filter((c) => !(c in NAMES))
    .map((code) => ({ code, name: names.of(code) ?? code }))
    .sort((a, b) => a.name.localeCompare(b.name, locale()));
}

/** Đã cài bộ logo theo dịp lễ: công tắc và ô chọn quốc gia (lưu trên thiết bị này). */
export function FestiveLogoOptions() {
  const { enabled, country, detected } = useFestiveLogo();
  const shown = country ?? detected ?? "";
  return (
    <div className="mt-3.5 grid overflow-hidden rounded-xl border border-line sm:grid-cols-2">
      <div className="px-3.5 py-3">
        <label htmlFor="festive-logo" className="flex min-h-8 items-center justify-between gap-3 text-[13.5px] font-medium text-fg">
          {t("Logo theo dịp lễ")}
          <Switch id="festive-logo" checked={enabled} onChange={setFestiveEnabled} />
        </label>
        <p className="mt-0.5 text-[12.5px] leading-relaxed text-fg-2">
          {t("Tắt thì logo giữ hình mặc định quanh năm.")}
        </p>
      </div>
      <div className="border-t border-line px-3.5 py-3 sm:border-l sm:border-t-0">
        <div className="flex min-h-8 items-center justify-between gap-3">
          <label htmlFor="festive-country" className="shrink-0 text-[13.5px] font-medium text-fg">
            {t("Quốc gia")}
          </label>
          <select
            id="festive-country"
            value={shown}
            disabled={!enabled}
            onChange={(e) => setFestiveCountry(e.target.value || null)}
            className="min-w-0 max-w-56 flex-1 rounded-lg border border-line-strong/75 bg-surface px-2 py-1 text-[13px] text-fg outline-none focus:border-accent disabled:opacity-60"
          >
            {!shown && <option value="">{t("Chưa xác định")}</option>}
            <optgroup label={t("Có ngày lễ riêng")}>
              {FESTIVE_COUNTRIES.map((c) => (
                <option key={c} value={c}>
                  {t(NAMES[c])}
                </option>
              ))}
            </optgroup>
            <optgroup label={t("Chỉ có lễ quốc tế")}>
              {otherCountries().map(({ code, name }) => (
                <option key={code} value={code}>
                  {name}
                </option>
              ))}
            </optgroup>
          </select>
        </div>
        <p className="mt-0.5 text-[12.5px] leading-relaxed text-fg-2">
          {country ? (
            <button
              type="button"
              onClick={() => setFestiveCountry(null)}
              className="cursor-pointer font-medium text-accent-text hover:underline"
            >
              {t("Dùng lại quốc gia theo múi giờ của máy")}
            </button>
          ) : detected ? (
            t("Nhận theo múi giờ của máy. Bạn có thể chọn nước khác.")
          ) : (
            t("Chưa nhận ra từ múi giờ của máy nên chỉ hiện lễ quốc tế. Hãy chọn quốc gia của bạn.")
          )}
        </p>
      </div>
    </div>
  );
}
