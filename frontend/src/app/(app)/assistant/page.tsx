"use client"

import dynamic from "next/dynamic"

import { useBreadcrumbs } from "@/components/shell/app-shell"
import { PageHeader } from "@/components/spectral/bits"
import { useI18n } from "@/i18n/provider"

// Reads the saved conversation from localStorage, so it renders in the browser only.
const AssistantChat = dynamic(() => import("@/components/spectral/assistant-chat").then((m) => m.AssistantChat), { ssr: false })

export default function AssistantPage() {
  const { t } = useI18n()
  useBreadcrumbs([{ label: t("nav.assistant") }])
  return (
    <div className="mx-auto flex h-[calc(100dvh-140px)] min-h-[460px] w-full max-w-[820px] flex-col">
      <PageHeader title={t("assistant.title")} description={t("assistant.description")} />
      <AssistantChat
        storageKey="spectral.assistant.main"
        className="flex-1"
        emptyTitle={t("assistant.emptyTitle")}
        placeholder={t("assistant.placeholder")}
        suggestions={["s1", "s2", "s3", "s4", "s5", "s6"].map((k) => t(`assistant.${k}`))}
      />
    </div>
  )
}
