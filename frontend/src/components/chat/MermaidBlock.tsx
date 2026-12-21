import { useEffect, useId, useState } from "react";
import { Code2, Network, TriangleAlert } from "lucide-react";
import { t } from "../../i18n";

const MAX_CHARS = 20_000;

function isDark(): boolean {
  return document.documentElement.classList.contains("dark");
}

function useDarkMode(): boolean {
  const [dark, setDark] = useState(isDark);
  useEffect(() => {
    const obs = new MutationObserver(() => setDark(isDark()));
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => obs.disconnect();
  }, []);
  return dark;
}

export function MermaidBlock({ code, streaming = false }: { code: string; streaming?: boolean }) {
  const id = `mmd-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const dark = useDarkMode();
  const [svg, setSvg] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [showCode, setShowCode] = useState(false);

  useEffect(() => {
    if (streaming) return;
    if (code.length > MAX_CHARS) {
      setFailed(true);
      return;
    }
    let alive = true;
    void (async () => {
      try {
        const { default: mermaid } = await import("mermaid");
        const out = await mermaid.render(id, code, {
          config: { theme: dark ? "dark" : "default", securityLevel: "stricter" },
        });
        if (alive) {
          setSvg(out.svg);
          setFailed(false);
        }
      } catch {
        if (alive) {
          setSvg(null);
          setFailed(true);
        }
      }
    })();
    return () => {
      alive = false;
    };
  }, [code, dark, id, streaming]);

  const pre = (
    <pre className="overflow-x-auto rounded-lg bg-subtle px-3 py-2 text-[12.5px] leading-relaxed">
      <code>{code}</code>
    </pre>
  );

  if (streaming || (!svg && !failed)) {
    return (
      <div className="my-3 flex items-center gap-2 rounded-xl border border-line bg-subtle/40 px-3 py-2.5 text-xs text-fg-3">
        <Network className="size-3.5 text-accent-text" aria-hidden /> {t("Đang vẽ sơ đồ…")}
      </div>
    );
  }
  if (failed) {
    return (
      <div className="my-3">
        <p className="mb-1.5 flex items-center gap-1.5 text-[11px] text-warn">
          <TriangleAlert className="size-3" aria-hidden /> {t("Không vẽ được sơ đồ này, hiện mã gốc.")}
        </p>
        {pre}
      </div>
    );
  }
  return (
    <figure className="my-3 rounded-xl border border-line bg-raised/60 p-2">
      <div
        className="flex justify-center overflow-x-auto [&_svg]:h-auto [&_svg]:max-w-full"
        role="img"
        aria-label={t("Sơ đồ")}
        dangerouslySetInnerHTML={{ __html: svg ?? "" }}
      />
      <figcaption className="mt-1 flex justify-end">
        <button
          type="button"
          onClick={() => setShowCode((v) => !v)}
          className="inline-flex cursor-pointer items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] text-fg-3 transition hover:bg-subtle hover:text-fg"
        >
          <Code2 className="size-3" /> {showCode ? t("Ẩn mã") : t("Xem mã")}
        </button>
      </figcaption>
      {showCode && pre}
    </figure>
  );
}
