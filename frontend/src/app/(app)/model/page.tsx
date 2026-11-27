"use client"

import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import { PageHeader, Pill, Section } from "@/components/spectral/bits"
import { useI18n } from "@/i18n/provider"
import { fetcher } from "@/lib/api"

export default function ModelPage() {
  const { t, dict } = useI18n()
  const m = dict.model
  useBreadcrumbs([{ label: t("nav.workspace") }, { label: t("nav.model") }])
  const { data } = useSWR<{ stt_provider: string; stt_model: string | null; llm_model: string }>("/api/health", fetcher)
  return (
    <div className="mx-auto w-full max-w-[900px]">
      <PageHeader title={m.title} description={m.description} />

      <div className="mb-6 grid gap-3 sm:grid-cols-2">
        <div className="rounded-2xl border border-gray-alpha-200 p-4">
          <p className="text-muted-foreground text-[13px] font-medium">{m.asr}</p>
          <p className="mt-2 text-sm font-medium">{data?.stt_provider === "http" ? m.asrFine : data?.stt_model ? `${data.stt_model.replace(/^google\//, "")} (OpenRouter)` : m.asrMock}</p>
          <p className="text-muted-foreground mt-1 text-xs">{m.asrNote}</p>
        </div>
        <div className="rounded-2xl border border-gray-alpha-200 p-4">
          <p className="text-muted-foreground text-[13px] font-medium">{m.llm}</p>
          <p className="mt-2 text-sm font-medium">{data?.llm_model.replace(/^ag\//, "") ?? "Gemini"}</p>
          <p className="text-muted-foreground mt-1 text-xs">{m.llmNote}</p>
        </div>
      </div>

      <Section title={m.pipeline} className="mb-4">
        <ol className="flex flex-col gap-4">
          {m.steps.map(([step, body], i) => (
            <li key={step} className="grid grid-cols-[28px_1fr] gap-3">
              <span className="bg-foreground text-background tabular grid size-6 place-items-center rounded-full text-xs font-medium">{i + 1}</span>
              <div>
                <p className="text-sm font-medium">{step}</p>
                <p className="text-muted-foreground mt-0.5 text-sm leading-relaxed">{body}</p>
              </div>
            </li>
          ))}
        </ol>
      </Section>

      <Section title={m.why} className="mb-4">
        <ul className="text-muted-foreground flex list-disc flex-col gap-2 ps-5 text-sm leading-relaxed">
          {m.whyItems.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      </Section>

      <Section title={m.limits} className="mb-4">
        <dl className="flex flex-col divide-y divide-gray-alpha-100">
          {m.limitItems.map(([k, v]) => (
            <div key={k} className="grid gap-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[180px_1fr] sm:gap-4">
              <dt className="text-sm font-medium">{k}</dt>
              <dd className="text-muted-foreground text-sm leading-relaxed">{v}</dd>
            </div>
          ))}
        </dl>
      </Section>

      <Section title={m.security} actions={<Pill tone="warning">{m.reviewBadge}</Pill>}>
        <dl className="flex flex-col divide-y divide-gray-alpha-100">
          {m.securityItems.map(([k, v]) => (
            <div key={k} className="grid gap-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[180px_1fr] sm:gap-4">
              <dt className="text-sm font-medium">{k}</dt>
              <dd className="text-muted-foreground text-sm leading-relaxed">{v}</dd>
            </div>
          ))}
        </dl>
      </Section>
    </div>
  )
}
