import { cookies } from "next/headers"
import { DEFAULT_LOCALE, isLocale, LOCALE_COOKIE } from "./config"
import en from "./en"
import fr from "./fr"
import ar from "./ar"

export async function getLocale() {
  const locale = (await cookies()).get(LOCALE_COOKIE)?.value
  return isLocale(locale) ? locale : DEFAULT_LOCALE
}

export async function getDictionary() {
  return { en, fr, ar }[await getLocale()]
}
