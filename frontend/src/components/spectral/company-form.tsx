"use client"

import { Plus, RotateCcw, X } from "lucide-react"
import { useState } from "react"

import { useI18n } from "@/i18n/provider"
import { api, ApiError, type Category, type Company, type CompanyPresets } from "@/lib/api"
import { cn } from "@/lib/utils"

export interface CompanyDraft {
  name: string
  industry: string
  country: string
  languages: string[]
  description: string
  support_line: string
  categories: Category[]
  /** False until the user edits categories, so switching industry swaps in that preset. */
  categoriesTouched: boolean
}

export function presetFor(presets: CompanyPresets | undefined, industry: string): Category[] {
  const keys = presets?.industries.find((i) => i.key === industry)?.categories ?? ["other"]
  return keys.map((key) => ({ key }))
}

export function draftFrom(company: Company | null, presets: CompanyPresets | undefined): CompanyDraft {
  const industry = company?.industry ?? presets?.default_industry ?? "utility"
  return {
    name: company?.name ?? "",
    industry,
    // Spectral is tuned for Algerian call centers, so new companies start there.
    country: company ? (company.country ?? "") : "Algeria",
    languages: company?.languages ?? presets?.default_languages ?? ["darija", "french", "arabic"],
    description: company?.description ?? "",
    support_line: company?.support_line ?? "",
    categories: company?.categories ?? presetFor(presets, industry),
    categoriesTouched: !!company,
  }
}

/** Create (onboarding) or update the company. Country and languages keep their defaults. */
export async function saveCompany(draft: CompanyDraft, mode: "create" | "update"): Promise<Company> {
  const body = {
    name: draft.name.trim(),
    industry: draft.industry,
    country: draft.country.trim() || null,
    languages: draft.languages,
    description: draft.description.trim() || null,
    support_line: draft.support_line.trim() || null,
    categories: draft.categories,
  }
  return api<Company>("/api/company", {
    method: mode === "create" ? "POST" : "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
}

export function errorMessage(e: unknown, fallback: string) {
  return e instanceof ApiError || e instanceof Error ? e.message : fallback
}

type Setter = (patch: Partial<CompanyDraft>) => void

export function BasicsSection({ draft, set, presets, autoFocus }: { draft: CompanyDraft; set: Setter; presets?: CompanyPresets; autoFocus?: boolean }) {
  const { t, tl } = useI18n()
  return (
    <div className="flex flex-col gap-5">
      <Field label={t("company.name")}>
        <input
          value={draft.name}
          onChange={(e) => set({ name: e.target.value })}
          placeholder={t("company.namePlaceholder")}
          maxLength={80}
          autoFocus={autoFocus}
          dir="auto"
          className={inputCls}
        />
      </Field>
      <Field label={t("company.industry")} hint={t("company.industryHint")}>
        <div role="radiogroup" className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {(presets?.industries ?? []).map(({ key }) => (
            <button
              key={key}
              type="button"
              role="radio"
              aria-checked={draft.industry === key}
              onClick={() =>
                set({
                  industry: key,
                  ...(draft.categoriesTouched ? {} : { categories: presetFor(presets, key) }),
                })
              }
              className={cn(
                "focus-ring flex h-10 items-center gap-2 rounded-[10px] border px-3 text-start text-sm transition-colors",
                draft.industry === key ? "border-foreground bg-gray-alpha-50 font-medium" : "border-gray-alpha-200 hover:bg-gray-alpha-50",
              )}
            >
              <span className={cn("size-2 shrink-0 rounded-full border", draft.industry === key ? "border-foreground bg-foreground" : "border-gray-alpha-400")} />
              <span className="truncate">{tl("industry", key)}</span>
            </button>
          ))}
        </div>
      </Field>
    </div>
  )
}

export function CategoriesSection({ draft, set, presets }: { draft: CompanyDraft; set: Setter; presets?: CompanyPresets }) {
  const { t, tl } = useI18n()
  const [label, setLabel] = useState("")
  const label_ = (c: Category) => c.label ?? tl("purpose", c.key)
  const update = (categories: Category[]) => set({ categories, categoriesTouched: true })

  function add() {
    const text = label.trim().slice(0, 40)
    if (!text) return
    const slug = text.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 30)
    let key = `custom_${slug || Math.random().toString(36).slice(2, 8)}`
    while (draft.categories.some((c) => c.key === key)) key += "_2"
    const others = draft.categories.filter((c) => c.key !== "other")
    update([...others, { key, label: text }, { key: "other" }])
    setLabel("")
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-muted-foreground text-[13px]">{t("company.categoriesHint")}</p>
      <ul className="flex flex-wrap gap-1.5">
        {draft.categories.map((c) => (
          <li key={c.key} className="bg-gray-alpha-100 inline-flex h-8 items-center gap-1 rounded-full ps-3 pe-1 text-[13px]">
            <span dir="auto">{label_(c)}</span>
            {c.key === "other" ? (
              <span className="w-1.5" />
            ) : (
              <button
                type="button"
                aria-label={t("company.remove", { name: label_(c) })}
                onClick={() => update(draft.categories.filter((x) => x.key !== c.key))}
                className="text-muted-foreground hover:bg-gray-alpha-200 hover:text-foreground focus-ring grid size-6 place-items-center rounded-full"
              >
                <X className="size-3.5" />
              </button>
            )}
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <input
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault()
              add()
            }
          }}
          placeholder={t("company.addCategoryPlaceholder")}
          aria-label={t("company.addCategory")}
          maxLength={40}
          dir="auto"
          className={cn(inputCls, "flex-1")}
        />
        <button type="button" onClick={add} disabled={!label.trim()} className={cn(outlineBtn, "h-10 disabled:opacity-50")}>
          <Plus className="size-4" />
          {t("company.add")}
        </button>
      </div>
      <button
        type="button"
        onClick={() => set({ categories: presetFor(presets, draft.industry), categoriesTouched: false })}
        className="text-muted-foreground hover:text-foreground focus-ring inline-flex w-fit items-center gap-1.5 rounded-md text-[13px]"
      >
        <RotateCcw className="size-3.5" />
        {t("company.resetPreset")}
      </button>
    </div>
  )
}

/** Square company mark: the uploaded logo, else the first letter of the name. */
export function CompanyAvatar({ company, className }: { company: Pick<Company, "name" | "has_logo" | "logo_version"> | null; className?: string }) {
  return (
    <span className={cn("bg-gray-alpha-100 grid size-7 shrink-0 place-items-center overflow-hidden rounded-md text-xs font-semibold", className)}>
      {company?.has_logo ? (
        // eslint-disable-next-line @next/next/no-img-element -- authenticated API image
        <img src={logoSrc(company)} alt="" className="size-full object-contain" />
      ) : (
        (company?.name || "?").slice(0, 1).toUpperCase()
      )}
    </span>
  )
}

export const logoSrc = (company: Pick<Company, "logo_version"> | null | undefined) =>
  `/api/company/logo?v=${company?.logo_version ?? ""}`

export const inputCls =
  "h-10 w-full rounded-[10px] border border-gray-alpha-200 bg-transparent px-3 text-sm outline-none transition-colors placeholder:text-subtle focus-visible:border-foreground"

export const outlineBtn =
  "focus-ring hover:bg-gray-alpha-50 inline-flex h-8 items-center gap-1.5 rounded-[10px] border border-gray-alpha-200 px-2.5 text-[13px] font-medium"

function Field({ label, optional, hint, children }: { label: string; optional?: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium">
        {label}
        {optional && <span className="text-subtle ms-1.5 text-[13px] font-normal">({optional})</span>}
      </span>
      {children}
      {hint && <p className="text-subtle text-xs">{hint}</p>}
    </div>
  )
}
