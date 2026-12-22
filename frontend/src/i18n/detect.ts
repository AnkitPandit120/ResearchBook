export function matchLang<T extends string>(preferred: readonly string[], supported: readonly T[], fallback: T): T {
  for (const tag of preferred) {
    const code = tag.trim().toLowerCase().split(/[-_]/)[0];
    const found = supported.find((lang) => lang === code);
    if (found) return found;
  }
  return fallback;
}
