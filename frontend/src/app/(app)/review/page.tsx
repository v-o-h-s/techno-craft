"use client"

import Link from "next/link"
import { useState } from "react"
import useSWR from "swr"
import { useBreadcrumbs } from "@/components/shell/app-shell"
import { PageHeader } from "@/components/spectral/bits"
import { useI18n } from "@/i18n/provider"
import { fetcher } from "@/lib/api"

type Recording = {
  id: string
  filename: string
  created_at: string
  reasons: string[]
  review: { approved_at?: string }
}

export default function ReviewQueue() {
  const { t, ago } = useI18n()
  const [offset, setOffset] = useState(0)
  const [showReviewed, setShowReviewed] = useState(false)
  const { data, error } = useSWR<Recording[]>(`/api/calls/review?offset=${offset}`, fetcher)
  useBreadcrumbs([{ label: t("nav.review") }])
  const rows = data?.filter((row) => showReviewed || row.reasons.length)
  return (
    <main className="mx-auto max-w-4xl">
      <PageHeader title={t("nav.review")} description={t("review.queueDescription")} />
      <label className="mb-4 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={showReviewed} onChange={(event) => setShowReviewed(event.target.checked)} />
        {t("review.includeApproved")}
      </label>
      {error && <p role="alert">{error.message}</p>}
      {!data && !error && <p>{t("review.loading")}</p>}
      {rows && !rows.length && <p className="text-muted-foreground py-6">{t("review.empty")}</p>}
      <ul className="divide-y divide-gray-alpha-100">
        {rows?.map((row) => (
          <li key={row.id}>
            <Link className="hover:bg-gray-alpha-50 flex items-center justify-between gap-4 rounded-xl px-4 py-4" href={`/review/${row.id}`}>
              <span className="min-w-0">
                <span dir="auto" className="block truncate font-medium">{row.filename}</span>
                <span className="text-muted-foreground text-sm">{row.reasons.map((reason) => t(`review.${reason}`)).join(" · ") || t("review.approved")}</span>
              </span>
              <span className="text-muted-foreground shrink-0 text-xs">{ago(row.created_at)}</span>
            </Link>
          </li>
        ))}
      </ul>
      <div className="mt-5 flex gap-4 text-sm">
        <button disabled={!offset} onClick={() => setOffset(offset - 50)} className="disabled:opacity-40">{t("review.previous")}</button>
        <button disabled={(data?.length ?? 0) < 50} onClick={() => setOffset(offset + 50)} className="disabled:opacity-40">{t("review.next")}</button>
      </div>
    </main>
  )
}
