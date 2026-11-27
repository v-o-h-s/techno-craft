"use client"

import { ComparisonTable, PricingCalculator, PricingCards } from "@/components/marketing/pricing"
import { useI18n } from "@/i18n/provider"

export function PricingPage() {
  const { t } = useI18n()
  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      <header className="mx-auto max-w-2xl pt-14 pb-12 text-center sm:pt-20 sm:pb-16">
        <h1 className="font-heading text-[44px] leading-[1.02] tracking-[-0.045em] sm:text-[64px]">{t("pricing.title")}</h1>
        <p className="mt-5 text-[17px] leading-relaxed text-muted-foreground text-pretty sm:text-[19px]">{t("pricing.subtitle")}</p>
      </header>
      <PricingCards />
      <section className="py-20 sm:py-28">
        <div className="mb-10 max-w-2xl">
          <h2 className="font-heading text-[32px] leading-[1.08] tracking-[-0.03em] sm:text-[44px]">{t("pricing.calc.title")}</h2>
          <p className="mt-4 text-[17px] text-muted-foreground">{t("pricing.calc.subtitle")}</p>
        </div>
        <PricingCalculator />
      </section>
      <section className="pb-24 sm:pb-32">
        <h2 className="mb-8 font-heading text-[32px] leading-[1.08] tracking-[-0.03em] sm:text-[44px]">{t("pricing.table.title")}</h2>
        <ComparisonTable />
      </section>
    </div>
  )
}
