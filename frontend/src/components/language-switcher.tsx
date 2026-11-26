"use client"

import { Check, Globe } from "lucide-react"

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { LOCALES } from "@/i18n/config"
import { useI18n } from "@/i18n/provider"
import { cn } from "@/lib/utils"

export function LanguageSwitcher({ className, showLabel }: { className?: string; showLabel?: boolean }) {
  const { locale, setLocale, t } = useI18n()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={t("lang.label")}
        className={cn(
          "focus-ring hover:bg-gray-alpha-50 inline-flex h-8 items-center gap-1.5 rounded-[10px] border border-gray-alpha-200 px-2 text-[13px] font-medium",
          className,
        )}
      >
        <Globe className="size-4" />
        {showLabel ? t(`lang.${locale}`) : locale.toUpperCase()}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-36">
        {LOCALES.map((l) => (
          <DropdownMenuItem key={l} onClick={() => setLocale(l)} className="justify-between">
            <span lang={l}>{t(`lang.${l}`)}</span>
            {l === locale && <Check className="size-4" />}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
