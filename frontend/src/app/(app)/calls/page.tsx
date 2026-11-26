"use client"

import { Phone, Search } from "lucide-react"
import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { Suspense, useEffect, useState } from "react"
import useSWR from "swr"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import {
  CallStatusPill,
  EmptyState,
  Meter,
  PageHeader,
  Pill,
  resolutionTone,
  scoreTone,
  SentimentBadge,
  urgencyTone,
} from "@/components/spectral/bits"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import en from "@/i18n/en"
import { useI18n, type EnumGroup } from "@/i18n/provider"
import { fetcher, type CallRow } from "@/lib/api"

const ALL = "all"

export default function CallsPage() {
  return (
    <Suspense>
      <KeyedCalls />
    </Suspense>
  )
}

/** Remount when the header search pushes a new ?q= so the input picks it up. */
function KeyedCalls() {
  const initial = useSearchParams().get("q") ?? ""
  return <Calls key={initial} initialQuery={initial} />
}

function Calls({ initialQuery }: { initialQuery: string }) {
  const { t, tl, ago, duration } = useI18n()
  useBreadcrumbs([{ label: t("nav.calls") }])
  const router = useRouter()
  const [q, setQ] = useState(initialQuery)
  const [debounced, setDebounced] = useState(q)
  const [sentiment, setSentiment] = useState(ALL)
  const [purpose, setPurpose] = useState(ALL)
  const [urgency, setUrgency] = useState(ALL)

  useEffect(() => {
    const t = setTimeout(() => setDebounced(q), 250)
    return () => clearTimeout(t)
  }, [q])

  const qs = new URLSearchParams()
  if (debounced.trim()) qs.set("q", debounced.trim())
  if (sentiment !== ALL) qs.set("sentiment", sentiment)
  if (purpose !== ALL) qs.set("purpose", purpose)
  if (urgency !== ALL) qs.set("urgency", urgency)
  const { data, isLoading } = useSWR<CallRow[]>(`/api/calls?${qs}`, fetcher, { keepPreviousData: true })

  return (
    <div className="mx-auto w-full max-w-[1130px]">
      <PageHeader title={t("callsPage.title")} description={t("callsPage.description")} />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[240px] flex-1">
          <Search className="text-subtle pointer-events-none absolute top-1/2 start-3 size-4 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t("callsPage.search")}
            className="placeholder:text-subtle focus-visible:border-foreground h-10 w-full rounded-[10px] border border-gray-alpha-200 bg-transparent pe-3 ps-8 text-sm outline-none"
          />
        </div>
        <Filter value={sentiment} onChange={setSentiment} placeholder={t("callsPage.sentiment")} options={["positive", "neutral", "negative"]} />
        <Filter value={purpose} onChange={setPurpose} placeholder={t("callsPage.purpose")} options={Object.keys(en.purpose)} group="purpose" />
        <Filter value={urgency} onChange={setUrgency} placeholder={t("callsPage.urgency")} options={["low", "medium", "high", "critical"]} />
      </div>

      {isLoading && !data ? (
        <div className="space-y-2 pt-2">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-12 rounded-lg" />
          ))}
        </div>
      ) : !data?.length ? (
        <EmptyState icon={<Phone className="size-5" />} title={t("callsPage.noneFound")}>
          {qs.toString() ? t("callsPage.tryFilters") : t("callsPage.uploadToStart")}
        </EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[960px] text-sm">
            <thead>
              <tr className="text-muted-foreground border-b border-gray-alpha-100 text-start">
                <th className="py-2.5 pe-4 font-medium">{t("callsPage.colCall")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("batch.colPurpose")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("callsPage.colLanguage")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("batch.colSentiment")}</th>
                <th className="w-[130px] py-2.5 pe-4 font-medium">{t("batch.colSatisfaction")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("batch.colUrgency")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("batch.colOutcome")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("callsPage.colCreated")}</th>
              </tr>
            </thead>
            <tbody>
              {data.map((c) => (
                <tr key={c.id} onClick={() => router.push(`/calls/${c.id}`)} className="hover:bg-gray-alpha-50 cursor-pointer border-b border-gray-alpha-100 align-top">
                  <td className="max-w-[300px] py-3 pe-4">
                    <Link href={`/calls/${c.id}`} onClick={(e) => e.stopPropagation()} className="block truncate font-medium">
                      {c.filename}
                    </Link>
                    <p className="text-muted-foreground mt-0.5 truncate text-xs">
                      {c.batches?.name} · {duration(c.duration_sec)}
                    </p>
                  </td>
                  <td className="py-3 pe-4">{c.status === "done" ? tl("purpose", c.purpose) : <CallStatusPill status={c.status} />}</td>
                  <td className="text-muted-foreground py-3 pe-4">{tl("language", c.dominant_language)}</td>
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
                  <td className="text-muted-foreground py-3 pe-4 whitespace-nowrap">{ago(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function Filter({
  value,
  onChange,
  placeholder,
  options,
  group = "enum",
}: {
  value: string
  onChange: (v: string) => void
  placeholder: string
  options: string[]
  group?: EnumGroup
}) {
  const { t, tl } = useI18n()
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger className="h-10! min-w-[140px] rounded-[10px] border-gray-alpha-200 text-sm shadow-none">
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>
          {t("callsPage.all")} · {placeholder}
        </SelectItem>
        {options.map((o) => (
          <SelectItem key={o} value={o}>
            {tl(group, o)}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
