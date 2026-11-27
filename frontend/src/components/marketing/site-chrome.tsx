"use client"

import { Menu } from "lucide-react"
import Link from "next/link"
import { useState } from "react"

import { LanguageSwitcher } from "@/components/language-switcher"
import { SpectralLogo } from "@/components/logo"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { useI18n } from "@/i18n/provider"
import { cn } from "@/lib/utils"

/** Pill-shaped call to action used across the public site. */
export function PillLink({ href, children, variant = "solid", className }: {
  href: string
  children: React.ReactNode
  variant?: "solid" | "outline"
  className?: string
}) {
  return (
    <Button
      asChild
      variant={variant === "solid" ? "default" : "outline"}
      className={cn("h-11 rounded-full px-5 text-[15px] shadow-none", variant === "outline" && "bg-transparent", className)}
    >
      <Link href={href}>{children}</Link>
    </Button>
  )
}

export function SiteHeader({ signedIn }: { signedIn: boolean }) {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const links = [
    { href: "/welcome#product", label: t("marketing.nav.product") },
    { href: "/welcome#how-it-works", label: t("marketing.nav.howItWorks") },
    { href: "/pricing", label: t("marketing.nav.pricing") },
  ]
  return (
    <header className="sticky top-0 z-40 border-b border-transparent bg-background/85 backdrop-blur-md supports-[backdrop-filter]:bg-background/70">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <Link href="/welcome" className="focus-ring rounded-md" aria-label="Spectral">
          <SpectralLogo />
        </Link>
        <nav className="hidden items-center gap-1 md:flex">
          {links.map((l) => (
            <Link key={l.href} href={l.href} className="focus-ring rounded-full px-3 py-1.5 text-[14px] text-muted-foreground transition-colors hover:text-foreground">
              {l.label}
            </Link>
          ))}
        </nav>
        <div className="ms-auto flex items-center gap-2">
          <LanguageSwitcher className="hidden sm:inline-flex" />
          {signedIn ? (
            <PillLink href="/" className="h-9 px-4 text-[14px]">{t("marketing.nav.openApp")}</PillLink>
          ) : (
            <>
              <Link href="/login" className="focus-ring hidden rounded-full px-3 py-1.5 text-[14px] font-medium sm:inline-block">
                {t("marketing.nav.logIn")}
              </Link>
              <PillLink href="/register" className="h-9 px-4 text-[14px]">{t("marketing.nav.getStarted")}</PillLink>
            </>
          )}
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="rounded-full md:hidden" aria-label={t("shell.toggleSidebar")}>
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="top" className="gap-1 px-4 pt-14 pb-6">
              <SheetTitle className="sr-only">Spectral</SheetTitle>
              {links.map((l) => (
                <Link key={l.href} href={l.href} onClick={() => setOpen(false)} className="focus-ring rounded-lg px-2 py-2.5 text-[17px]">
                  {l.label}
                </Link>
              ))}
              {!signedIn && (
                <Link href="/login" onClick={() => setOpen(false)} className="focus-ring rounded-lg px-2 py-2.5 text-[17px]">
                  {t("marketing.nav.logIn")}
                </Link>
              )}
              <LanguageSwitcher showLabel className="mt-3 w-fit" />
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  )
}

export function SiteFooter() {
  const { t } = useI18n()
  return (
    <footer className="border-t border-gray-alpha-200">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 md:grid-cols-[1.5fr_1fr_1fr]">
        <div className="space-y-3">
          <SpectralLogo />
          <p className="max-w-xs text-[14px] text-muted-foreground">{t("marketing.footer.tagline")}</p>
        </div>
        <FooterColumn title={t("marketing.footer.product")} links={[
          ["/welcome#product", t("marketing.nav.product")],
          ["/welcome#how-it-works", t("marketing.nav.howItWorks")],
          ["/pricing", t("marketing.nav.pricing")],
        ]} />
        <FooterColumn title={t("marketing.footer.account")} links={[
          ["/login", t("marketing.nav.logIn")],
          ["/register", t("marketing.footer.signUp")],
        ]} />
      </div>
      <div className="mx-auto max-w-6xl px-4 pb-10 text-[13px] text-subtle sm:px-6">
        {t("marketing.footer.rights", { year: new Date().getFullYear() })}
      </div>
    </footer>
  )
}

function FooterColumn({ title, links }: { title: string; links: [string, string][] }) {
  return (
    <div>
      <h3 className="mb-3 text-[14px] font-medium">{title}</h3>
      <ul className="space-y-2">
        {links.map(([href, label]) => (
          <li key={href}>
            <Link href={href} className="focus-ring rounded text-[14px] text-muted-foreground hover:text-foreground">{label}</Link>
          </li>
        ))}
      </ul>
    </div>
  )
}
