"use client"

import { format, parseISO } from "date-fns"
import { arDZ, enUS, fr as frDate } from "date-fns/locale"
import { ChartColumnBig, Download } from "lucide-react"
import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { Suspense, useState } from "react"
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import {
  EmptyState,
  Meter,
  PageHeader,
  Pill,
  scoreTone,
  Section,
  SentimentBadge,
  StatCard,
  urgencyTone,
} from "@/components/spectral/bits"
import { RankedBars, StackedBar } from "@/components/spectral/charts"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useI18n } from "@/i18n/provider"
import { fetcher, type Analytics, type BatchSummary } from "@/lib/api"
import { num, pct } from "@/lib/format"
import { cn } from "@/lib/utils"

const RANGES = [
  { v: "7", l: "analytics.last7" },
  { v: "30", l: "analytics.last30" },
  { v: "90", l: "analytics.last90" },
  { v: "all", l: "analytics.allTime" },
]

export default function AnalyticsPage() {
  return (
    <Suspense>
      <AnalyticsView />
    </Suspense>
  )
}

function AnalyticsView() {
  const { t, tl, duration, dict } = useI18n()
  useBreadcrumbs([{ label: t("nav.analytics") }])
  const params = useSearchParams()
  const router = useRouter()
  const batch = params.get("batch") ?? "all"
  const [range, setRange] = useState("all")
  const [gran, setGran] = useState<"hour" | "day" | "week">("day")

  const qs = new URLSearchParams({ granularity: gran })
  if (range !== "all") qs.set("days", range)
  if (batch !== "all") qs.set("batch_id", batch)
  const { data, isLoading } = useSWR<Analytics>(`/api/analytics?${qs}`, fetcher, {
    keepPreviousData: true,
    refreshInterval: (d) => (d?.kpis.in_progress ? 4000 : 0),
  })
  const { data: batches } = useSWR<BatchSummary[]>("/api/batches", fetcher)

  const setBatch = (v: string) => router.replace(v === "all" ? "/analytics" : `/analytics?batch=${v}`)
  const k = data?.kpis

  return (
    <div className="mx-auto w-full max-w-[1240px]">
      <PageHeader
        title={t("analytics.title")}
        description={t("analytics.description")}
        actions={
          <>
            <Select value={batch} onValueChange={setBatch}>
              <SelectTrigger className={selectCls + " w-[200px]"}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">{t("analytics.allBatches")}</SelectItem>
                {batches?.map((b) => (
                  <SelectItem key={b.id} value={b.id}>
                    {b.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={range} onValueChange={setRange}>
              <SelectTrigger className={selectCls + " w-[140px]"}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {RANGES.map((r) => (
                  <SelectItem key={r.v} value={r.v}>
                    {t(r.l)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {batch !== "all" && (
              <a href={`/api/batches/${batch}/export?format=csv`} className={selectCls + " inline-flex items-center gap-1.5 px-2.5 font-medium"}>
                <Download className="size-4" />
                CSV
              </a>
            )}
          </>
        }
      />

      {isLoading && !data ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
          {Array.from({ length: 12 }).map((_, i) => (
            <Skeleton key={i} className="h-[104px] rounded-2xl" />
          ))}
        </div>
      ) : !k?.analyzed_calls ? (
        <EmptyState icon={<ChartColumnBig className="size-5" />} title={t("analytics.nothing")}>
          {k?.in_progress ? t("analytics.stillProcessing", { n: k.in_progress }) : t("analytics.processHint")}
        </EmptyState>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
            <StatCard label={t("analytics.kCalls")} value={k.analyzed_calls} hint={t("analytics.kCallsHint", { n: k.total_batches }) + (k.failed_calls ? t("analytics.kFailedHint", { n: k.failed_calls }) : "")} />
            <StatCard label={t("analytics.kAudio")} value={duration(k.total_duration_sec)} hint={t("analytics.kAudioHint", { d: duration(k.avg_duration_sec) })} />
            <StatCard label={t("analytics.kSat")} value={num(k.avg_satisfaction)} hint={t("analytics.kSatHint")} tone={scoreTone(k.avg_satisfaction)} />
            <StatCard label={t("analytics.kSatisfied")} value={pct(k.satisfaction_rate)} hint={t("analytics.kSatisfiedHint", { p: pct(k.negative_rate) })} />
            <StatCard label={t("analytics.kFcr")} value={pct(k.resolution_rate)} hint={t("analytics.kFcrHint", { p: pct(k.escalation_rate) })} />
            <StatCard label={t("analytics.kCritical")} value={k.critical_calls} hint={t("analytics.kCriticalHint")} tone={k.critical_calls ? "negative" : undefined} />
            <StatCard label={t("analytics.kAgent")} value={num(k.avg_agent_score)} hint={t("analytics.kAgentHint")} tone={scoreTone(k.avg_agent_score)} />
            <StatCard label={t("analytics.kSentiment")} value={<span dir="ltr">{k.avg_sentiment != null ? (k.avg_sentiment > 0 ? "+" : "") + k.avg_sentiment.toFixed(2) : "—"}</span>} hint={t("analytics.kSentimentHint")} />
            <StatCard label={t("analytics.kCodeSwitch")} value={pct(k.code_switching_rate)} hint={t("analytics.kCodeSwitchHint")} />
            <StatCard label={t("analytics.kStt")} value={k.avg_stt_confidence != null ? pct(k.avg_stt_confidence * 100) : "—"} hint={t("analytics.kSttHint")} />
            <StatCard label={t("analytics.kTime")} value={k.avg_processing_ms ? `${(k.avg_processing_ms / 1000).toFixed(1)}${dict.units.s}` : "—"} hint={t("analytics.kTimeHint")} />
            <StatCard label={t("analytics.kProgress")} value={k.in_progress} hint={t("analytics.kProgressHint")} />
          </div>

          <Section
            title={t("analytics.volume")}
            description={t("analytics.volumeDesc")}
            actions={
              <div className="bg-gray-alpha-100 flex rounded-lg p-0.5">
                {(["hour", "day", "week"] as const).map((g) => (
                  <button
                    key={g}
                    onClick={() => setGran(g)}
                    className={cn("h-7 rounded-md px-2.5 text-xs font-medium", gran === g ? "bg-background shadow-xs" : "text-muted-foreground")}
                  >
                    {t(`analytics.${g}`)}
                  </button>
                ))}
              </div>
            }
          >
            <TimeChart data={data!.timeseries} gran={gran} />
          </Section>

          <Section title={t("analytics.purposes")} description={t("analytics.purposesDesc")}>
            <PurposeTable rows={data!.purposes} />
          </Section>

          <div className="grid gap-4 lg:grid-cols-3">
            <Section title={t("analytics.sentSat")}>
              <StackedBar items={data!.sentiment} order={["positive", "neutral", "negative"]} />
              <div className="mt-5">
                <StackedBar items={data!.satisfaction} order={["satisfied", "neutral", "unsatisfied"]} />
              </div>
              <p className="text-muted-foreground mt-5 mb-2 text-xs font-medium">{t("analytics.satDist")}</p>
              <Histogram data={data!.satisfaction_histogram} />
            </Section>
            <Section title={t("analytics.urgencyOutcome")}>
              <StackedBar items={data!.urgency} order={["low", "medium", "high", "critical"]} />
              <div className="mt-5">
                <StackedBar items={data!.resolution} order={["resolved", "follow_up", "unresolved", "escalated"]} />
              </div>
              <p className="text-muted-foreground mt-5 mb-2 text-xs font-medium">{t("analytics.mood")}</p>
              <RankedBars items={data!.trajectory.map((t) => ({ ...t, pct: null }))} colorFor={(key) => (key === "improved" ? "bg-positive" : key === "worsened" ? "bg-negative" : "bg-subtle")} />
            </Section>
            <Section title={t("analytics.languages")}>
              <RankedBars items={data!.language} group="language" />
              <p className="text-muted-foreground mt-5 mb-2 text-xs font-medium">{t("analytics.speechShare")}</p>
              <StackedBar
                items={Object.entries(data!.language_share)
                  .filter(([, v]) => v)
                  .map(([key, v]) => ({ key, count: Math.round(Number(v) * 100) }))}
                group="language"
              />
              <p className="text-muted-foreground mt-5 mb-2 text-xs font-medium">{t("analytics.csIntensity")}</p>
              <RankedBars items={data!.code_switching.map((t) => ({ ...t, pct: null }))} />
            </Section>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Section title={t("analytics.emotions")} description={t("analytics.emotionsDesc")}>
              <ul className="flex flex-col gap-2.5">
                {Object.entries(data!.emotions).map(([e, v]) => (
                  <li key={e} className="grid grid-cols-[90px_1fr_32px] items-center gap-3 text-sm">
                    <span>{tl("enum", e)}</span>
                    <Meter value={(v ?? 0) * 100} tone={e === "anger" || e === "frustration" ? "negative" : e === "anxiety" ? "warning" : e === "satisfaction" ? "positive" : "neutral"} />
                    <span className="tabular text-muted-foreground text-end text-xs">{Math.round((v ?? 0) * 100)}</span>
                  </li>
                ))}
              </ul>
            </Section>
            <Section title={t("analytics.risks")} description={t("analytics.risksDesc")}>
              {data!.risk_flags.length ? (
                <RankedBars items={data!.risk_flags.map((r) => ({ ...r, pct: null }))} group="risk" colorFor={() => "bg-negative"} />
              ) : (
                <p className="text-muted-foreground text-sm">{t("analytics.noRisks")}</p>
              )}
            </Section>
            <Section title={t("analytics.keywords")}>
              <div className="flex flex-wrap gap-1.5">
                {data!.keywords.map((kw, i) => (
                  <span
                    key={kw.word}
                    className={cn("bg-gray-alpha-100 inline-flex items-center gap-1 rounded-md px-2 py-1", i < 5 ? "text-sm font-medium" : "text-xs")}
                  >
                    {kw.word}
                    <span className="text-subtle tabular">{kw.count}</span>
                  </span>
                ))}
              </div>
            </Section>
          </div>

          <Section title={t("analytics.activity")} description={t("analytics.activityDesc")}>
            <Heatmap cells={data!.heatmap} />
          </Section>

          {batch === "all" && data!.batches.length > 0 && (
            <Section title={t("analytics.comparison")}>
              <BatchTable rows={data!.batches} />
            </Section>
          )}

          {data!.attention.length > 0 && (
            <Section title={t("analytics.attention")} description={t("analytics.attentionDesc")}>
              <ul className="flex flex-col">
                {data!.attention.map((c) => (
                  <li key={c.id} className="border-b border-gray-alpha-100 last:border-0">
                    <Link href={`/calls/${c.id}`} className="hover:bg-gray-alpha-50 -mx-2 flex items-start gap-4 rounded-lg px-2 py-3">
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium">{c.filename}</p>
                        <p dir="auto" className="text-muted-foreground mt-0.5 line-clamp-1 text-start text-xs">{c.summary}</p>
                      </div>
                      <span className="text-muted-foreground hidden text-xs md:block">{tl("purpose", c.purpose)}</span>
                      <SentimentBadge value={c.sentiment} />
                      {c.urgency && <Pill tone={urgencyTone(c.urgency)}>{tl("enum", c.urgency)}</Pill>}
                    </Link>
                  </li>
                ))}
              </ul>
            </Section>
          )}
        </div>
      )}
    </div>
  )
}

const selectCls = "h-8! rounded-[10px] border border-gray-alpha-200 text-[13px] shadow-none hover:bg-gray-alpha-50"

const DATE_LOCALES = { en: enUS, fr: frDate, ar: arDZ }

function TimeChart({ data, gran }: { data: Analytics["timeseries"]; gran: string }) {
  const { t, tl, locale, dir } = useI18n()
  const fmt = (b: string) => format(parseISO(b), gran === "hour" ? "d MMM HH:mm" : "d MMM", { locale: DATE_LOCALES[locale] })
  return (
    <div className="h-[260px]">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 4, left: -16, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--gray-alpha-100)" />
          <XAxis dataKey="bucket" reversed={dir === "rtl"} tickFormatter={fmt} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} tickLine={false} axisLine={false} minTickGap={24} />
          <YAxis yAxisId="c" orientation={dir === "rtl" ? "right" : "left"} allowDecimals={false} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} tickLine={false} axisLine={false} />
          <YAxis yAxisId="s" orientation={dir === "rtl" ? "left" : "right"} domain={[0, 100]} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} tickLine={false} axisLine={false} />
          <Tooltip
            cursor={{ fill: "var(--gray-alpha-50)" }}
            labelFormatter={(l) => fmt(String(l))}
            contentStyle={{ background: "var(--popover)", border: "1px solid var(--border)", borderRadius: 10, fontSize: 12 }}
          />
          <Bar yAxisId="c" dataKey="positive" name={tl("enum", "positive")} stackId="s" fill="var(--positive)" maxBarSize={36} />
          <Bar yAxisId="c" dataKey="neutral" name={tl("enum", "neutral")} stackId="s" fill="var(--chart-4)" maxBarSize={36} />
          <Bar yAxisId="c" dataKey="negative" name={tl("enum", "negative")} stackId="s" fill="var(--negative)" radius={[4, 4, 0, 0]} maxBarSize={36} />
          <Line yAxisId="s" type="monotone" dataKey="avg_satisfaction" name={t("analytics.avgSat")} stroke="var(--foreground)" strokeWidth={2} dot={{ r: 2.5 }} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

function Histogram({ data }: { data: Analytics["satisfaction_histogram"] }) {
  const max = Math.max(1, ...data.map((d) => d.count))
  return (
    <div>
      <div className="flex h-20 items-end gap-1">
        {data.map((d, i) => (
          <div
            key={d.range}
            title={`${d.range}: ${d.count}`}
            className={cn("flex-1 rounded-t-sm", i < 4 ? "bg-negative" : i < 7 ? "bg-warning" : "bg-positive", !d.count && "opacity-15")}
            style={{ height: `${Math.max(4, (d.count / max) * 100)}%` }}
          />
        ))}
      </div>
      <div className="text-subtle mt-1 flex justify-between text-[10px]">
        <span>0</span>
        <span>50</span>
        <span>100</span>
      </div>
    </div>
  )
}

function PurposeTable({ rows }: { rows: Analytics["purposes"] }) {
  const { t, tl, duration } = useI18n()
  const max = Math.max(1, ...rows.map((r) => r.count))
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-sm">
        <thead>
          <tr className="text-muted-foreground border-b border-gray-alpha-100 text-start text-xs">
            <th className="py-2 pe-4 font-medium">{t("analytics.colPurpose")}</th>
            <th className="w-[30%] py-2 pe-4 font-medium">{t("analytics.colCalls")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colAvgSat")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colNegative")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colResolved")}</th>
            <th className="py-2 font-medium">{t("analytics.colAvgDuration")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="border-b border-gray-alpha-100 last:border-0">
              <td className="py-2.5 pe-4 font-medium">{tl("purpose", r.key)}</td>
              <td className="py-2.5 pe-4">
                <div className="flex items-center gap-2">
                  <div className="bg-gray-alpha-100 h-2 flex-1 overflow-hidden rounded-full">
                    <div className="bg-foreground h-full rounded-full" style={{ width: `${(r.count / max) * 100}%` }} />
                  </div>
                  <span className="tabular w-14 text-end text-xs">
                    {r.count} <span className="text-subtle">· {Math.round(r.pct ?? 0)}%</span>
                  </span>
                </div>
              </td>
              <td className="py-2.5 pe-4">
                <span className={cn("tabular", scoreTone(r.avg_satisfaction) === "negative" && "text-negative", scoreTone(r.avg_satisfaction) === "positive" && "text-positive")}>
                  {num(r.avg_satisfaction)}
                </span>
              </td>
              <td className="tabular py-2.5 pe-4">{pct(r.negative_rate)}</td>
              <td className="tabular py-2.5 pe-4">{pct(r.resolution_rate)}</td>
              <td className="tabular text-muted-foreground py-2.5">{duration(r.avg_duration_sec)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Heatmap({ cells }: { cells: Analytics["heatmap"] }) {
  const { t, dict } = useI18n()
  const DAYS = dict.analytics.days
  const max = Math.max(1, ...cells.map((c) => c.count))
  const get = (d: number, h: number) => cells.find((c) => c.weekday === d && c.hour === h)?.count ?? 0
  return (
    <div className="overflow-x-auto">
      <div className="min-w-[640px]">
        {DAYS.map((d, di) => (
          <div key={d} className="mb-1 flex items-center gap-1">
            <span className="text-muted-foreground w-16 shrink-0 truncate text-xs">{d}</span>
            {Array.from({ length: 24 }).map((_, h) => {
              const v = get(di, h)
              return (
                <div
                  key={h}
                  title={t("analytics.callsAt", { day: d, h, n: v })}
                  className="bg-foreground h-5 flex-1 rounded-[3px]"
                  style={{ opacity: v ? 0.12 + (v / max) * 0.88 : 0.04 }}
                />
              )
            })}
          </div>
        ))}
        <div className="text-subtle ms-[68px] flex justify-between text-[10px]">
          <span>00h</span>
          <span>06h</span>
          <span>12h</span>
          <span>18h</span>
          <span>23h</span>
        </div>
      </div>
    </div>
  )
}

function BatchTable({ rows }: { rows: Analytics["batches"] }) {
  const { t, tl, ago } = useI18n()
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[820px] text-sm">
        <thead>
          <tr className="text-muted-foreground border-b border-gray-alpha-100 text-start text-xs">
            <th className="py-2 pe-4 font-medium">{t("analytics.colBatch")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colCalls")}</th>
            <th className="w-[150px] py-2 pe-4 font-medium">{t("batch.colSatisfaction")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colNegative")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colResolved")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colAgent")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colTopPurpose")}</th>
            <th className="py-2 font-medium">{t("analytics.colCreated")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((b) => (
            <tr key={b.id} className="border-b border-gray-alpha-100 last:border-0">
              <td className="py-2.5 pe-4">
                <Link href={`/analytics?batch=${b.id}`} className="font-medium hover:underline">
                  {b.name}
                </Link>
              </td>
              <td className="tabular py-2.5 pe-4">
                {b.analyzed}/{b.calls}
                {b.critical > 0 && <span className="text-negative ms-1.5 text-xs">{t("analytics.criticalN", { n: b.critical })}</span>}
              </td>
              <td className="py-2.5 pe-4">
                <div className="flex items-center gap-2">
                  <Meter value={b.avg_satisfaction} tone={scoreTone(b.avg_satisfaction)} className="w-16" />
                  <span className="tabular text-xs">{num(b.avg_satisfaction)}</span>
                </div>
              </td>
              <td className="tabular py-2.5 pe-4">{pct(b.negative_rate)}</td>
              <td className="tabular py-2.5 pe-4">{pct(b.resolution_rate)}</td>
              <td className="tabular py-2.5 pe-4">{num(b.avg_agent_score)}</td>
              <td className="py-2.5 pe-4">{tl("purpose", b.top_purpose)}</td>
              <td className="text-muted-foreground py-2.5 whitespace-nowrap">{ago(b.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
