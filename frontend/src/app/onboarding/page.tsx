"use client"

import { Loader2 } from "lucide-react"
import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"
import { toast } from "sonner"
import useSWR from "swr"

import { LanguageSwitcher } from "@/components/language-switcher"
import { SpectralLogo } from "@/components/logo"
import {
  BasicsSection,
  CategoriesSection,
  draftFrom,
  errorMessage,
  saveCompany,
  type CompanyDraft,
} from "@/components/spectral/company-form"
import { useI18n } from "@/i18n/provider"
import { fetcher, type CompanyPresets } from "@/lib/api"
import { useMe } from "@/lib/company"
import { cn } from "@/lib/utils"

const STEPS = ["company.stepBasics", "company.stepCategories"] as const

export default function OnboardingPage() {
  const router = useRouter()
  const { data: me } = useMe()
  const { data: presets } = useSWR<CompanyPresets>("/api/company/presets", fetcher)

  useEffect(() => {
    if (me?.company) router.replace("/")
  }, [me?.company, router])

  if (!presets || !me || me.company) {
    return (
      <div className="grid min-h-dvh place-items-center">
        <Loader2 className="text-subtle size-5 animate-spin" />
      </div>
    )
  }
  return <Onboarding presets={presets} />
}

function Onboarding({ presets }: { presets: CompanyPresets }) {
  const { t } = useI18n()
  const router = useRouter()
  const { data: me, mutate } = useMe()
  const [draft, setDraft] = useState<CompanyDraft>(() => draftFrom(null, presets))
  const [step, setStep] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const set = (patch: Partial<CompanyDraft>) => setDraft((d) => ({ ...d, ...patch }))
  const named = draft.name.trim().length > 0
  const last = step === STEPS.length - 1

  async function finish() {
    if (!named || busy) return
    setBusy(true)
    setError(null)
    try {
      const company = await saveCompany(draft, "create")
      await mutate({ ...me!, company, company_id: company.id, company_role: "owner" }, { revalidate: true })
      toast.success(t("company.created", { name: company.name }))
      router.replace("/")
    } catch (e) {
      setError(errorMessage(e, t("auth.error")))
      setBusy(false)
    }
  }

  return (
    <div className="relative flex min-h-dvh flex-col items-center px-4 pt-[10vh] pb-10">
      <LanguageSwitcher showLabel className="absolute end-4 top-4" />
      <SpectralLogo className="mb-8" />
      <div className="w-full max-w-[520px]">
        <p className="text-subtle mb-2 text-[13px]">{t("company.step", { n: step + 1, total: STEPS.length })}</p>
        <h1 className="font-heading text-[28px] leading-tight tracking-[-0.02em]">{t("company.onboardingTitle")}</h1>
        <p className="text-muted-foreground mt-2 text-sm">{t("company.onboardingSubtitle")}</p>

        <ol className="mt-6 mb-7 grid grid-cols-2 gap-2">
          {STEPS.map((label, i) => (
            <li key={label}>
              <button
                type="button"
                disabled={i > 0 && !named}
                onClick={() => setStep(i)}
                className="focus-ring group w-full rounded-md text-start disabled:cursor-not-allowed"
              >
                <span className={cn("block h-1 rounded-full transition-colors", i <= step ? "bg-foreground" : "bg-gray-alpha-200")} />
                <span className={cn("mt-2 block text-xs", i === step ? "text-foreground font-medium" : "text-muted-foreground")}>{t(label)}</span>
              </button>
            </li>
          ))}
        </ol>

        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (last) finish()
            else if (named) setStep(step + 1)
          }}
        >
          {step === 0 && <BasicsSection draft={draft} set={set} presets={presets} autoFocus />}
          {step === 1 && <CategoriesSection draft={draft} set={set} presets={presets} />}

          {error && (
            <p role="alert" className="bg-negative-soft text-negative mt-5 rounded-[10px] px-3 py-2 text-[13px]">
              {error}
            </p>
          )}

          <div className="mt-8 flex items-center gap-2">
            {step > 0 && (
              <button type="button" onClick={() => setStep(step - 1)} className="focus-ring hover:bg-gray-alpha-50 h-10 rounded-[10px] border border-gray-alpha-200 px-4 text-sm font-medium">
                {t("company.back")}
              </button>
            )}
            <span className="flex-1" />
            <button
              type="submit"
              disabled={!named || busy}
              className="bg-foreground text-background focus-ring hover:bg-foreground/85 disabled:bg-gray-alpha-200 disabled:text-muted-foreground inline-flex h-10 items-center gap-2 rounded-[10px] px-5 text-sm font-medium"
            >
              {busy && <Loader2 className="size-4 animate-spin" />}
              {last ? t("company.finish") : t("company.next")}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
