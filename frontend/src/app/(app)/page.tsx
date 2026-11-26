"use client"

import Link from "next/link"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import { BatchesTable } from "@/components/spectral/batches-table"
import { PageHeader } from "@/components/spectral/bits"
import { UploadCard } from "@/components/spectral/upload-card"
import { useI18n } from "@/i18n/provider"

export default function TranscribePage() {
  const { t } = useI18n()
  useBreadcrumbs([{ label: t("nav.speechToText") }, { label: t("nav.transcriptions") }])
  return (
    <div className="mx-auto w-full max-w-[1130px]">
      <PageHeader
        title={t("upload.title")}
        description={
          <>
            {t("upload.description")}{" "}
            <Link href="/model" className="text-foreground underline underline-offset-2">
              {t("upload.descriptionLink")}
            </Link>
            .
          </>
        }
      />
      <UploadCard />
      <div className="mt-10">
        <h2 className="mb-3 text-sm font-medium">{t("upload.recentBatches")}</h2>
        <BatchesTable limit={8} />
      </div>
    </div>
  )
}
