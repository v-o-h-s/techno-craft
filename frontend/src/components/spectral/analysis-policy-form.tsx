"use client"

import { Plus, Trash2 } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"
import useSWR from "swr"
import { Section } from "@/components/spectral/bits"
import { useI18n } from "@/i18n/provider"
import { api, fetcher } from "@/lib/api"

type Named = { key: string; label: string }
type Classification = Named & { classes: Named[] }
type Focus = Named & { instruction: string }
type Policy = {
  classifications: Classification[]
  findings: Focus[]
  context: string
  rules: string
  profanity_terms: string[]
}

const field = "w-full rounded-lg border border-gray-alpha-200 bg-background px-3 py-2 text-sm"
const button = "inline-flex items-center gap-1.5 rounded-lg border border-gray-alpha-200 px-3 py-1.5 text-sm hover:bg-gray-alpha-50 disabled:opacity-40"
const named = (prefix: string): Named => ({ key: prefix + crypto.randomUUID().replaceAll("-", ""), label: "" })

export function AnalysisPolicyForm({ owner }: { owner: boolean }) {
  const { t } = useI18n()
  const { data, error, mutate } = useSWR<Policy>("/api/company/analysis", fetcher)
  if (error) return <p role="alert" className="text-negative text-sm">{t("analysisSettings.loadError")}</p>
  if (!data) return <p className="text-muted-foreground text-sm">{t("analysisSettings.loading")}</p>
  return <Editor initial={data} owner={owner} update={mutate} />
}

function Editor({ initial, owner, update }: { initial: Policy; owner: boolean; update: (value: Policy) => Promise<unknown> }) {
  const { t } = useI18n()
  const [draft, setDraft] = useState(initial)
  const [terms, setTerms] = useState(initial.profanity_terms.join("\n"))
  const [busy, setBusy] = useState(false)
  const patch = (change: Partial<Policy>) => setDraft((old) => ({ ...old, ...change }))
  const editClass = (key: string, change: Partial<Classification>) =>
    patch({ classifications: draft.classifications.map((field) => field.key === key ? { ...field, ...change } : field) })
  const editFinding = (key: string, change: Partial<Focus>) =>
    patch({ findings: draft.findings.map((item) => item.key === key ? { ...item, ...change } : item) })

  async function save(event: React.FormEvent) {
    event.preventDefault()
    if (!owner || busy) return
    const profanity_terms = [...new Set(terms.split("\n").map((term) => term.trim()).filter(Boolean))]
    if (profanity_terms.length > 100 || profanity_terms.some((term) => term.length > 120)) {
      toast.error(t("analysisSettings.termLimit"))
      return
    }
    if (draft.classifications.some((field) => !field.label.trim() || field.classes.some((option) => !option.label.trim()) ||
      new Set(field.classes.map((option) => option.label.trim().toLocaleLowerCase())).size !== field.classes.length) ||
      draft.findings.some((item) => !item.label.trim() || !item.instruction.trim())) {
      toast.error(t("analysisSettings.required"))
      return
    }
    setBusy(true)
    try {
      const result = await api<Policy>("/api/company/analysis", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...draft, profanity_terms }),
      })
      await update(result)
      setDraft(result)
      setTerms(result.profanity_terms.join("\n"))
      toast.success(t("analysisSettings.saved"))
    } catch {
      toast.error(t("analysisSettings.saveError"))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={save}>
      <fieldset disabled={!owner || busy} className="space-y-4">
        <Section title={t("analysisSettings.classifications")}>
          <p className="text-muted-foreground mb-3 text-sm">{t("analysisSettings.classHelp")}</p>
          <div className="space-y-3">
            {draft.classifications.map((item) => (
              <div key={item.key} className="space-y-3 rounded-xl border border-gray-alpha-100 p-3">
                <div className="flex items-end gap-2">
                  <label className="min-w-0 grow space-y-1 text-sm">{t("analysisSettings.fieldName")}
                    <input dir="auto" required maxLength={100} className={field} value={item.label} onChange={(e) => editClass(item.key, { label: e.target.value })} />
                  </label>
                  <button type="button" className={button} aria-label={t("analysisSettings.removeField")} onClick={() => patch({ classifications: draft.classifications.filter((entry) => entry.key !== item.key) })}>
                    <Trash2 className="size-4" />
                  </button>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  {item.classes.map((option, index) => <div className="flex items-center gap-1.5" key={option.key}>
                    <input dir="auto" required maxLength={100} className={field} aria-label={t("analysisSettings.classNumber", { n: index + 1 })}
                      placeholder={t("analysisSettings.classNumber", { n: index + 1 })} value={option.label}
                      onChange={(e) => editClass(item.key, { classes: item.classes.map((entry) => entry.key === option.key ? { ...entry, label: e.target.value } : entry) })} />
                    {item.classes.length > 2 && <button type="button" className={button} aria-label={t("analysisSettings.removeClass")}
                      onClick={() => editClass(item.key, { classes: item.classes.filter((entry) => entry.key !== option.key) })}><Trash2 className="size-3.5" /></button>}
                  </div>)}
                </div>
                <button type="button" className={button} disabled={item.classes.length >= 20}
                  onClick={() => editClass(item.key, { classes: [...item.classes, named("c_")] })}><Plus className="size-4" />{t("analysisSettings.addClass")}</button>
              </div>
            ))}
            <button type="button" className={button} disabled={draft.classifications.length >= 12}
              onClick={() => patch({ classifications: [...draft.classifications, { ...named("f_"), classes: [named("c_"), named("c_")] }] })}>
              <Plus className="size-4" />{t("analysisSettings.addField")}
            </button>
          </div>
        </Section>
        <Section title={t("analysisSettings.findings")}>
          <p className="text-muted-foreground mb-3 text-sm">{t("analysisSettings.findingHelp")}</p>
          <div className="space-y-3">
            {draft.findings.map((item) => (
              <div className="space-y-2 rounded-xl border border-gray-alpha-100 p-3" key={item.key}>
                <div className="flex items-end gap-2">
                  <label className="min-w-0 grow space-y-1 text-sm">{t("analysisSettings.findingName")}
                    <input dir="auto" required maxLength={100} className={field} value={item.label} onChange={(e) => editFinding(item.key, { label: e.target.value })} />
                  </label>
                  <button type="button" className={button} aria-label={t("analysisSettings.removeFinding")}
                    onClick={() => patch({ findings: draft.findings.filter((entry) => entry.key !== item.key) })}><Trash2 className="size-4" /></button>
                </div>
                <label className="block space-y-1 text-sm">{t("analysisSettings.focus")}
                  <textarea dir="auto" required maxLength={1200} rows={2} className={field} value={item.instruction}
                    placeholder={t("analysisSettings.focusExample")} onChange={(e) => editFinding(item.key, { instruction: e.target.value })} />
                </label>
              </div>
            ))}
            <button type="button" className={button} disabled={draft.findings.length >= 12}
              onClick={() => patch({ findings: [...draft.findings, { ...named("f_"), instruction: "" }] })}>
              <Plus className="size-4" />{t("analysisSettings.addFinding")}
            </button>
          </div>
        </Section>
        <Section title={t("analysisSettings.companyRules")}>
          <div className="space-y-4">
            <label className="block space-y-1 text-sm">{t("analysisSettings.context")}
              <textarea dir="auto" rows={4} maxLength={6000} className={field} value={draft.context}
                placeholder={t("analysisSettings.contextExample")} onChange={(e) => patch({ context: e.target.value })} />
            </label>
            <label className="block space-y-1 text-sm">{t("analysisSettings.rules")}
              <textarea dir="auto" rows={3} maxLength={4000} className={field} value={draft.rules}
                placeholder={t("analysisSettings.rulesExample")} onChange={(e) => patch({ rules: e.target.value })} />
            </label>
            <label className="block space-y-1 text-sm">{t("analysisSettings.profanity")}
              <textarea dir="auto" rows={3} className={field} value={terms} onChange={(e) => setTerms(e.target.value)}
                aria-describedby="analysis-filter-help" />
            </label>
            <p className="text-muted-foreground text-xs" id="analysis-filter-help">{t("analysisSettings.profanityHelp")}</p>
          </div>
        </Section>
        {owner && <div className="flex items-center justify-between gap-3">
          <p className="text-muted-foreground text-xs">{t("analysisSettings.applies")}</p>
          <button type="submit" className={button + " shrink-0 bg-foreground text-background hover:bg-foreground/85"}>
            {t(busy ? "analysisSettings.saving" : "analysisSettings.save")}
          </button>
        </div>}
      </fieldset>
    </form>
  )
}
