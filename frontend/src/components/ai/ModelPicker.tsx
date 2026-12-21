import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { BookmarkCheck, Check, ChevronDown, Gauge, Settings2, Sparkles, TriangleAlert } from "lucide-react";
import type { ModelOption, ModelsResponse, ReasoningLevel } from "../../api/types";
import { t } from "../../i18n";
import { allowedLevels, formatPrice, formatTokens, LEVEL_HINT, LEVEL_LABEL, LEVELS } from "../../lib/models";
import { Popover } from "../common/Popover";
import { providerGroups } from "../../lib/providerGroups";
import { ProviderLogo } from "../common/ProviderLogo";
import { useSettingsFrom } from "../common/SettingsLink";

// ------------------------------------------------------------------ màu trạng thái mức suy luận

/** Màu nền/viền (CSS var, xem index.css) và màu chữ đủ tương phản cho từng mức. */
const EFFORT_COLOR: Record<ReasoningLevel, string> = {
  off: "var(--rb-effort-off)",
  low: "var(--rb-effort-low)",
  medium: "var(--rb-effort-medium)",
  high: "var(--rb-effort-high)",
};
const EFFORT_TEXT: Record<ReasoningLevel, string> = {
  off: "text-fg-2",
  low: "text-ok",
  medium: "text-warn",
  high: "text-accent-text",
};

// ------------------------------------------------------------------ chọn model

interface ModelPickerProps {
  data: ModelsResponse;
  value: ModelOption | undefined;
  onChange: (model: ModelOption) => void;
  savedDefaultId?: string | null;
  onSaveDefault?: (model: ModelOption) => void;
  disabled?: boolean;
  /** Nút chọn trải hết bề ngang (Studio). */
  fullWidth?: boolean;
  /** Mở menu lên trên (ô chat ở đáy) hay xuống dưới (Studio ở đầu cột). */
  side?: "top" | "bottom";
}

export function ModelPicker({
  data,
  value,
  onChange,
  savedDefaultId,
  onSaveDefault,
  disabled,
  fullWidth,
  side = "top",
}: ModelPickerProps) {
  const settingsFrom = useSettingsFrom();
  if (!data.models.length) {
    return (
      <Link
        to="/settings"
        state={settingsFrom}
        className="inline-flex items-center gap-1.5 rounded-lg border border-warn-line bg-warn-soft px-2.5 py-1 text-xs text-warn transition hover:brightness-95"
        title={t("Chưa có API key nào. Mở Cài đặt (biểu tượng bánh răng) → AI & API key và dán key của một hãng AI.")}
      >
        <TriangleAlert className="size-3.5 shrink-0" /> {t("Chưa có model nào dùng được")}
      </Link>
    );
  }

  const canSaveDefault = onSaveDefault && value && value.id !== savedDefaultId;

  return (
    <Popover
      side={side}
      matchWidth={fullWidth}
      triggerClassName={fullWidth ? "w-full" : "inline-flex"}
      trigger={(open, toggle) => (
        <button
          type="button"
          disabled={disabled}
          onClick={toggle}
          aria-haspopup="menu"
          aria-expanded={open}
          title={t("Model")}
          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-fg transition hover:bg-subtle disabled:cursor-not-allowed disabled:opacity-50 ${
            fullWidth ? "w-full justify-between" : "max-w-[14.5rem]"
          } ${open ? "bg-subtle" : ""}`}
        >
          <span className="inline-flex min-w-0 items-center gap-1.5">
            {value ? (
              <ProviderLogo id={value.provider} label={value.provider_label} kind={value.provider_kind} size="sm" />
            ) : (
              <Sparkles className="size-3.5 shrink-0 text-accent-text" />
            )}
            <span className="truncate">{value?.label ?? t("Model")}</span>
          </span>
          <ChevronDown className={`size-3.5 shrink-0 text-fg-3 transition-transform ${open ? "rotate-180" : ""}`} />
        </button>
      )}
    >
      {(close) => (
        <div className={fullWidth ? "w-full" : "w-[18rem] max-w-[calc(100vw-2rem)]"}>
          {/* Các model người dùng đã tick cho mỗi nhà cung cấp (đổi trong Cài đặt). */}
          {providerGroups(data.models, (m) => m.provider, (m) => !!m.provider_kind).map((group) => (
            <div key={group.id} role="group" aria-label={group.title}>
              <div className="px-2.5 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wide text-fg-3">
                {group.title}
              </div>
              {group.items.map((m) => {
                const active = m.id === value?.id;
                const meta = [
                  m.provider_label,
                  m.context_window ? t("{size} token", { size: formatTokens(m.context_window) }) : "",
                  m.price
                    ? m.price.input === 0 && m.price.output === 0
                      ? t("Miễn phí")
                      : `${formatPrice(m.price.input)} / ${formatPrice(m.price.output)}`
                    : "",
                ]
                  .filter(Boolean)
                  .join(" · ");
                return (
                  <button
                    key={m.id}
                    type="button"
                    role="menuitemradio"
                    aria-checked={active}
                    title={m.price_note ?? undefined}
                    onClick={() => {
                      onChange(m);
                      close();
                    }}
                    className={`flex w-full cursor-pointer items-start gap-2 rounded-lg px-2.5 py-1.5 text-left transition ${
                      active ? "bg-accent-soft/70" : "hover:bg-subtle"
                    }`}
                  >
                    <span className="mt-px">
                      <ProviderLogo id={m.provider} label={m.provider_label} kind={m.provider_kind} size="sm" decorative />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-1.5">
                        <span className={`truncate text-[13px] text-fg ${active ? "font-semibold" : "font-medium"}`}>{m.label}</span>
                        {active && <Check className="size-3.5 shrink-0 text-accent-text" aria-hidden />}
                        {m.id === savedDefaultId && (
                          <span
                            title={t("Mặc định của notebook")}
                            className="shrink-0 rounded bg-muted/80 px-1 py-px text-[9.5px] font-semibold uppercase tracking-wide text-fg-3"
                          >
                            {t("Mặc định")}
                          </span>
                        )}
                      </span>
                      <span className="block truncate text-[11px] tabular-nums text-fg-3">{meta}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          ))}

          {data.errors.length > 0 && (
            <div className="mx-1 mt-1.5 rounded-lg border border-warn-line bg-warn-soft px-2.5 py-2 text-[11px] leading-snug text-warn">
              <div className="mb-0.5 font-medium">{t("Danh sách model có lỗi:")}</div>
              {data.errors.map((e) => (
                <div key={e}>• {e}</div>
              ))}
            </div>
          )}

          <div className="mt-1.5 space-y-0.5 border-t border-line pt-1.5">
            {canSaveDefault && (
              <button
                type="button"
                onClick={() => {
                  onSaveDefault(value);
                  close();
                }}
                className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-accent-text transition hover:bg-accent-soft"
              >
                <BookmarkCheck className="size-3.5 shrink-0" />
                <span className="truncate">{t("Đặt làm mặc định cho notebook")}</span>
              </button>
            )}
            <Link
              to="/settings"
              state={settingsFrom}
              onClick={close}
              className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-fg-2 transition hover:bg-subtle hover:text-fg"
            >
              <Settings2 className="size-3.5 shrink-0 text-fg-3" />
              <span className="truncate">{t("Quản lý model & API key")}</span>
            </Link>
          </div>
        </div>
      )}
    </Popover>
  );
}

// ------------------------------------------------------------------ thanh kéo mức suy luận

interface ReasoningSliderProps {
  model: ModelOption | undefined;
  value: ReasoningLevel | null;
  onChange: (level: ReasoningLevel) => void;
  disabled?: boolean;
  showHint?: boolean;
}

const THUMB = 16; // px, khớp size-4 của núm kéo
const KEY_STEP: Record<string, number> = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 };

/** Vị trí tâm núm ở tỉ lệ r (0..1), luôn nằm trọn trong thanh. */
const at = (r: number) => `calc(${r} * (100% - ${THUMB}px) + ${THUMB / 2}px)`;

/**
 * Thanh kéo ngắn chọn mức suy luận: trái là Tức thì, kéo đầy thanh là Cao.
 * Phần đã tô, núm và nhãn đổi màu theo mức (xám -> lục -> hổ phách -> cam).
 * Khi đang kéo chỉ cập nhật thanh tại chỗ; thả tay mới báo mức mới lên trên,
 * để không phải vẽ lại cả khung chat/Studio ở mỗi lần rê chuột.
 */
export function ReasoningSlider({ model, value, onChange, disabled, showHint }: ReasoningSliderProps) {
  const trackRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<number | null>(null);
  const [drag, setDrag] = useState<number | null>(null);

  const allowed = allowedLevels(model);
  if (!allowed.length) return null;

  const committed = value && allowed.includes(value) ? value : allowed[0];
  const maxIdx = allowed.length - 1;
  const interactive = !disabled && maxIdx > 0;
  const dragging = drag !== null;
  const idx = dragging ? Math.round(drag * maxIdx) : allowed.indexOf(committed);
  const current = allowed[idx];
  const ratio = dragging ? drag : maxIdx ? idx / maxIdx : 1;
  const color = EFFORT_COLOR[current];

  const commit = (i: number) => {
    const lv = allowed[Math.max(0, Math.min(maxIdx, i))];
    if (lv !== committed) onChange(lv);
  };

  const follow = (clientX: number) => {
    const el = trackRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const next = Math.max(0, Math.min(1, (clientX - r.left - THUMB / 2) / Math.max(r.width - THUMB, 1)));
    dragRef.current = next;
    setDrag(next);
  };

  const release = () => {
    if (dragRef.current === null) return;
    commit(Math.round(dragRef.current * maxIdx));
    dragRef.current = null;
    setDrag(null);
  };

  return (
    <div className={`select-none ${disabled ? "opacity-55" : ""}`}>
      <div className="flex items-center gap-3">
        <span className="inline-flex min-w-0 flex-1 items-center gap-1.5 text-xs font-medium text-fg-2">
          <Gauge className="size-3.5 shrink-0 text-fg-3" aria-hidden />
          <span className="truncate">{t("Mức suy luận")}</span>
        </span>

        <div
          ref={trackRef}
          role="slider"
          tabIndex={interactive ? 0 : -1}
          title={`${t(LEVEL_LABEL[allowed[0]])} → ${t(LEVEL_LABEL[allowed[maxIdx]])}`}
          aria-label={t("Mức suy luận")}
          aria-valuemin={0}
          aria-valuemax={maxIdx}
          aria-valuenow={idx}
          aria-valuetext={t(LEVEL_LABEL[current])}
          aria-disabled={!interactive}
          onPointerDown={(e) => {
            if (!interactive) return;
            e.currentTarget.setPointerCapture(e.pointerId);
            follow(e.clientX);
          }}
          onPointerMove={(e) => dragRef.current !== null && follow(e.clientX)}
          onPointerUp={release}
          onPointerCancel={release}
          onKeyDown={(e) => {
            if (!interactive) return;
            const step = KEY_STEP[e.key];
            if (step) commit(idx + step);
            else if (e.key === "Home") commit(0);
            else if (e.key === "End") commit(maxIdx);
            else return;
            e.preventDefault();
          }}
          className={`relative h-6 w-28 shrink-0 rounded-full outline-none focus-visible:ring-2 focus-visible:ring-accent/45 ${
            interactive ? (dragging ? "cursor-grabbing" : "cursor-pointer") : "cursor-default"
          }`}
          style={{ touchAction: "none" }}
        >
          {/* Rãnh */}
          <div className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-muted" />
          {/* Phần đã tô */}
          <div
            className={`absolute left-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full ease-out ${
              dragging ? "transition-[background-color] duration-150" : "transition-[width,background-color] duration-200"
            }`}
            style={{ width: at(ratio), background: color }}
          />
          {/* Mốc chia */}
          {maxIdx > 0 &&
            allowed.map((lv, i) => (
              <span
                key={lv}
                aria-hidden
                className={`absolute top-1/2 size-1 -translate-x-1/2 -translate-y-1/2 rounded-full transition-colors ${
                  i / maxIdx <= ratio ? "bg-white/80" : "bg-fg-3/40"
                }`}
                style={{ left: at(i / maxIdx) }}
              />
            ))}
          {/* Núm kéo */}
          <span
            aria-hidden
            className={`absolute top-1/2 size-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] bg-raised shadow-[0_1px_3px_rgba(25,24,21,0.22)] ease-out ${
              dragging ? "scale-115 transition-[border-color,scale] duration-150" : "transition-[left,border-color,scale] duration-200"
            }`}
            style={{ left: at(ratio), borderColor: color }}
          />
        </div>

        <span className={`w-12 shrink-0 text-xs font-semibold transition-colors ${EFFORT_TEXT[current]}`}>
          {t(LEVEL_LABEL[current])}
        </span>
      </div>

      {showHint && <p className="mt-1.5 text-[11px] leading-snug text-fg-3">{t(LEVEL_HINT[current])}</p>}
    </div>
  );
}

// ------------------------------------------------------------------ nút mức suy luận gọn cho ô chat

/** 3 vạch như cột sóng: Tức thì = 0 vạch, Thấp = 1, Vừa = 2, Cao = 3; tô màu theo mức. */
function EffortMeter({ level }: { level: ReasoningLevel }) {
  const filled = LEVELS.indexOf(level);
  return (
    <span className="inline-flex h-3 items-end gap-[2px]" aria-hidden>
      {[1, 2, 3].map((n) => (
        <span
          key={n}
          className={`w-[3px] rounded-[1px] transition-colors ${n <= filled ? "" : "bg-fg-3/30"}`}
          style={{ height: `${n * 4}px`, background: n <= filled ? EFFORT_COLOR[level] : undefined }}
        />
      ))}
    </span>
  );
}

interface ReasoningPickerProps {
  model: ModelOption | undefined;
  value: ReasoningLevel | null;
  onChange: (level: ReasoningLevel) => void;
  disabled?: boolean;
  side?: "top" | "bottom";
}

/** Nút gọn mở thanh kéo mức suy luận; ẩn khi model không hỗ trợ suy luận. */
export function ReasoningPicker({ model, value, onChange, disabled, side = "top" }: ReasoningPickerProps) {
  const allowed = allowedLevels(model);
  if (!allowed.length) return null;
  const current = value && allowed.includes(value) ? value : allowed[0];

  return (
    <Popover
      side={side}
      role="dialog"
      trigger={(open, toggle) => (
        <button
          type="button"
          disabled={disabled}
          onClick={toggle}
          aria-haspopup="dialog"
          aria-expanded={open}
          title={t("Mức suy luận: {level}", { level: t(LEVEL_LABEL[current]) })}
          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition hover:bg-subtle disabled:cursor-not-allowed disabled:opacity-50 ${
            open ? "bg-subtle" : ""
          }`}
        >
          <EffortMeter level={current} />
          <span className={EFFORT_TEXT[current]}>{t(LEVEL_LABEL[current])}</span>
          <ChevronDown className={`size-3.5 text-fg-3 transition-transform ${open ? "rotate-180" : ""}`} />
        </button>
      )}
    >
      {() => (
        <div className="w-[19rem] max-w-[calc(100vw-2rem)] px-2 py-1.5">
          <ReasoningSlider model={model} value={current} onChange={onChange} disabled={disabled} showHint />
        </div>
      )}
    </Popover>
  );
}
