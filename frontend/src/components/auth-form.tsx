"use client"

import { Eye, EyeOff, Loader2 } from "lucide-react"
import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"

import { LanguageSwitcher } from "@/components/language-switcher"
import { SpectralLogo } from "@/components/logo"
import { useI18n } from "@/i18n/provider"
import { postJson } from "@/lib/api"
import { cn } from "@/lib/utils"

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { t } = useI18n()
  const router = useRouter()
  const params = useSearchParams()
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [fullName, setFullName] = useState("")
  const [show, setShow] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const isLogin = mode === "login"
  const ready = username.trim().length >= 3 && password.length >= 6

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!ready || busy) return
    setBusy(true)
    setError(null)
    try {
      await postJson(isLogin ? "/api/auth/login" : "/api/auth/register", {
        username: username.trim(),
        password,
        ...(isLogin ? {} : { full_name: fullName.trim() || undefined }),
      })
      // New accounts set up their company first; the shell sends existing ones there too if needed.
      router.replace(isLogin ? safeNext(params.get("next")) : "/onboarding")
      router.refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : t("auth.error"))
      setBusy(false)
    }
  }

  return (
    <div className="relative flex min-h-dvh flex-col items-center px-4 pt-[14vh] pb-10">
      <LanguageSwitcher showLabel className="absolute end-4 top-4" />
      <SpectralLogo className="mb-8" />
      <h1 className="font-heading mb-8 text-[28px] leading-none tracking-[-0.02em]">
        {isLogin ? t("auth.welcomeBack") : t("auth.createAccount")}
      </h1>
      <form onSubmit={submit} className="flex w-full max-w-[340px] flex-col gap-4">
        {!isLogin && (
          <Field label={t("auth.fullName")} optional={t("auth.optional")}>
            <input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              autoComplete="name"
              className={inputCls}
            />
          </Field>
        )}
        <Field label={t("auth.username")}>
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            autoFocus
            className={inputCls}
          />
        </Field>
        <Field
          label={t("auth.password")}
          aside={isLogin ? <span className="text-subtle text-[13px]">{t("auth.min6")}</span> : undefined}
        >
          <div className="relative">
            <input
              type={show ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={isLogin ? "current-password" : "new-password"}
              className={cn(inputCls, "pe-10")}
            />
            <button
              type="button"
              onClick={() => setShow((s) => !s)}
              aria-label={show ? t("auth.hidePassword") : t("auth.showPassword")}
              className="text-subtle hover:text-foreground focus-ring absolute top-1/2 end-2 grid size-7 -translate-y-1/2 place-items-center rounded-md"
            >
              {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
            </button>
          </div>
        </Field>

        {error && (
          <p role="alert" className="bg-negative-soft text-negative rounded-[10px] px-3 py-2 text-[13px]">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={!ready || busy}
          className="bg-foreground text-background focus-ring mt-1 inline-flex h-10 items-center justify-center gap-2 rounded-[10px] text-sm font-medium transition-colors duration-75 hover:bg-foreground/85 disabled:bg-gray-alpha-200 disabled:text-muted-foreground"
        >
          {busy && <Loader2 className="size-4 animate-spin" />}
          {isLogin ? t("auth.signIn") : t("auth.signUpBtn")}
        </button>
      </form>
      <p className="text-muted-foreground mt-6 text-[13px]">
        {isLogin ? t("auth.noAccount") : t("auth.haveAccount")}{" "}
        <Link href={isLogin ? "/register" : "/login"} className="text-foreground underline underline-offset-2">
          {isLogin ? t("auth.signUp") : t("auth.signIn")}
        </Link>
      </p>
    </div>
  )
}

/** Only same-origin paths: rejects "//host", "/\host" and absolute URLs. */
function safeNext(next: string | null): string {
  if (!next || !/^\/(?![/\\])/.test(next)) return "/"
  try {
    const url = new URL(next, window.location.origin)
    return url.origin === window.location.origin ? url.pathname + url.search + url.hash : "/"
  } catch {
    return "/"
  }
}

const inputCls =
  "h-10 w-full rounded-[10px] border border-gray-alpha-200 bg-transparent px-3 text-sm outline-none transition-colors placeholder:text-subtle hover:border-gray-alpha-200 focus-visible:border-foreground"

function Field({
  label,
  optional,
  aside,
  children,
}: {
  label: string
  optional?: string
  aside?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="flex items-center justify-between text-sm font-medium">
        <span>
          {label}
          {optional && <span className="text-subtle font-normal"> {optional}</span>}
        </span>
        {aside}
      </span>
      {children}
    </label>
  )
}
