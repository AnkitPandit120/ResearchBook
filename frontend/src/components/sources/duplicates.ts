import type { Source } from "../../api/types";

const TRACKING = /^(utm_[a-z]+|fbclid|gclid|dclid|msclkid|mc_cid|mc_eid|igshid|ref|ref_src|si|feature|spm)$/i;
const YT_HOSTS = /(^|\.)(youtube\.com|youtube-nocookie\.com|youtu\.be)$/i;
const YT_ID = /^[A-Za-z0-9_-]{11}$/;

function youtubeId(u: URL): string | null {
  if (!YT_HOSTS.test(u.hostname)) return null;
  if (/youtu\.be$/i.test(u.hostname)) {
    const id = u.pathname.split("/")[1] ?? "";
    return YT_ID.test(id) ? id : null;
  }
  const v = u.searchParams.get("v");
  if (v && YT_ID.test(v)) return v;
  const m = u.pathname.match(/^\/(?:shorts|embed|live|v|e)\/([A-Za-z0-9_-]{11})/);
  return m ? m[1] : null;
}

export function normalizeUrl(raw: string): string {
  const text = raw.trim();
  let u: URL;
  try {
    u = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : `https://${text}`);
  } catch {
    return text.toLowerCase().replace(/\/+$/, "");
  }
  const yt = youtubeId(u);
  if (yt) return `youtube:${yt}`;
  const host = u.hostname.toLowerCase().replace(/^www\./, "");
  const params = [...u.searchParams.entries()]
    .filter(([k]) => !TRACKING.test(k))
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  const query = params.length ? `?${new URLSearchParams(params).toString()}` : "";
  const port = u.port && u.port !== "80" && u.port !== "443" ? `:${u.port}` : "";
  const path = u.pathname.replace(/\/+$/, "") || "";
  return `${host}${port}${path}${query}`;
}

export function normalizeName(name: string): string {
  return name.normalize("NFC").trim().toLowerCase();
}

function live(sources: Source[] | undefined): Source[] {
  return (sources ?? []).filter((s) => s.status !== "error");
}

export function findUrlDuplicate(url: string, sources: Source[] | undefined): Source | null {
  const key = normalizeUrl(url);
  return live(sources).find((s) => s.url && normalizeUrl(s.url) === key) ?? null;
}

export function splitDuplicateFiles(
  files: File[],
  sources: Source[] | undefined,
): { fresh: File[]; dupes: { file: File; source: Source }[] } {
  const byName = new Map<string, Source>();
  for (const s of live(sources)) if (s.original_name) byName.set(normalizeName(s.original_name), s);
  const fresh: File[] = [];
  const dupes: { file: File; source: Source }[] = [];
  for (const file of files) {
    const source = byName.get(normalizeName(file.name));
    if (source) dupes.push({ file, source });
    else fresh.push(file);
  }
  return { fresh, dupes };
}
