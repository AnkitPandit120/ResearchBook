import type { CSSProperties, ReactNode } from "react";
import type { DeckTheme } from "../../api/types";
import { coverBackground, css, cssFont, sectionBackground } from "./deckTheme";
import { cardGroups, splitLead, statParts, stepGroups, type SlideItem, type SlideLayout } from "./presentation";

/**
 * Vẽ một slide 16:9 theo giao diện (theme) - cùng bố cục, màu, phông, vị trí với tệp .pptx do
 * backend/app/studio/pptx_export.py dựng, để người dùng thấy trước slide sẽ ra sao. Toạ độ tính theo inch của slide
 * 13,333 x 7,5 (X / Y -> %), cỡ chữ theo pt đổi ra cqw nên slide co giãn theo bề rộng khung.
 * Cỡ chữ chọn theo độ dài chữ (gần đúng; tệp .pptx đo chính xác hơn và tự tách trang khi quá dài).
 */

const W = 13.333;
const H = 7.5;
const MX = 0.75;
const CW = W - 2 * MX;
const X = (inch: number) => `${(inch / W) * 100}%`;
const Y = (inch: number) => `${(inch / H) * 100}%`;
const PT = (pt: number) => `${(pt * 0.10417).toFixed(3)}cqw`;

type Box = [number, number, number, number];

const at = ([x, y, w, h]: Box): CSSProperties => ({ position: "absolute", left: X(x), top: Y(y), width: X(w), height: Y(h) });

// ------------------------------------------------------------------ chữ Markdown trong dòng

const INLINE =
  /\*\*\*(.+?)\*\*\*|\*\*(.+?)\*\*|__(.+?)__|~~(.+?)~~|<(u|ins)>(.+?)<\/(?:u|ins)>|<(s|del|strike)>(.+?)<\/(?:s|del|strike)>|`([^`]+)`|(?<![\w*])\*([^*\s](?:[^*]*?[^*\s])?)\*(?![\w*])|\[([^\]]+)\]\([^)\s]+\)/i;

/** **đậm**, *nghiêng*, <u>gạch chân</u>, ~~gạch ngang~~, `mã`, [link](...) -> các phần tử; strong: màu chữ đậm. */
export function Inline({ md, strong }: { md: string; strong?: string }): ReactNode {
  const out: ReactNode[] = [];
  let rest = md;
  let key = 0;
  while (rest) {
    const m = rest.match(INLINE);
    if (!m || m.index === undefined) {
      out.push(rest);
      break;
    }
    if (m.index) out.push(rest.slice(0, m.index));
    const k = key++;
    if (m[1] !== undefined) out.push(<strong key={k} style={{ color: strong }}><em><Inline md={m[1]} /></em></strong>);
    else if (m[2] !== undefined || m[3] !== undefined)
      out.push(<strong key={k} style={{ color: strong }}><Inline md={(m[2] ?? m[3])!} /></strong>);
    else if (m[4] !== undefined) out.push(<s key={k}><Inline md={m[4]} strong={strong} /></s>);
    else if (m[6] !== undefined) out.push(<u key={k}><Inline md={m[6]} strong={strong} /></u>);
    else if (m[8] !== undefined) out.push(<s key={k}><Inline md={m[8]} strong={strong} /></s>);
    else if (m[9] !== undefined) out.push(<code key={k} style={{ fontFamily: "Consolas, monospace" }}>{m[9]}</code>);
    else if (m[10] !== undefined) out.push(<em key={k}><Inline md={m[10]} strong={strong} /></em>);
    else if (m[11] !== undefined) out.push(<Inline key={k} md={m[11]} strong={strong} />);
    rest = rest.slice(m.index + m[0].length);
  }
  return <>{out}</>;
}

const plainLen = (md: string) => md.replace(/\*\*|__|~~|`|<\/?[a-z]+>/gi, "").length;
const pick = (len: number, steps: [number, number][], last: number) => steps.find(([max]) => len <= max)?.[1] ?? last;

// ------------------------------------------------------------------ khung trang

function Text({ box, children, size, color, font, align = "left", anchor = "top", lh = 1.12, style }: {
  box: Box;
  children: ReactNode;
  size: number;
  color: string;
  font: { fontFamily: string; fontWeight: number };
  align?: CSSProperties["textAlign"];
  anchor?: "top" | "center" | "bottom";
  lh?: number;
  style?: CSSProperties;
}) {
  return (
    <div
      style={{
        ...at(box), display: "flex", flexDirection: "column", overflow: "hidden", fontSize: PT(size), color: `#${color}`,
        lineHeight: lh, textAlign: align, justifyContent: anchor === "top" ? "flex-start" : anchor === "center" ? "center" : "flex-end",
        ...font, ...style,
      }}
    >
      <div>{children}</div>
    </div>
  );
}

function Shape({ box, fill, round, ellipse, border, style }: {
  box: Box; fill?: string; round?: number; ellipse?: boolean; border?: string; style?: CSSProperties;
}) {
  return (
    <div
      aria-hidden
      style={{
        ...at(box), background: fill, borderRadius: ellipse ? "50%" : round ? `${(round / W) * 100}cqw` : 0,
        border: border ? `max(1px, 0.07cqw) solid ${border}` : undefined, ...style,
      }}
    />
  );
}

function Frame({ background, children, label }: { background: string; children: ReactNode; label: string }) {
  return (
    <div
      role="img"
      aria-label={label}
      className="relative w-full select-none overflow-hidden rounded-[10px] shadow-sm ring-1 ring-black/5 dark:ring-white/10"
      style={{ aspectRatio: "16 / 9", containerType: "inline-size", background }}
    >
      {children}
    </div>
  );
}

// ------------------------------------------------------------------ bìa & chuyển phần

export function CoverSlide({ th, title, subtitle, label }: { th: DeckTheme; title: string; subtitle: string[]; label: string }) {
  const tf = cssFont(th.title_font, th.title_bold);
  const bf = cssFont(th.body_font);
  const clean = th.base === "clean";
  const box: Box = clean ? [MX, 1.55, 7.6, 3.05] : [MX, 1.45, 10.4, 3.15];
  const size = pick(plainLen(title), [[40, 48], [70, 42], [110, 36]], 30);
  const subX = MX + (th.base === "editorial" ? 0.42 : 0);
  return (
    <Frame background={coverBackground(th)} label={label}>
      {clean && (
        <>
          <Shape box={[8.85, 0, W - 8.85, H]} fill={css(th.accent)} />
          <Shape box={[9.55, 1.05, 3.4, 3.4]} ellipse border="rgba(255,255,255,0.95)" />
          <Shape box={[10.9, 3.65, 1.6, 1.6]} ellipse fill={css(th.accent2, 0.9)} />
          <Shape box={[9.25, 5.6, 0.55, 0.55]} ellipse fill="rgba(255,255,255,0.35)" />
          <Shape box={[MX, 1.2, 0.55, 0.06]} fill={css(th.accent)} />
        </>
      )}
      {th.base === "midnight" && (
        <>
          <Shape box={[7.6, -2.6, 7.6, 7.6]} ellipse fill={css(th.accent, 0.16)} />
          <Shape box={[10.2, 3.4, 4.6, 4.6]} ellipse fill={css(th.accent2, 0.14)} />
          <Shape box={[11.3, 0.9, 0.9, 0.9]} ellipse border={css(th.accent)} />
          <Shape box={[MX, 1.1, 0.7, 0.06]} fill={css(th.accent)} />
        </>
      )}
      {th.base === "editorial" && (
        <>
          <Shape box={[MX, 0.62, CW, 0.05]} fill={css(th.title)} />
          <Shape box={[MX, 0.76, CW, 0.012]} fill={css(th.title)} />
          <Shape box={[MX, 6.72, CW, 0.012]} fill={css(th.title)} />
          <Shape box={[MX, 5.08, 0.2, 0.2]} fill={css(th.accent)} />
        </>
      )}
      {th.base === "vivid" && (
        <>
          <Shape box={[8.4, -1.6, 6.4, 6.4]} ellipse fill="rgba(255,255,255,0.1)" />
          <Shape box={[6.9, 4.1, 3.6, 3.6]} ellipse fill="rgba(255,255,255,0.08)" />
          <Shape box={[11.2, 4.7, 1.3, 1.3]} ellipse fill="rgba(255,255,255,0.16)" />
          <Shape box={[MX, 1.1, 0.7, 0.07]} fill="#FFFFFF" />
        </>
      )}
      <Text box={box} size={size} color={th.cover_title} font={tf} anchor="bottom" lh={1.04}>
        <Inline md={title} />
      </Text>
      <Text box={[subX, 5.0, (clean ? 7.6 : 10.4) - (subX - MX), 1.2]} size={18} color={th.cover_text} font={bf}>
        {subtitle.map((line, i) => (
          <div key={i} style={{ fontSize: i ? PT(13) : undefined, fontWeight: i === 0 && th.base !== "editorial" ? 700 : 400 }}>
            {line}
          </div>
        ))}
      </Text>
      <Text
        box={th.base === "editorial" ? [MX, 0.86, 4, 0.3] : [MX, 6.93, 4, 0.3]}
        size={10}
        color={clean || th.base === "editorial" ? th.muted : th.cover_text}
        font={{ ...bf, fontWeight: 700 }}
        anchor="center"
      >
        ResearchBook
      </Text>
    </Frame>
  );
}

function SectionSlide({ th, title, no, label }: { th: DeckTheme; title: string; no: number; label: string }) {
  const tf = cssFont(th.title_font, th.title_bold);
  const [color, numColor] =
    th.base === "clean"
      ? [th.on_accent, css(th.on_accent, 0.55)]
      : th.base === "vivid"
        ? [th.cover_title, css(th.cover_title, 0.6)]
        : [th.cover_title, css(th.accent)];
  return (
    <Frame background={sectionBackground(th)} label={label}>
      {th.base === "clean" && (
        <>
          <Shape box={[9.6, 1.4, 4.6, 4.6]} ellipse border="rgba(255,255,255,0.95)" />
          <Shape box={[11.6, 4.6, 1.5, 1.5]} ellipse fill="rgba(255,255,255,0.18)" />
        </>
      )}
      {th.base === "midnight" && <Shape box={[8.4, -1.5, 6.4, 6.4]} ellipse fill={css(th.accent, 0.13)} />}
      {th.base === "editorial" && (
        <>
          <Shape box={[MX, 0.62, CW, 0.05]} fill={css(th.title)} />
          <Shape box={[MX, 3.2, 1.2, 0.05]} fill={css(th.accent)} />
        </>
      )}
      {th.base === "vivid" && (
        <>
          <Shape box={[8.8, -1.2, 6, 6]} ellipse fill="rgba(255,255,255,0.1)" />
          <Shape box={[10.9, 4.6, 1.6, 1.6]} ellipse fill="rgba(255,255,255,0.14)" />
        </>
      )}
      <Text box={[MX, 1.45, 6, 1.7]} size={88} color="000000" font={{ ...tf, fontWeight: 800 }} anchor="bottom" lh={1}
        style={{ color: numColor }}>
        {String(no).padStart(2, "0")}
      </Text>
      <Text box={[MX, 3.35, CW - 1.5, 2.3]} size={pick(plainLen(title), [[30, 44], [60, 38]], 32)} color={color} font={tf} lh={1.05}>
        <Inline md={title} />
      </Text>
    </Frame>
  );
}

/** Nền, trang trí, tiêu đề, tên phần, chân trang của trang nội dung. */
function ContentFrame({ th, title, kicker, split, number, deckTitle, label, children }: {
  th: DeckTheme;
  title: string;
  kicker: string;
  split?: boolean;
  number: number;
  deckTitle: string;
  label: string;
  children: ReactNode;
}) {
  const tf = cssFont(th.title_font, th.title_bold);
  const bf = cssFont(th.body_font);
  const titleBox: Box = split ? [MX, 1.3, 4.75 - MX - 0.35, 4.6] : [MX, 0.86, CW, 1.08];
  const len = plainLen(title);
  const titleSize = split ? pick(len, [[24, 38], [45, 32], [70, 27]], 24) : pick(len, [[45, 34], [70, 28]], 24);
  const kickerColor = th.base === "vivid" ? th.accent2 : th.accent;
  return (
    <Frame background={css(th.bg)} label={label}>
      {split && <Shape box={[0, 0, 4.75, H]} fill={css(th.surface)} />}
      {th.base === "midnight" && (
        <>
          <Shape box={[W - 3.3, -2.3, 5.2, 5.2]} ellipse fill={css(th.accent, 0.07)} />
          <Shape box={[W - 1.6, -0.9, 2.6, 2.6]} ellipse fill={css(th.accent2, 0.08)} />
        </>
      )}
      {th.base === "vivid" && (
        <Shape box={[0, 0, 0.16, H]} style={{ background: `linear-gradient(180deg, ${css(th.accent)}, ${css(th.accent2)})` }} />
      )}
      {th.base === "editorial" ? (
        <>
          {!split && <Shape box={[MX, 2.02, CW, 0.012]} fill={css(th.title)} />}
          <Shape box={[MX, 6.87, CW, 0.008]} fill={css(th.line)} />
        </>
      ) : (
        <Shape box={[MX, split ? 0.72 : 0.52, 0.55, 0.06]} fill={css(kickerColor)} />
      )}
      {kicker && (
        <Text
          box={[th.base === "editorial" ? MX : MX + 0.72, split ? 0.6 : 0.4, split ? 3.4 : 10, 0.32]}
          size={11}
          color={kickerColor}
          font={{ ...bf, fontWeight: 700 }}
          anchor="center"
          style={{ letterSpacing: "0.12em", whiteSpace: "nowrap", textOverflow: "ellipsis" }}
        >
          {th.base === "editorial" ? kicker : kicker.toUpperCase()}
        </Text>
      )}
      <Text box={titleBox} size={titleSize} color={th.title} font={tf} lh={1.02}>
        <Inline md={title} />
      </Text>
      {children}
      <Text box={[MX, 6.93, 7.5, 0.3]} size={10} color={th.muted} font={bf} anchor="center"
        style={{ fontStyle: th.base === "editorial" ? "italic" : undefined, whiteSpace: "nowrap" }}>
        {deckTitle.replace(/\*\*|__|`/g, "")}
      </Text>
      <Text box={[W - MX - 1.2, 6.93, 1.2, 0.3]} size={10} color={th.muted} font={{ ...bf, fontWeight: 700 }} align="right"
        anchor="center">
        {number}
      </Text>
    </Frame>
  );
}

// ------------------------------------------------------------------ nội dung từng bố cục

function bulletChar(th: DeckTheme, level: number): string {
  if (level) return th.base === "editorial" ? "·" : "–";
  return th.base === "editorial" ? "–" : th.base === "vivid" ? "■" : "●";
}

function Bullets({ th, items, box, size }: { th: DeckTheme; items: SlideItem[]; box: Box; size: number }) {
  const bf = cssFont(th.body_font);
  const tf = cssFont(th.title_font, th.title_bold);
  let num = 0;
  return (
    <Text box={box} size={size} color={th.text} font={bf} lh={1.18} anchor={box[0] > 4 ? "center" : "top"}>
      {items.map((it, i) => {
        num = it.marker ? num + 1 : 0;
        const indent = (it.level * 27 + (it.bullet || it.marker ? 27 : 0)) / 72;
        const glyph = it.bullet ? bulletChar(th, it.level) : it.marker ? `${num}.` : "";
        return (
          <div
            key={i}
            style={{
              position: "relative", paddingLeft: X(indent), marginTop: i ? PT(size * 0.5) : 0,
              fontSize: it.level ? PT(size * 0.9) : undefined, color: it.head ? `#${th.title}` : undefined,
              ...(it.head ? tf : {}),
            }}
          >
            {glyph && (
              <span
                aria-hidden
                style={{
                  position: "absolute", left: X((it.level * 27) / 72), color: `#${it.level ? th.muted : th.accent}`,
                  fontSize: it.bullet && glyph !== "–" && glyph !== "·" ? "0.62em" : undefined,
                  top: it.bullet && glyph !== "–" && glyph !== "·" ? "0.32em" : undefined,
                }}
              >
                {glyph}
              </span>
            )}
            <Inline md={it.text} strong={`#${th.title}`} />
          </div>
        );
      })}
    </Text>
  );
}

const bulletSize = (items: SlideItem[], wide: boolean) => {
  const len = items.reduce((n, i) => n + plainLen(i.text), 0) + items.length * 25;
  return wide ? pick(len, [[220, 24], [340, 22], [460, 20], [600, 18], [760, 16]], 14) : pick(len, [[160, 24], [260, 22], [360, 20], [460, 18]], 16);
};

function cardStyle(th: DeckTheme): { fill: string; border?: string; round: number } {
  const light = th.base !== "midnight";
  return { fill: css(th.surface), border: light ? css(th.line) : undefined, round: th.rounded ? 0.14 : 0 };
}

function Cards({ th, items }: { th: DeckTheme; items: SlideItem[] }) {
  const groups = cardGroups(items);
  const n = groups.length;
  const gap = 0.3;
  const cw = (CW - gap * (n - 1)) / n;
  const pad = 0.32;
  const inner = cw - 2 * pad;
  const longest = Math.max(...groups.map(([, body]) => body.reduce((s, i) => s + plainLen(i.text), 0)));
  const bodySize = pick(longest * n, [[240, 20], [360, 18], [480, 16], [640, 14]], 12);
  const headSize = pick(Math.max(...groups.map(([h]) => plainLen(h))) * n, [[50, 24], [80, 22], [110, 20]], 18);
  const st = cardStyle(th);
  const tf = cssFont(th.title_font, th.title_bold);
  const bf = cssFont(th.body_font);
  const top = 2.25;
  const h = 4.2;
  return (
    <>
      {groups.map(([head, body], k) => {
        const x = MX + k * (cw + gap);
        const color = th.base === "vivid" && k % 2 ? th.accent2 : th.accent;
        return (
          <div key={k}>
            <Shape box={[x, top, cw, h]} fill={st.fill} border={st.border} round={st.round} />
            <Shape box={[x + pad, top + pad + 0.1, 0.36, 0.05]} fill={css(color)} />
            <Text box={[x + pad + 0.48, top + pad - 0.02, inner - 0.48, 0.3]} size={12} color={color}
              font={{ ...bf, fontWeight: 700 }} anchor="center" style={{ letterSpacing: "0.08em" }}>
              {String(k + 1).padStart(2, "0")}
            </Text>
            <Text box={[x + pad, top + pad + 0.5, inner, h - 2 * pad - 0.5]} size={headSize} color={th.title} font={tf} lh={1.05}>
              <Inline md={head} />
              <div style={{ ...bf, color: `#${th.text}`, fontSize: PT(bodySize), lineHeight: 1.2, marginTop: PT(10) }}>
                {body.map((it, i) => (
                  <div key={i} style={{ marginTop: i ? PT(bodySize * 0.45) : 0, paddingLeft: it.bullet ? "1em" : 0, position: "relative" }}>
                    {it.bullet && (
                      <span aria-hidden style={{ position: "absolute", left: 0, color: `#${th.accent}`, fontSize: "0.62em", top: "0.32em" }}>
                        {bulletChar(th, 0)}
                      </span>
                    )}
                    <Inline md={it.text} strong={`#${th.title}`} />
                  </div>
                ))}
              </div>
            </Text>
          </div>
        );
      })}
    </>
  );
}

function Stats({ th, items }: { th: DeckTheme; items: SlideItem[] }) {
  const stats = items.map((i) => statParts(i.text)!);
  const n = stats.length;
  const gap = 0.3;
  const cw = (CW - gap * (n - 1)) / n;
  const pad = 0.3;
  const figSize = pick(Math.max(...stats.map(([f]) => plainLen(f))) * n, [[16, 66], [24, 54], [32, 46]], 38);
  const labelSize = pick(Math.max(...stats.map(([, l]) => plainLen(l))) * n, [[120, 20], [200, 17], [280, 15]], 13);
  const boxed = th.base === "midnight" || th.base === "vivid";
  const st = cardStyle(th);
  const tf = cssFont(th.title_font, true);
  const bf = cssFont(th.body_font);
  const top = 3.0;
  const blockH = 2.6;
  return (
    <>
      {stats.map(([fig, label], k) => {
        const x = MX + k * (cw + gap);
        const color = th.base === "vivid" && k % 2 ? th.accent2 : th.accent;
        return (
          <div key={k}>
            {boxed ? (
              <Shape box={[x, top, cw, blockH]} fill={st.fill} border={st.border} round={st.round} />
            ) : (
              <Shape box={[x, top, cw, th.base === "editorial" ? 0.04 : 0.06]} fill={css(th.base === "editorial" ? th.line : color)} />
            )}
            <Text box={[x + pad, top + 0.25, cw - 2 * pad, (figSize * 1.15) / 72]} size={figSize} color={color} font={tf}
              anchor="bottom" lh={1}>
              <Inline md={fig} />
            </Text>
            <Text box={[x + pad, top + 0.45 + (figSize * 1.15) / 72, cw - 2 * pad, 1.4]} size={labelSize} color={th.text} font={bf}
              lh={1.2}>
              <Inline md={label} strong={`#${th.title}`} />
            </Text>
          </div>
        );
      })}
    </>
  );
}

function Steps({ th, items }: { th: DeckTheme; items: SlideItem[] }) {
  const parts = stepGroups(items).map(([text, extra]) => {
    const [lead, rest] = splitLead(text);
    const desc = [lead ? rest : "", ...extra.map((e) => e.text)].filter(Boolean).join(" ");
    return [lead ?? text, desc] as const;
  });
  const n = parts.length;
  const tf = cssFont(th.title_font, th.title_bold);
  const bf = cssFont(th.body_font);
  const longest = Math.max(...parts.map(([a, b]) => plainLen(a) + plainLen(b)));
  if (n <= 4 && longest <= 120) {
    const cw = CW / n;
    const d = 0.66;
    const cy = 2.55;
    const titleSize = pick(Math.max(...parts.map(([a]) => plainLen(a))), [[16, 22], [26, 19]], 17);
    const descSize = pick(longest, [[50, 18], [80, 16]], 14);
    return (
      <>
        <Shape box={[MX + cw / 2, cy + d / 2 - 0.015, cw * (n - 1), 0.03]} fill={css(th.line)} />
        {parts.map(([lead, desc], k) => {
          const cx = MX + k * cw + cw / 2;
          return (
            <div key={k}>
              <Shape box={[cx - d / 2, cy, d, d]} ellipse fill={css(th.accent)} />
              <Text box={[cx - d / 2, cy, d, d]} size={18} color={th.on_accent} font={{ ...tf, fontWeight: 700 }} align="center"
                anchor="center" lh={1}>
                {k + 1}
              </Text>
              <Text box={[cx - (cw - 0.4) / 2, cy + d + 0.3, cw - 0.4, 3]} size={titleSize} color={th.title} font={tf} align="center"
                lh={1.08}>
                <Inline md={lead} />
                {desc && (
                  <div style={{ ...bf, color: `#${th.text}`, fontSize: PT(descSize), lineHeight: 1.22, marginTop: PT(8) }}>
                    <Inline md={desc} strong={`#${th.title}`} />
                  </div>
                )}
              </Text>
            </div>
          );
        })}
      </>
    );
  }
  const rowH = (6.55 - 2.2) / n;
  const d = Math.min(0.52, rowH - 0.16);
  const size = pick(longest, [[60, 20], [100, 17], [150, 15]], 13);
  return (
    <>
      {parts.map(([lead, desc], k) => {
        const y = 2.2 + k * rowH;
        return (
          <div key={k}>
            {k < n - 1 && <Shape box={[MX + d / 2 - 0.012, y + (rowH + d) / 2, 0.024, rowH - d]} fill={css(th.line)} />}
            <Shape box={[MX, y + (rowH - d) / 2, d, d]} ellipse fill={css(th.accent)} />
            <Text box={[MX, y + (rowH - d) / 2, d, d]} size={15} color={th.on_accent} font={{ ...tf, fontWeight: 700 }} align="center"
              anchor="center" lh={1}>
              {k + 1}
            </Text>
            <Text box={[MX + d + 0.35, y, CW - d - 0.35, rowH]} size={size} color={th.text} font={bf} anchor="center" lh={1.18}>
              <Inline md={desc ? `**${lead}** — ${desc}` : `**${lead}**`} strong={`#${th.title}`} />
            </Text>
          </div>
        );
      })}
    </>
  );
}

function Statement({ th, text }: { th: DeckTheme; text: string }) {
  const tf = cssFont(th.title_font, th.title_bold);
  const quoted = /^["“«„「『]/.test(text.replace(/^\*+/, ""));
  const size = pick(plainLen(text), [[60, 36], [110, 30], [170, 26], [240, 23]], 20);
  return (
    <>
      {quoted ? (
        <Text box={[MX - 0.05, 1.75, 1.2, 1.4]} size={110} color={th.accent} font={{ fontFamily: "Georgia, serif", fontWeight: 700 }} lh={1}>
          “
        </Text>
      ) : (
        <Shape box={[MX, 2.45, 0.09, 2.6]} fill={css(th.accent)} />
      )}
      <Text box={[MX + 0.85, 2.15, CW - 1.4, 4.15]} size={size} color={th.title} font={tf} anchor="center" lh={1.12}>
        <Inline md={text} strong={`#${th.accent}`} />
      </Text>
    </>
  );
}

/** Một trang nội dung theo bố cục đã chọn (deckLayouts ở presentation.ts). */
export function ContentSlide({ th, layout, title, items, kicker, number, sectionNo, deckTitle, label }: {
  th: DeckTheme;
  layout: SlideLayout | "split";
  title: string;
  items: SlideItem[];
  kicker: string;
  number: number;
  sectionNo: number;
  deckTitle: string;
  label: string;
}) {
  if (layout === "section") return <SectionSlide th={th} title={title} no={sectionNo} label={label} />;
  const split = layout === "split";
  const frame = { th, title, kicker, number, deckTitle, label, split };
  if (layout === "cards") return <ContentFrame {...frame}><Cards th={th} items={items} /></ContentFrame>;
  if (layout === "stats") return <ContentFrame {...frame}><Stats th={th} items={items} /></ContentFrame>;
  if (layout === "steps") return <ContentFrame {...frame}><Steps th={th} items={items} /></ContentFrame>;
  if (layout === "statement") return <ContentFrame {...frame}><Statement th={th} text={items[0].text} /></ContentFrame>;
  const box: Box = split ? [4.75 + 0.6, 0.9, W - 4.75 - 0.6 - MX, 5.7] : [MX, 2.2, 10.9, 4.35];
  return (
    <ContentFrame {...frame}>
      <Bullets th={th} items={items} box={box} size={bulletSize(items, !split)} />
    </ContentFrame>
  );
}
