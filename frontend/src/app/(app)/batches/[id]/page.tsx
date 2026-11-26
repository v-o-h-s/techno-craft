"use client"

import { AlertTriangle, ChartColumnBig, Download, Lightbulb, Sparkles, Trash2, Users } from "lucide-react"
import Link from "next/link"
import { useParams, useRouter } from "next/navigation"
import { toast } from "sonner"
import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import {
  BatchStatusPill,
  CallStatusPill,
  Meter,
  PageHeader,
  Pill,
  scoreTone,
  Section,
  SentimentBadge,
  StatCard,
  resolutionTone,
  urgencyTone,
} from "@/components/spectral/bits"
import { countBy, RankedBars, StackedBar } from "@/components/spectral/charts"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Progress } from "@/components/ui/progress"
import { ShimmeringText } from "@/components/ui/shimmering-text"
import { Skeleton } from "@/components/ui/skeleton"
import { useI18n } from "@/i18n/provider"
import { api, fetcher, type BatchDetail } from "@/lib/api"
import { pct } from "@/lib/format"
import { cn } from "@/lib/utils"

export default function BatchPage() {
  const { id } = useParams<{ id: string }>()
  const router = useRouter()
  const { t, tl, ago, duration } = useI18n()
  const { data: batch, error } = useSWR<BatchDetail>(`/api/batches/${id}`, fetcher, {
    refreshInterval: (d) => (!d || d.status === "processing" || d.status === "pending" ? 2000 : 0),
  })
  useBreadcrumbs([{ label: t("nav.batches"), href: "/batches" }, { label: batch?.name ?? "…" }])

  if (error) return <p className="text-negative text-sm">{error.message}</p>
  if (!batch)
    return (
      <div className="mx-auto max-w-[1130px] space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-28 rounded-2xl" />
        <Skeleton className="h-64 rounded-2xl" />
      </div>
    )

  const running = batch.status === "processing" || batch.status === "pending"
  const done = batch.calls.filter((c) => c.status === "done")
  const n = done.length
  const sat = done.map((c) => c.satisfaction_score).filter((v): v is number => v != null)
  const avgSat = sat.length ? sat.reduce((a, b) => a + b, 0) / sat.length : null
  const share = (f: (c: (typeof done)[number]) => boolean) => (n ? (done.filter(f).length / n) * 100 : null)
  const totalDur = batch.calls.reduce((s, c) => s + Number(c.duration_sec ?? 0), 0)
  const ins = batch.insights

  async function remove() {
    if (!confirm(t("batches.confirmDelete", { name: batch!.name, n: batch!.total_files }))) return
    await api(`/api/batches/${id}`, { method: "DELETE" }).then(
      () => {
        toast.success(t("batches.deleted"))
        router.replace("/batches")
      },
      (e) => toast.error(e.message),
    )
  }

  return (
    <div className="mx-auto w-full max-w-[1130px]">
      <PageHeader
        title={
          <span className="flex items-center gap-3">
            {batch.name} <BatchStatusPill status={batch.status} />
          </span>
        }
        description={t("batch.meta", { n: batch.total_files, d: duration(totalDur), ago: ago(batch.created_at) })}
        actions={
          <>
            <Link href={`/analytics?batch=${id}`} className={outlineBtn}>
              <ChartColumnBig className="size-4" />
              {t("nav.analytics")}
            </Link>
            <DropdownMenu>
              <DropdownMenuTrigger className={outlineBtn}>
                <Download className="size-4" />
                {t("batch.export")}
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem asChild>
                  <a href={`/api/batches/${id}/export?format=csv`}>{t("batch.exportCsv")}</a>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <a href={`/api/batches/${id}/export?format=json`}>{t("batch.exportJson")}</a>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            <button onClick={remove} className={cn(outlineBtn, "w-8 justify-center px-0")} aria-label={t("batch.deleteBatch")}>
              <Trash2 className="size-4" />
            </button>
          </>
        }
      />

      {running && (
        <div className="bg-surface mb-6 rounded-2xl p-5">
          <div className="mb-3 flex items-center justify-between gap-4">
            <ShimmeringText
              text={t("batch.progress", { done: batch.processed_files, total: batch.total_files })}
              className="text-sm font-medium"
            />
            <span className="text-muted-foreground tabular text-sm">
              {Math.round((batch.processed_files / Math.max(1, batch.total_files)) * 100)}%
            </span>
          </div>
          <Progress value={(batch.processed_files / Math.max(1, batch.total_files)) * 100} className="h-1.5" />
        </div>
      )}

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label={t("batch.analysed")} value={`${n}/${batch.total_files}`} hint={batch.failed_files ? t("batch.failedN", { n: batch.failed_files }) : t("batch.noErrors")} tone={batch.failed_files ? "warning" : undefined} />
        <StatCard label={t("batch.avgSatisfaction")} value={avgSat != null ? Math.round(avgSat) : "—"} hint={t("batch.outOf100")} tone={scoreTone(avgSat)} />
        <StatCard label={t("batch.satisfied")} value={pct(share((c) => c.satisfaction === "satisfied"))} hint={t("batch.happy")} />
        <StatCard label={t("batch.negativeCalls")} value={pct(share((c) => c.sentiment === "negative"))} tone={(share((c) => c.sentiment === "negative") ?? 0) > 40 ? "negative" : undefined} />
        <StatCard label={t("batch.resolved")} value={pct(share((c) => c.resolution === "resolved"))} hint={t("batch.escalatedN", { n: done.filter((c) => c.resolution === "escalated").length })} />
        <StatCard label={t("batch.critical")} value={done.filter((c) => c.urgency === "critical").length} hint={t("batch.needAction")} tone={done.some((c) => c.urgency === "critical") ? "negative" : undefined} />
      </div>

      {ins && !ins.error && ins.headline && (
        <section className="mb-6 rounded-2xl border border-gray-alpha-200 p-5">
          <div className="mb-4 flex items-center gap-2">
            <Sparkles className="size-4" />
            <h2 className="text-sm font-medium">{t("batch.insights")}</h2>
            <Pill className="ms-auto">Gemini</Pill>
          </div>
          <p dir="auto" className="font-heading mb-5 text-start text-lg leading-snug tracking-[-0.01em]">{ins.headline}</p>
          <div className="grid gap-6 md:grid-cols-2">
            <InsightList title={t("batch.keyFindings")} items={ins.key_findings} />
            <InsightList title={t("batch.recommendations")} items={ins.recommendations} icon={<Lightbulb className="size-3.5" />} />
            {!!ins.risk_alerts?.length && (
              <InsightList title={t("batch.riskAlerts")} items={ins.risk_alerts} icon={<AlertTriangle className="text-negative size-3.5" />} />
            )}
            {!!ins.agent_coaching?.length && (
              <InsightList title={t("batch.agentCoaching")} items={ins.agent_coaching} icon={<Users className="size-3.5" />} />
            )}
          </div>
          {!!ins.top_issues?.length && (
            <div className="mt-6">
              <p className="text-muted-foreground mb-2 text-xs font-medium">{t("batch.topIssues")}</p>
              <div className="flex flex-wrap gap-2">
                {ins.top_issues.map((t, i) => (
                  <Pill key={i} tone={urgencyTone(t.severity)}>
                    <bdi>{t.issue}</bdi> · {t.calls}
                  </Pill>
                ))}
              </div>
            </div>
          )}
        </section>
      )}
      {ins?.error && (
        <p className="bg-warning-soft text-warning mb-6 rounded-xl px-4 py-3 text-sm">
          {t("batch.insightsError")} {ins.error}
        </p>
      )}

      {n > 0 && (
        <div className="mb-6 grid gap-4 lg:grid-cols-3">
          <Section title={t("batch.customerSentiment")}>
            <StackedBar items={countBy(done, (c) => c.sentiment)} order={["positive", "neutral", "negative"]} />
            <div className="mt-6">
              <p className="text-muted-foreground mb-2 text-xs font-medium">{t("batch.resolution")}</p>
              <StackedBar items={countBy(done, (c) => c.resolution)} order={["resolved", "follow_up", "unresolved", "escalated"]} />
            </div>
          </Section>
          <Section title={t("batch.whyCalled")}>
            <RankedBars items={countBy(done, (c) => c.purpose)} group="purpose" limit={6} />
          </Section>
          <Section title={t("batch.languageUrgency")}>
            <RankedBars items={countBy(done, (c) => c.dominant_language)} group="language" />
            <div className="mt-6">
              <StackedBar items={countBy(done, (c) => c.urgency)} order={["low", "medium", "high", "critical"]} />
            </div>
          </Section>
        </div>
      )}

      <h2 className="mb-3 text-sm font-medium">{t("batch.calls")}</h2>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[900px] text-sm">
          <thead>
            <tr className="text-muted-foreground border-b border-gray-alpha-100 text-start">
              <th className="py-2.5 pe-4 font-medium">{t("batch.colFile")}</th>
              <th className="py-2.5 pe-4 font-medium">{t("batch.colPurpose")}</th>
              <th className="py-2.5 pe-4 font-medium">{t("batch.colSentiment")}</th>
              <th className="w-[140px] py-2.5 pe-4 font-medium">{t("batch.colSatisfaction")}</th>
              <th className="py-2.5 pe-4 font-medium">{t("batch.colUrgency")}</th>
              <th className="py-2.5 pe-4 font-medium">{t("batch.colOutcome")}</th>
              <th className="py-2.5 pe-4 font-medium">{t("batch.colDuration")}</th>
              <th className="py-2.5 font-medium">{t("batch.colStatus")}</th>
            </tr>
          </thead>
          <tbody>
            {batch.calls.map((c) => (
              <tr
                key={c.id}
                onClick={() => router.push(`/calls/${c.id}`)}
                className="hover:bg-gray-alpha-50 cursor-pointer border-b border-gray-alpha-100 align-top"
              >
                <td className="max-w-[280px] py-3 pe-4">
                  <Link href={`/calls/${c.id}`} className="block truncate font-medium" onClick={(e) => e.stopPropagation()}>
                    {c.filename}
                  </Link>
                  {c.status === "failed" ? (
                    <p dir="auto" className="text-negative mt-0.5 line-clamp-2 text-start text-xs">{c.error}</p>
                  ) : (
                    c.summary && <p dir="auto" className="text-muted-foreground mt-0.5 line-clamp-1 text-start text-xs">{c.summary}</p>
                  )}
                </td>
                <td className="py-3 pe-4">{tl("purpose", c.purpose)}</td>
                <td className="py-3 pe-4">
                  <SentimentBadge value={c.sentiment} />
                </td>
                <td className="py-3 pe-4">
                  {c.satisfaction_score != null ? (
                    <div className="flex items-center gap-2 pt-1">
                      <Meter value={c.satisfaction_score} tone={scoreTone(c.satisfaction_score)} className="w-14" />
                      <span className="tabular text-xs">{c.satisfaction_score}</span>
                    </div>
                  ) : (
                    <span className="text-subtle">—</span>
                  )}
                </td>
                <td className="py-3 pe-4">{c.urgency ? <Pill tone={urgencyTone(c.urgency)}>{tl("enum", c.urgency)}</Pill> : <span className="text-subtle">—</span>}</td>
                <td className="py-3 pe-4">{c.resolution ? <Pill tone={resolutionTone(c.resolution)}>{tl("enum", c.resolution)}</Pill> : <span className="text-subtle">—</span>}</td>
                <td className="tabular text-muted-foreground py-3 pe-4">{duration(c.duration_sec)}</td>
                <td className="py-3">
                  <CallStatusPill status={c.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

const outlineBtn =
  "focus-ring inline-flex h-8 items-center gap-1.5 rounded-[10px] border border-gray-alpha-200 px-2.5 text-[13px] font-medium transition-colors duration-75 hover:bg-gray-alpha-50"

function InsightList({ title, items, icon }: { title: string; items?: string[]; icon?: React.ReactNode }) {
  if (!items?.length) return null
  return (
    <div>
      <p className="text-muted-foreground mb-2 flex items-center gap-1.5 text-xs font-medium">
        {icon}
        {title}
      </p>
      <ul className="flex flex-col gap-2">
        {items.map((t, i) => (
          <li key={i} className="flex gap-2 text-sm leading-relaxed">
            <span className="text-subtle tabular mt-px text-xs">{String(i + 1).padStart(2, "0")}</span>
            <span dir="auto" className="text-start">{t}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
