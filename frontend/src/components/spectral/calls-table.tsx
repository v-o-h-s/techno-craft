"use client"

import { MoreHorizontal, Phone } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { Fragment } from "react"
import { toast } from "sonner"
import useSWR, { useSWRConfig } from "swr"

import {
  CallStatusPill,
  EmptyState,
  Highlight,
  SpeakerTag,
  Pill,
  SentimentBadge,
  intentTone,
} from "@/components/spectral/bits"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Skeleton } from "@/components/ui/skeleton"
import { usePurposeLabel } from "@/lib/company"
import { useI18n } from "@/i18n/provider"
import { api, fetcher, type CallRow, type TranscriptMatch } from "@/lib/api"
import { clock } from "@/lib/format"
import { cn } from "@/lib/utils"

const WORKING = ["queued", "transcribing", "analyzing"]

/** Every SWR key that lists calls, so uploads and deletes refresh all of them. */
export const isCallsKey = (key: unknown) => typeof key === "string" && key.startsWith("/api/calls?")

export function CallsTable({ query, empty }: { query: string; empty?: React.ReactNode }) {
  const { t, tl, ago, duration, locale } = useI18n()
  const purposeLabel = usePurposeLabel()
  const router = useRouter()
  const { mutate } = useSWRConfig()
  const term = new URLSearchParams(query).get("q")
  const { data, isLoading } = useSWR<CallRow[]>(`/api/calls?${query}`, fetcher, {
    keepPreviousData: true,
    refreshInterval: (d) => (d?.some((c) => WORKING.includes(c.status)) ? 2500 : 0),
  })

  async function remove(c: CallRow) {
    if (!confirm(t("callsPage.confirmDelete", { name: c.filename }))) return
    try {
      await api(`/api/calls/${c.id}`, { method: "DELETE" })
      toast.success(t("callsPage.deleted"))
      mutate(isCallsKey)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  if (isLoading && !data)
    return (
      <div className="space-y-2 pt-2">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-12 rounded-lg" />
        ))}
      </div>
    )
  if (!data?.length) return <EmptyState icon={<Phone className="size-5" />} title={t("callsPage.noneFound")}>{empty}</EmptyState>

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[760px] text-sm">
        <thead>
          <tr className="text-muted-foreground border-b border-gray-alpha-100">
            <th className="py-2.5 pe-4 font-medium">{t("callsPage.colCall")}</th>
            <th className="py-2.5 pe-4 font-medium">{t("callsPage.colPurpose")}</th>
            <th className="py-2.5 pe-4 font-medium">{t("callsPage.colDuration")}</th>
            <th className="py-2.5 pe-4 font-medium">{t("callsPage.colSentiment")}</th>
            <th className="py-2.5 pe-4 font-medium">{t("callsPage.colIntent")}</th>
            <th className="py-2.5 pe-4 font-medium">{t("callsPage.colCreated")}</th>
            <th className="w-8" />
          </tr>
        </thead>
        <tbody>
          {data.map((c) => {
            const localizedSummary = locale === "fr" ? c.summary_fr : locale === "ar" ? c.summary_ar : null
            const summary = localizedSummary ?? c.summary
            return (
            <Fragment key={c.id}>
            <tr
              onClick={() => router.push(`/calls/${c.id}`)}
              className={cn("hover:bg-gray-alpha-50 cursor-pointer align-top", !c.matches?.length && "border-b border-gray-alpha-100")}
            >
              <td className="max-w-[300px] py-3 pe-4">
                <div className="flex items-center gap-1.5">
                  <Link href={`/calls/${c.id}`} onClick={(e) => e.stopPropagation()} dir="auto" className="block min-w-0 truncate text-start font-medium">
                    {c.external_id ?? c.filename}
                  </Link>
                  {c.source === "api" && <Pill className="shrink-0">API</Pill>}
                </div>
                {c.status === "failed" ? (
                  <p dir="auto" className="text-negative mt-0.5 line-clamp-2 text-start text-xs">{c.error}</p>
                ) : summary ? (
                  <p dir="auto" lang={localizedSummary ? locale : "en"} className="text-muted-foreground mt-0.5 line-clamp-1 text-start text-xs">{summary}</p>
                ) : null}
              </td>
              <td className="py-3 pe-4">{c.status === "done" ? purposeLabel(c.purpose) : <CallStatusPill status={c.status} />}</td>
              <td className="text-muted-foreground tabular py-3 pe-4 whitespace-nowrap">{duration(c.duration_sec)}</td>
              <td className="py-3 pe-4">
                <SentimentBadge value={c.sentiment} />
              </td>
              <td className="py-3 pe-4">
                {c.intent ? <Pill tone={intentTone(c.intent)}>{tl("intent", c.intent)}</Pill> : <span className="text-subtle">—</span>}
              </td>
              <td className="text-muted-foreground py-3 pe-4 whitespace-nowrap">{ago(c.created_at)}</td>
              <td className="py-3" onClick={(e) => e.stopPropagation()}>
                <DropdownMenu>
                  <DropdownMenuTrigger
                    aria-label={t("callsPage.actions")}
                    className="text-muted-foreground hover:bg-gray-alpha-100 focus-ring grid size-7 place-items-center rounded-md"
                  >
                    <MoreHorizontal className="size-4" />
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem asChild>
                      <Link href={`/calls/${c.id}`}>{t("callsPage.open")}</Link>
                    </DropdownMenuItem>
                    <DropdownMenuItem asChild>
                      <a href={`/api/calls/${c.id}/export?format=txt`}>{t("call.exportTxt")}</a>
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem variant="destructive" onClick={() => remove(c)}>
                      {t("callsPage.delete")}
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </td>
            </tr>
            {!!c.matches?.length && (
              <tr className="border-b border-gray-alpha-100">
                <td colSpan={7} className="pb-3">
                  <TranscriptMatches callId={c.id} matches={c.matches} total={c.match_count ?? c.matches.length} term={term} />
                </td>
              </tr>
            )}
            </Fragment>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/** Cuts long lines so the match sits near the start of the snippet. */
function around(text: string, q: string) {
  const at = q ? text.toLowerCase().indexOf(q) : -1
  if (at < 40) return text
  const from = text.lastIndexOf(" ", at - 30)
  return "… " + text.slice(from > 0 ? from + 1 : at - 30)
}

function TranscriptMatches({ callId, matches, total, term }: { callId: string; matches: TranscriptMatch[]; total: number; term: string | null }) {
  const { t } = useI18n()
  const q = term?.toLowerCase() ?? ""
  return (
    <ul className="border-match ms-1 flex flex-col gap-0.5 border-s-2 ps-3">
      {matches.map((m) => {
        // A match found only in the English translation shows that translation.
        const inTranslation = !!q && !m.text.toLowerCase().includes(q) && !!m.translation_en
        return (
          <li key={m.idx}>
            <Link
              href={`/calls/${callId}?seg=${m.idx}&q=${encodeURIComponent(term ?? "")}`}
              className="hover:bg-gray-alpha-100 grid grid-cols-[40px_76px_minmax(0,1fr)] items-baseline gap-2 rounded-md px-1.5 py-1 text-xs"
            >
              <span className="text-subtle tabular">{clock(m.start_sec)}</span>
              <SpeakerTag speaker={m.speaker} />
              <span dir={inTranslation ? "ltr" : "auto"} className="line-clamp-2 text-start text-[13px] [unicode-bidi:plaintext]">
                <Highlight text={around(inTranslation ? m.translation_en! : m.text, q)} term={term} />
              </span>
            </Link>
          </li>
        )
      })}
      {total > matches.length && (
        <li className="text-subtle px-1.5 text-xs">{t("callsPage.moreMatches", { n: total - matches.length })}</li>
      )}
    </ul>
  )
}
