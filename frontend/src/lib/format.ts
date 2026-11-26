// Locale-independent formatters. Translated labels, durations and relative
// dates live in the i18n provider (useI18n).

export function clock(sec: number | null | undefined): string {
  const s = Math.max(0, Math.floor(Number(sec ?? 0)))
  return `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, "0")}`
}

export function bytes(n: number | null | undefined): string {
  if (!n) return "—"
  if (n < 1024) return `${n} B`
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(0)} KB`
  return `${(n / 1024 ** 2).toFixed(1)} MB`
}

export function pct(v: number | null | undefined, digits = 0): string {
  return v == null ? "—" : `${Number(v).toFixed(digits)}%`
}

export function num(v: number | null | undefined, digits = 0): string {
  return v == null ? "—" : Number(v).toFixed(digits)
}

/** True when the text is mostly Arabic script, so it should render right-to-left. */
export function isRtl(text: string): boolean {
  const arabic = text.match(/[؀-ۿ]/g)?.length ?? 0
  const latin = text.match(/[A-Za-zÀ-ÿ]/g)?.length ?? 0
  return arabic > latin
}
