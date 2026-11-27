"use client"

import Link from "next/link"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import { PageHeader } from "@/components/spectral/bits"
import { CallsTable } from "@/components/spectral/calls-table"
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
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-medium">{t("callsPage.recent")}</h2>
          <Link href="/calls" className="text-muted-foreground hover:text-foreground text-[13px]">
            {t("nav.calls")} →
          </Link>
        </div>
        <CallsTable query="limit=8" empty={t("callsPage.uploadToStart")} />
      </div>
    </div>
  )
}
