"use client"

import { Plus } from "lucide-react"
import Link from "next/link"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import { BatchesTable } from "@/components/spectral/batches-table"
import { PageHeader } from "@/components/spectral/bits"
import { useI18n } from "@/i18n/provider"

export default function BatchesPage() {
  const { t } = useI18n()
  useBreadcrumbs([{ label: t("nav.batches") }])
  return (
    <div className="mx-auto w-full max-w-[1130px]">
      <PageHeader
        title={t("batches.title")}
        description={t("batches.description")}
        actions={
          <Link
            href="/"
            className="bg-foreground text-background focus-ring inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[13px] font-medium hover:bg-foreground/85"
          >
            <Plus className="size-4" />
            {t("batches.newBatch")}
          </Link>
        }
      />
      <BatchesTable />
    </div>
  )
}
