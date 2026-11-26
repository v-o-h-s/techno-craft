export const LOCALES = ["en", "fr", "ar"] as const
export type Locale = (typeof LOCALES)[number]
export const DEFAULT_LOCALE: Locale = "en"
export const LOCALE_COOKIE = "spectral_locale"

export const isLocale = (v: unknown): v is Locale => LOCALES.includes(v as Locale)
export const dirOf = (l: Locale) => (l === "ar" ? "rtl" : "ltr")
