"use client"

import { AnalysisPolicyForm } from "@/components/spectral/analysis-policy-form"
import { Loader2 } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"
import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import { PageHeader, Section } from "@/components/spectral/bits"
import {
  BasicsSection,
  CategoriesSection,
  draftFrom,
  errorMessage,
  saveCompany,
  type CompanyDraft,
} from "@/components/spectral/company-form"
import { useI18n } from "@/i18n/provider"
import { fetcher, type Company, type CompanyPresets, type User } from "@/lib/api"
import { useMe } from "@/lib/company"

export default function CompanySettingsPage() {
  const { t } = useI18n()
  useBreadcrumbs([{ label: t("nav.company") }])
  const { data: me } = useMe()
  const { data: presets } = useSWR<CompanyPresets>("/api/company/presets", fetcher)

  if (!me?.company || !presets) {
    return (
      <div className="grid h-64 place-items-center">
        <Loader2 className="text-subtle size-5 animate-spin" />
      </div>
    )
  }
  return <CompanySettings me={me} company={me.company} presets={presets} />
}

function CompanySettings({ me, company, presets }: { me: User; company: Company; presets: CompanyPresets }) {
  const { t } = useI18n()
  const { mutate } = useMe()
  const [draft, setDraft] = useState<CompanyDraft>(() => draftFrom(company, presets))
  const [busy, setBusy] = useState(false)

  const owner = me.company_role === "owner"
  const set = (patch: Partial<CompanyDraft>) => setDraft((d) => ({ ...d, ...patch }))

  async function save(e: React.FormEvent) {
    e.preventDefault()
    if (!draft.name.trim() || busy) return
    setBusy(true)
    try {
      const updated = await saveCompany(draft, "update")
      await mutate({ ...me, company: updated })
      setDraft(draftFrom(updated, presets))
      toast.success(t("company.saved"))
    } catch (err) {
      toast.error(errorMessage(err, t("auth.error")))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-[880px]">
      <PageHeader
        title={t("analysisSettings.title")}
        description={t("analysisSettings.description")}
      />
      {!owner && <p className="bg-gray-alpha-100 text-muted-foreground mb-4 rounded-[10px] px-3 py-2 text-[13px]">{t("company.ownerOnly")}</p>}
      <AnalysisPolicyForm owner={owner} />
      <details className="mt-6 rounded-xl border border-gray-alpha-200 p-4">
        <summary className="cursor-pointer text-sm font-medium">{t("analysisSettings.profile")}</summary>
        <form onSubmit={save} className="mt-4">
      <fieldset disabled={!owner || busy} className="flex flex-col gap-4">
        <Section title={t("company.stepBasics")}>
          <BasicsSection draft={draft} set={set} presets={presets} />
        </Section>
        <Section title={t("company.stepCategories")}>
          <CategoriesSection draft={draft} set={set} presets={presets} />
          <p className="text-subtle mt-4 text-xs">{t("company.categoriesChangedNote")}</p>
        </Section>
      </fieldset>
          {owner && <button type="submit" disabled={!draft.name.trim() || busy}
            className="bg-foreground text-background mt-4 rounded-lg px-3 py-2 text-sm disabled:opacity-40">
            {busy ? t("analysisSettings.saving") : t("company.save")}
          </button>}
        </form>
      </details>
    </div>
  )
}
