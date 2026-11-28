"use client"

import {
  AudioLines,
  Building2,
  ChartColumnBig,
  Check,
  ClipboardCheck,
  ChevronsUpDown,
  Code2,
  Globe,
  LogOut,
  MessagesSquare,
  Moon,
  PanelLeft,
  Phone,
  Search,
  Sun,
} from "lucide-react"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { useTheme } from "next-themes"
import { createContext, useContext, useEffect, useState } from "react"

import { LanguageSwitcher } from "@/components/language-switcher"
import { SpectralLogo, SpectralMark } from "@/components/logo"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { LOCALES } from "@/i18n/config"
import { useI18n } from "@/i18n/provider"
import { CompanyAvatar } from "@/components/spectral/company-form"
import { postJson } from "@/lib/api"
import { useCompany, useMe } from "@/lib/company"
import { cn } from "@/lib/utils"

const NAV = [
  { href: "/", label: "nav.speechToText", icon: AudioLines },
  { href: "/calls", label: "nav.calls", icon: Phone },
  { href: "/review", label: "nav.review", icon: ClipboardCheck },
  { href: "/analytics", label: "nav.analytics", icon: ChartColumnBig },
  { href: "/assistant", label: "nav.assistant", icon: MessagesSquare },
]
const WORKSPACE = [
  { href: "/settings", label: "nav.company", icon: Building2 },
  { href: "/developers", label: "nav.developers", icon: Code2 },
]

export type Crumb = { label: string; href?: string }
const CrumbCtx = createContext<(c: Crumb[]) => void>(() => {})

/** Pages call this to set the header breadcrumbs. */
export function useBreadcrumbs(crumbs: Crumb[]) {
  const set = useContext(CrumbCtx)
  const key = JSON.stringify(crumbs)
  useEffect(() => set(JSON.parse(key)), [key, set])
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter()
  const { data: me } = useMe()
  const [collapsed, setCollapsed] = useState(false)
  const [crumbs, setCrumbs] = useState<Crumb[]>([])
  const [searchOpen, setSearchOpen] = useState(false)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault()
        setSearchOpen((o) => !o)
      }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [])

  // Every account belongs to a company; until it has one, onboarding comes first.
  const needsCompany = !!me && !me.company
  useEffect(() => {
    if (needsCompany) router.replace("/onboarding")
  }, [needsCompany, router])
  if (needsCompany) return null

  return (
    <CrumbCtx.Provider value={setCrumbs}>
      <div className="flex min-h-dvh">
        <Sidebar collapsed={collapsed} />
        <div className="flex min-w-0 flex-1 flex-col">
          <Header
            crumbs={crumbs}
            onToggle={() => setCollapsed((c) => !c)}
            onSearch={() => setSearchOpen(true)}
          />
          <main className="flex-1 px-5 pt-6 pb-16 lg:px-8">{children}</main>
        </div>
      </div>
      <SearchDialog open={searchOpen} onOpenChange={setSearchOpen} />
    </CrumbCtx.Provider>
  )
}

function Sidebar({ collapsed }: { collapsed: boolean }) {
  const { t } = useI18n()
  const pathname = usePathname()
  const isActive = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href))

  return (
    <aside
      className={cn(
        "border-sidebar-border bg-sidebar sticky top-0 hidden h-dvh shrink-0 flex-col border-e transition-[width] duration-150 lg:flex",
        collapsed ? "w-[60px]" : "w-64",
      )}
    >
      <div className="flex h-[50px] items-center px-[18px]">
        <Link href="/" className="focus-ring rounded-md">
          {collapsed ? <SpectralMark className="size-[18px]" /> : <SpectralLogo />}
        </Link>
      </div>
      <nav className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 pt-2">
        <CompanyCard collapsed={collapsed} />
        <NavGroup items={NAV} isActive={isActive} collapsed={collapsed} />
        <div>
          {!collapsed && <p className="text-subtle mb-1.5 px-2 text-xs font-medium">{t("nav.workspace")}</p>}
          <NavGroup items={WORKSPACE} isActive={isActive} collapsed={collapsed} />
        </div>
      </nav>
      <div className="flex flex-col gap-2 p-3">
        <UserMenu collapsed={collapsed} />
      </div>
    </aside>
  )
}

function CompanyCard({ collapsed }: { collapsed: boolean }) {
  const { tl } = useI18n()
  const company = useCompany()
  return (
    <Link
      href="/settings"
      title={company?.name}
      className={cn(
        "focus-ring hover:bg-gray-alpha-100 flex items-center gap-2.5 rounded-xl border border-gray-alpha-200 p-2 transition-colors",
        collapsed && "justify-center border-transparent p-1",
      )}
    >
      <CompanyAvatar company={company} className="size-8 rounded-lg" />
      {!collapsed && (
        <span className="min-w-0 flex-1">
          <span dir="auto" className="block truncate text-start text-sm font-medium">{company?.name ?? "…"}</span>
          <span className="text-muted-foreground block truncate text-xs">{company ? tl("industry", company.industry).split(" · ")[0] : ""}</span>
        </span>
      )}
    </Link>
  )
}

function NavGroup({
  items,
  isActive,
  collapsed,
}: {
  items: typeof NAV
  isActive: (href: string) => boolean
  collapsed: boolean
}) {
  const { t, dir } = useI18n()
  return (
    <ul className="flex flex-col gap-px">
      {items.map(({ href, label, icon: Icon }) => {
        const active = isActive(href)
        const link = (
          <Link
            href={href}
            className={cn(
              "focus-ring flex h-8 items-center gap-2.5 rounded-lg px-2 text-sm font-medium transition-colors duration-75",
              active ? "bg-gray-alpha-100 text-foreground" : "text-foreground/90 hover:bg-gray-alpha-100",
              collapsed && "justify-center px-0",
            )}
          >
            <Icon className={cn("size-[18px] shrink-0", active ? "text-foreground" : "text-muted-foreground")} strokeWidth={1.75} />
            {!collapsed && <span className="truncate">{t(label)}</span>}
          </Link>
        )
        return (
          <li key={href}>
            {collapsed ? (
              <Tooltip>
                <TooltipTrigger asChild>{link}</TooltipTrigger>
                <TooltipContent side={dir === "rtl" ? "left" : "right"}>{t(label)}</TooltipContent>
              </Tooltip>
            ) : (
              link
            )}
          </li>
        )
      })}
    </ul>
  )
}

function UserMenu({ collapsed }: { collapsed: boolean }) {
  const router = useRouter()
  const { theme, setTheme } = useTheme()
  const { t, locale, setLocale } = useI18n()
  const { data: user } = useMe()
  const initials = (user?.full_name || user?.username || "?").slice(0, 1).toUpperCase()

  async function signOut() {
    await postJson("/api/auth/logout").catch(() => {})
    router.replace("/login")
    router.refresh()
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className={cn(
          "focus-ring hover:bg-gray-alpha-100 flex h-11 w-full items-center gap-2.5 rounded-xl px-2 text-start transition-colors",
          collapsed && "justify-center px-0",
        )}
      >
        <span className="bg-foreground text-background grid size-7 shrink-0 place-items-center rounded-full text-xs font-medium">
          {initials}
        </span>
        {!collapsed && (
          <>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium">{user?.full_name || user?.username || "…"}</span>
              <span className="text-muted-foreground block truncate text-xs">@{user?.username ?? ""}</span>
            </span>
            <ChevronsUpDown className="text-subtle size-4" />
          </>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent side="top" align="start" className="w-56">
        <DropdownMenuLabel className="text-muted-foreground text-xs font-normal">{t("shell.signedInAs", { user: user?.username ?? "" })}</DropdownMenuLabel>
        <DropdownMenuItem onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
          {theme === "dark" ? <Sun /> : <Moon />}
          {theme === "dark" ? t("shell.lightMode") : t("shell.darkMode")}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuLabel className="text-muted-foreground text-xs font-normal">{t("lang.label")}</DropdownMenuLabel>
        {LOCALES.map((l) => (
          <DropdownMenuItem key={l} onClick={() => setLocale(l)}>
            <Globe />
            <span lang={l} className="flex-1">{t(`lang.${l}`)}</span>
            {l === locale && <Check />}
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={signOut}>
          <LogOut />
          {t("shell.signOut")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function Header({ crumbs, onToggle, onSearch }: { crumbs: Crumb[]; onToggle: () => void; onSearch: () => void }) {
  const { theme, setTheme } = useTheme()
  const { t } = useI18n()
  return (
    <header className="bg-background/90 sticky top-0 z-30 flex h-[50px] items-center gap-3 px-3 backdrop-blur lg:px-4">
      <button
        onClick={onToggle}
        aria-label={t("shell.toggleSidebar")}
        className="focus-ring text-muted-foreground hover:bg-gray-alpha-100 hover:text-foreground hidden size-8 place-items-center rounded-lg lg:grid"
      >
        <PanelLeft className="size-[18px]" strokeWidth={1.75} />
      </button>
      <Link href="/" className="lg:hidden">
        <SpectralMark />
      </Link>
      <nav aria-label={t("platform.breadcrumb")} className="flex min-w-0 items-center gap-1.5 text-sm">
        {crumbs.map((c, i) => (
          <span key={i} className="flex min-w-0 items-center gap-1.5">
            {i > 0 && <span className="text-subtle">/</span>}
            {c.href ? (
              <Link href={c.href} className="text-muted-foreground hover:text-foreground truncate">
                {c.label}
              </Link>
            ) : (
              <span className="truncate font-medium">{c.label}</span>
            )}
          </span>
        ))}
      </nav>
      <button
        onClick={onSearch}
        className="focus-ring text-muted-foreground hover:bg-gray-alpha-50 mx-auto hidden h-8 w-[260px] items-center gap-2 rounded-[10px] border border-gray-alpha-200 px-2.5 text-[13px] font-medium md:flex"
      >
        <Search className="size-3.5" />
        {t("shell.searchCalls")}
        <kbd className="bg-gray-alpha-100 ms-auto rounded px-1.5 py-px font-sans text-[11px]">Ctrl K</kbd>
      </button>
      <div className="ms-auto flex items-center gap-2 md:ms-0">
        <a
          href="http://localhost:8000/docs"
          target="_blank"
          rel="noreferrer"
          className="focus-ring hover:bg-gray-alpha-50 hidden h-8 items-center rounded-[10px] border border-gray-alpha-200 px-2.5 text-[13px] font-medium sm:inline-flex"
        >
          {t("shell.apiDocs")}
        </a>
        <LanguageSwitcher />
        <button
          onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          aria-label={t("shell.toggleTheme")}
          className="focus-ring hover:bg-gray-alpha-50 grid size-8 place-items-center rounded-[10px] border border-gray-alpha-200"
        >
          <Sun className="size-4 dark:hidden" />
          <Moon className="hidden size-4 dark:block" />
        </button>
      </div>
    </header>
  )
}

function SearchDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const router = useRouter()
  const { t } = useI18n()
  const [q, setQ] = useState("")
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent showCloseButton={false} className="top-[20%] translate-y-0 gap-0 p-0 sm:max-w-lg">
        <DialogTitle className="sr-only">{t("shell.searchCalls")}</DialogTitle>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            onOpenChange(false)
            router.push(`/calls?q=${encodeURIComponent(q.trim())}`)
          }}
          className="flex items-center gap-2 px-4"
        >
          <Search className="text-muted-foreground size-4" />
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t("shell.searchPlaceholder")}
            className="h-12 flex-1 bg-transparent text-sm outline-none"
          />
        </form>
        <p className="text-muted-foreground border-t px-4 py-2.5 text-xs">
          {t("shell.searchHint")}
        </p>
      </DialogContent>
    </Dialog>
  )
}
