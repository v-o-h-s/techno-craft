"use client"

import { Layers, MoreHorizontal, Search } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useState } from "react"
import { toast } from "sonner"
import useSWR from "swr"

import { BatchStatusPill, EmptyState, Meter, scoreTone } from "@/components/spectral/bits"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Skeleton } from "@/components/ui/skeleton"
import { useI18n } from "@/i18n/provider"
import { api, fetcher, type BatchSummary } from "@/lib/api"

export function BatchesTable({ limit }: { limit?: number }) {
  const { t, ago, duration } = useI18n()
  const router = useRouter()
  const [q, setQ] = useState("")
  const { data, isLoading, mutate } = useSWR<BatchSummary[]>("/api/batches", fetcher, {
    refreshInterval: (d) => (d?.some((b) => b.status === "processing" || b.status === "pending") ? 2500 : 0),
  })
  const rows = (data ?? []).filter((b) => b.name.toLowerCase().includes(q.toLowerCase())).slice(0, limit)

  async function remove(b: BatchSummary) {
    if (!confirm(t("batches.confirmDelete", { name: b.name, n: b.total_files }))) return
    try {
      await api(`/api/batches/${b.id}`, { method: "DELETE" })
      toast.success(t("batches.deleted"))
      mutate()
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  return (
    <div>
      <div className="relative mb-3">
        <Search className="text-subtle pointer-events-none absolute top-1/2 start-3 size-4 -translate-y-1/2" />
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={t("batches.search")}
          className="placeholder:text-subtle hover:border-gray-alpha-200 focus-visible:border-foreground h-10 w-full rounded-[10px] border border-gray-alpha-200 bg-transparent pe-3 ps-8 text-sm outline-none"
        />
      </div>

      {isLoading ? (
        <div className="space-y-2 pt-2">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-11 rounded-lg" />
          ))}
        </div>
      ) : !rows.length ? (
        <EmptyState icon={<Layers className="size-5" />} title={q ? t("batches.noMatch") : t("batches.noneYet")}>
          {q ? t("batches.tryAnother") : t("batches.uploadFirst")}
        </EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="text-muted-foreground border-b border-gray-alpha-100 text-start text-sm font-medium">
                <th className="py-2.5 pe-4 font-medium">{t("batches.colTitle")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("batches.colCalls")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("batches.colStatus")}</th>
                <th className="w-[160px] py-2.5 pe-4 font-medium">{t("batches.colSatisfaction")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("batches.colAudio")}</th>
                <th className="py-2.5 pe-4 font-medium">{t("batches.colCreated")}</th>
                <th className="w-8" />
              </tr>
            </thead>
            <tbody>
              {rows.map((b) => {
                const running = b.status === "processing" || b.status === "pending"
                return (
                  <tr
                    key={b.id}
                    onClick={() => router.push(`/batches/${b.id}`)}
                    className="hover:bg-gray-alpha-50 cursor-pointer border-b border-gray-alpha-100"
                  >
                    <td className="py-3.5 pe-4">
                      <Link href={`/batches/${b.id}`} className="font-medium" onClick={(e) => e.stopPropagation()}>
                        {b.name}
                      </Link>
                    </td>
                    <td className="tabular text-muted-foreground py-3.5 pe-4">
                      {running ? `${b.processed_files}/${b.total_files}` : b.total_files}
                      {b.negative > 0 && !running && (
                        <span className="text-negative ms-1.5 text-xs">{t("batches.negativeN", { n: b.negative })}</span>
                      )}
                    </td>
                    <td className="py-3.5 pe-4">
                      <BatchStatusPill status={b.status} />
                    </td>
                    <td className="py-3.5 pe-4">
                      {b.avg_satisfaction != null ? (
                        <div className="flex items-center gap-2">
                          <Meter value={b.avg_satisfaction} tone={scoreTone(b.avg_satisfaction)} className="w-16" />
                          <span className="tabular text-xs">{Math.round(b.avg_satisfaction)}</span>
                        </div>
                      ) : (
                        <span className="text-subtle">—</span>
                      )}
                    </td>
                    <td className="tabular text-muted-foreground py-3.5 pe-4">{duration(b.total_duration_sec)}</td>
                    <td className="text-muted-foreground py-3.5 pe-4">{ago(b.created_at)}</td>
                    <td className="py-3.5" onClick={(e) => e.stopPropagation()}>
                      <DropdownMenu>
                        <DropdownMenuTrigger
                          aria-label={t("batches.actions")}
                          className="text-muted-foreground hover:bg-gray-alpha-100 focus-ring grid size-7 place-items-center rounded-md"
                        >
                          <MoreHorizontal className="size-4" />
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem asChild>
                            <Link href={`/batches/${b.id}`}>{t("batches.open")}</Link>
                          </DropdownMenuItem>
                          <DropdownMenuItem asChild>
                            <Link href={`/analytics?batch=${b.id}`}>{t("nav.analytics")}</Link>
                          </DropdownMenuItem>
                          <DropdownMenuItem asChild>
                            <a href={`/api/batches/${b.id}/export?format=csv`}>{t("batches.exportCsv")}</a>
                          </DropdownMenuItem>
                          <DropdownMenuSeparator />
                          <DropdownMenuItem variant="destructive" onClick={() => remove(b)}>
                            {t("batches.delete")}
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
