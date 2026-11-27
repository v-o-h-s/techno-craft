"use client"

import { formatDistanceToNowStrict, type Locale as DateLocale } from "date-fns"
import { arDZ, enUS, fr as frDate } from "date-fns/locale"
import { useRouter } from "next/navigation"
import { Direction } from "radix-ui"
import { createContext, useCallback, useContext, useMemo } from "react"

import ar from "./ar"
import { dirOf, LOCALE_COOKIE, type Locale } from "./config"
import en, { type Dictionary } from "./en"
import fr from "./fr"

const DICTS: Record<Locale, Dictionary> = { en, fr, ar }
const DATE_LOCALES: Record<Locale, DateLocale> = { en: enUS, fr: frDate, ar: arDZ }

type Vars = Record<string, string | number>
export type EnumGroup = "enum" | "purpose" | "language" | "risk" | "status" | "industry" | "intent"

function lookup(dict: Dictionary, path: string): unknown {
  return path.split(".").reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], dict)
}

function interpolate(s: string, vars?: Vars) {
  return vars ? s.replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? `{${k}}`)) : s
}

function humanize(key: string) {
  const s = key.replace(/_/g, " ")
  return s.charAt(0).toUpperCase() + s.slice(1)
}

interface I18n {
  locale: Locale
  dir: "ltr" | "rtl"
  dict: Dictionary
  t: (path: string, vars?: Vars) => string
  /** Label for an enum value coming from the API (sentiment, purpose…). */
  tl: (group: EnumGroup, key: string | null | undefined) => string
  duration: (sec: number | null | undefined) => string
  ago: (iso: string | null | undefined) => string
  setLocale: (l: Locale) => void
}

const Ctx = createContext<I18n | null>(null)

export function I18nProvider({ locale, children }: { locale: Locale; children: React.ReactNode }) {
  const router = useRouter()
  const dict = DICTS[locale]

  const t = useCallback((path: string, vars?: Vars) => {
    const v = lookup(dict, path) ?? lookup(en, path)
    return typeof v === "string" ? interpolate(v, vars) : path
  }, [dict])

  const tl = useCallback(
    (group: EnumGroup, key: string | null | undefined) => {
      if (!key) return "—"
      const v = lookup(dict, `${group}.${key}`) ?? lookup(dict, `enum.${key}`)
      return typeof v === "string" ? v : humanize(key)
    },
    [dict],
  )

  const duration = useCallback(
    (sec: number | null | undefined) => {
      if (sec == null) return "—"
      const { h: H, m: M, s: S } = dict.units
      const s = Math.round(Number(sec))
      const h = Math.floor(s / 3600)
      const m = Math.floor((s % 3600) / 60)
      const r = s % 60
      if (h) return `${h}${H} ${m}${M}`
      if (m) return `${m}${M} ${r.toString().padStart(2, "0")}${S}`
      return `${r}${S}`
    },
    [dict],
  )

  const ago = useCallback(
    (iso: string | null | undefined) =>
      iso ? formatDistanceToNowStrict(new Date(iso), { addSuffix: true, locale: DATE_LOCALES[locale] }) : "—",
    [locale],
  )

  const setLocale = useCallback(
    (l: Locale) => {
      document.cookie = `${LOCALE_COOKIE}=${l}; path=/; max-age=31536000; samesite=lax`
      document.documentElement.lang = l
      document.documentElement.dir = dirOf(l)
      router.refresh()
    },
    [router],
  )

  const value = useMemo<I18n>(
    () => ({ locale, dir: dirOf(locale), dict, t, tl, duration, ago, setLocale }),
    [locale, dict, t, tl, duration, ago, setLocale],
  )
  return (
    <Ctx.Provider value={value}>
      {/* Radix menus, selects and sliders mirror themselves for Arabic. */}
      <Direction.Provider dir={value.dir}>{children}</Direction.Provider>
    </Ctx.Provider>
  )
}

export function useI18n() {
  const v = useContext(Ctx)
  if (!v) throw new Error("useI18n must be used inside I18nProvider")
  return v
}
