"use client"

import { format, parseISO } from "date-fns"
import { arDZ, enUS, fr as frDate } from "date-fns/locale"
import { ChartColumnBig, Download, X } from "lucide-react"
import { Suspense, useState } from "react"
import { Bar, CartesianGrid, ComposedChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import {
  EmptyState,
  PageHeader,
  scoreTone,
  Section,
  StatCard,
} from "@/components/spectral/bits"
import { RankedBars, StackedBar } from "@/components/spectral/charts"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { usePurposeLabel } from "@/lib/company"
import { useI18n } from "@/i18n/provider"
import { fetcher, type Analytics } from "@/lib/api"
import { num, pct } from "@/lib/format"
import { cn } from "@/lib/utils"

const INTENTS = ["complaint", "information_request", "service_request", "incident_report", "emergency", "follow_up", "other"]
const SENTIMENTS = ["positive", "neutral", "negative"]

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
  const { t, tl, duration, locale } = useI18n()
  useBreadcrumbs([{ label: t("nav.analytics") }])
  const purposeLabel = usePurposeLabel()
  const [range, setRange] = useState("all")
  const [intent, setIntent] = useState("all")
  const [sentiment, setSentiment] = useState("all")
  const [gran, setGran] = useState<"hour" | "day" | "week">("day")
  const filtered = intent !== "all" || sentiment !== "all"

  const qs = new URLSearchParams({ granularity: gran })
  if (range !== "all") qs.set("days", range)
  if (intent !== "all") qs.set("intent", intent)
  if (sentiment !== "all") qs.set("sentiment", sentiment)
  const { data, isLoading } = useSWR<Analytics>(`/api/analytics?${qs}`, fetcher, {
    keepPreviousData: true,
    refreshInterval: (d) => (d?.kpis.in_progress ? 4000 : 0),
  })

  const k = data?.kpis
  const keywords = data?.keywords.map((keyword) => ({
    ...keyword,
    label: (locale === "en" ? undefined : keyword.labels?.[locale]) ?? keyword.word,
  })) ?? []

  return (
    <div className="mx-auto w-full max-w-[1240px]">
      <PageHeader
        title={t("analytics.title")}
        description={t("analytics.description")}
        actions={
          <>
            {filtered && (
              <Button variant="ghost" size="sm" className="h-8 text-[13px]" onClick={() => (setIntent("all"), setSentiment("all"))}>
                <X className="size-3.5" />
                {t("analytics.clearFilters")}
              </Button>
            )}
            <Select value={intent} onValueChange={setIntent}>
              <SelectTrigger className={cn(selectCls, "w-[170px]", intent !== "all" && "border-foreground/40")}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">{t("analytics.allIntents")}</SelectItem>
                {INTENTS.map((v) => (
                  <SelectItem key={v} value={v}>
                    {tl("intent", v)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={sentiment} onValueChange={setSentiment}>
              <SelectTrigger className={cn(selectCls, "w-[150px]", sentiment !== "all" && "border-foreground/40")}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">{t("analytics.allSentiments")}</SelectItem>
                {SENTIMENTS.map((v) => (
                  <SelectItem key={v} value={v}>
                    {tl("enum", v)}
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
          </>
        }
      />

      {isLoading && !data ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-[104px] rounded-2xl" />
          ))}
        </div>
      ) : !k?.analyzed_calls ? (
        <EmptyState icon={<ChartColumnBig className="size-5" />} title={t("analytics.nothing")}>
          {filtered ? t("analytics.noMatch") : k?.in_progress ? t("analytics.stillProcessing", { n: k.in_progress }) : t("analytics.processHint")}
        </EmptyState>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <StatCard label={t("analytics.kCalls")} value={k.analyzed_calls} hint={t("analytics.kCallsHint", { n: k.failed_calls })} tone={k.failed_calls ? "warning" : undefined} />
            <StatCard label={t("analytics.kAudio")} value={duration(k.total_duration_sec)} hint={t("analytics.kAudioHint", { d: duration(k.avg_duration_sec) })} />
            <StatCard label={t("analytics.kComplaints")} value={pct(k.complaint_rate)} hint={t("analytics.kComplaintsHint")} />
            <StatCard label={t("analytics.kAgent")} value={num(k.avg_agent_score)} hint={t("analytics.kAgentHint")} tone={scoreTone(k.avg_agent_score)} />
            <StatCard label={t("analytics.kSentiment")} value={<span dir="ltr">{k.avg_sentiment != null ? (k.avg_sentiment > 0 ? "+" : "") + k.avg_sentiment.toFixed(2) : "—"}</span>} hint={t("analytics.kSentimentHint")} />
          </div>


          <Section
            title={t("analytics.volume")}
            description={t("analytics.volumeDesc")}
            actions={
              <div className="flex items-center gap-1.5">
                <ExportButton
                  name="volume"
                  rows={() => data!.timeseries.map((r) => ({ period: r.bucket, calls: r.calls, positive: r.positive, neutral: r.neutral, negative: r.negative, avg_agent_score: r.avg_agent_score }))}
                />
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
              </div>
            }
          >
            <TimeChart data={data!.timeseries} gran={gran} />
          </Section>

          <Section
            title={t("analytics.purposes")}
            description={t("analytics.purposesDesc")}
            actions={
              <ExportButton
                name="purposes"
                rows={() =>
                  data!.purposes.map((r) => ({
                    purpose: purposeLabel(r.key),
                    key: r.key,
                    calls: r.count,
                    share_pct: r.pct,
                    negative_pct: r.negative_rate,
                    avg_agent_score: r.avg_agent_score,
                    avg_duration_sec: r.avg_duration_sec,
                  }))
                }
              />
            }
          >
            <PurposeTable rows={data!.purposes} />
          </Section>

          <div className="grid gap-4 lg:grid-cols-2">
            <Section
              title={t("analytics.sentSat")}
              actions={
                <ExportButton
                  name="sentiment"
                  rows={() => [
                    ...data!.sentiment.map((r) => ({ metric: "sentiment", value: tl("enum", r.key), key: r.key, calls: r.count, share_pct: r.pct })),
                    ...data!.trajectory.map((r) => ({ metric: "mood_over_call", value: tl("enum", r.key), key: r.key, calls: r.count, share_pct: null })),
                  ]}
                />
              }
            >
              <StackedBar items={data!.sentiment} order={["positive", "neutral", "negative"]} />
              <p className="text-muted-foreground mt-5 mb-2 text-xs font-medium">{t("analytics.mood")}</p>
              <RankedBars items={data!.trajectory.map((t) => ({ ...t, pct: null }))} colorFor={(key) => (key === "improved" ? "bg-positive" : key === "worsened" ? "bg-negative" : "bg-subtle")} />
            </Section>
            <Section
              title={t("analytics.intentOutcome")}
              actions={<ExportButton name="intent" rows={() => data!.intent.map((r) => ({ intent: tl("intent", r.key), key: r.key, calls: r.count, share_pct: r.pct }))} />}
            >
              <RankedBars items={data!.intent} group="intent" />
            </Section>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Section
              title={t("analytics.risks")}
              description={t("analytics.risksDesc")}
              actions={<ExportButton name="risk-flags" rows={() => data!.risk_flags.map((r) => ({ risk: tl("risk", r.key), key: r.key, calls: r.count }))} />}
            >
              {data!.risk_flags.length ? (
                <RankedBars items={data!.risk_flags.map((r) => ({ ...r, pct: null }))} group="risk" colorFor={() => "bg-negative"} />
              ) : (
                <p className="text-muted-foreground text-sm">{t("analytics.noRisks")}</p>
              )}
            </Section>
            <Section title={t("analytics.keywords")} actions={<ExportButton name="keywords" rows={() => keywords.map((r) => ({ keyword: r.label, mentions: r.count }))} />}>
              <div className="flex flex-wrap gap-1.5">
                {keywords.map((kw, i) => (
                  <span
                    key={kw.word}
                    className={cn("bg-gray-alpha-100 inline-flex items-center gap-1 rounded-md px-2 py-1", i < 5 ? "text-sm font-medium" : "text-xs")}
                  >
                    <bdi>{kw.label}</bdi>
                    <span className="text-subtle tabular">{kw.count}</span>
                  </span>
                ))}
              </div>
            </Section>
          </div>
        </div>
      )}
    </div>
  )
}

type Row = Record<string, string | number | null | undefined>

function ExportButton({ name, rows }: { name: string; rows: () => Row[] }) {
  const { t } = useI18n()
  return (
    <Button
      variant="ghost"
      size="sm"
      className="text-muted-foreground h-7 gap-1.5 px-2 text-xs"
      title={t("analytics.exportSection")}
      onClick={() => downloadCsv(`spectral-${name}-${new Date().toISOString().slice(0, 10)}.csv`, rows())}
    >
      <Download className="size-3.5" />
      CSV
    </Button>
  )
}

function downloadCsv(filename: string, rows: Row[]) {
  const cols = Object.keys(rows[0] ?? {})
  const cell = (v: Row[string]) => {
    let s = v == null ? "" : String(v)
    // Text from calls must not run as a spreadsheet formula.
    if (typeof v === "string" && /^[=+\-@\t\r]/.test(s)) s = "'" + s
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => cell(r[c])).join(","))].join("\n")
  // BOM so Excel opens Arabic labels correctly.
  const url = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }))
  const a = document.createElement("a")
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

const toneText = { positive: "text-positive", warning: "text-warning", negative: "text-negative", neutral: "" } as Record<string, string>

const selectCls = "h-8! rounded-[10px] border border-gray-alpha-200 text-[13px] shadow-none hover:bg-gray-alpha-50"

const DATE_LOCALES = { en: enUS, fr: frDate, ar: arDZ }

function TimeChart({ data, gran }: { data: Analytics["timeseries"]; gran: string }) {
  const { tl, locale, dir } = useI18n()
  const fmt = (b: string) => format(parseISO(b), gran === "hour" ? "d MMM HH:mm" : "d MMM", { locale: DATE_LOCALES[locale] })
  return (
    <div className="h-[260px]">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 4, left: -16, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--gray-alpha-100)" />
          <XAxis dataKey="bucket" reversed={dir === "rtl"} tickFormatter={fmt} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} tickLine={false} axisLine={false} minTickGap={24} />
          <YAxis yAxisId="c" orientation={dir === "rtl" ? "right" : "left"} allowDecimals={false} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} tickLine={false} axisLine={false} />
          <Tooltip
            cursor={{ fill: "var(--gray-alpha-50)" }}
            labelFormatter={(l) => fmt(String(l))}
            contentStyle={{ background: "var(--popover)", border: "1px solid var(--border)", borderRadius: 10, fontSize: 12 }}
          />
          <Bar yAxisId="c" dataKey="positive" name={tl("enum", "positive")} stackId="s" fill="var(--positive)" maxBarSize={36} />
          <Bar yAxisId="c" dataKey="neutral" name={tl("enum", "neutral")} stackId="s" fill="var(--chart-4)" maxBarSize={36} />
          <Bar yAxisId="c" dataKey="negative" name={tl("enum", "negative")} stackId="s" fill="var(--negative)" radius={[4, 4, 0, 0]} maxBarSize={36} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

function PurposeTable({ rows }: { rows: Analytics["purposes"] }) {
  const { t, duration } = useI18n()
  const purposeLabel = usePurposeLabel()
  const max = Math.max(1, ...rows.map((r) => r.count))
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-sm">
        <thead>
          <tr className="text-muted-foreground border-b border-gray-alpha-100 text-start text-xs">
            <th className="py-2 pe-4 font-medium">{t("analytics.colPurpose")}</th>
            <th className="w-[30%] py-2 pe-4 font-medium">{t("analytics.colCalls")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colNegative")}</th>
            <th className="py-2 pe-4 font-medium">{t("analytics.colAgent")}</th>
            <th className="py-2 font-medium">{t("analytics.colAvgDuration")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="border-b border-gray-alpha-100 last:border-0">
              <td className="py-2.5 pe-4 font-medium">{purposeLabel(r.key)}</td>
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
              <td className="tabular py-2.5 pe-4">{pct(r.negative_rate)}</td>
              <td className={cn("tabular py-2.5 pe-4", toneText[scoreTone(r.avg_agent_score)])}>{num(r.avg_agent_score)}</td>
              <td className="tabular text-muted-foreground py-2.5">{duration(r.avg_duration_sec)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
