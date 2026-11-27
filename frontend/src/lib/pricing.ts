/** Public price list (DZD). Estimates only: the backend's metered usage is what gets billed. */

export type PlanId = "starter" | "pro" | "enterprise"

export interface Plan {
  id: PlanId
  price: number            // per period
  period: "month" | "year"
  includedHours: number    // per period
  overagePerHour: number
  setupFee: number         // one-time, billed separately
  deployment: "cloud" | "onprem"
  /** Annual contract value; for Enterprise this is the typical total, not the licence price. */
  annualValue: number
  features: string[]       // i18n keys under pricing.features
}

export const PLANS: Plan[] = [
  {
    id: "starter", price: 150_000, period: "month", includedHours: 1_000, overagePerHour: 180, setupFee: 0,
    deployment: "cloud", annualValue: 1_800_000,
    features: ["platform", "transcription", "ticket", "archive", "export"],
  },
  {
    id: "pro", price: 500_000, period: "month", includedHours: 4_000, overagePerHour: 150, setupFee: 0,
    deployment: "cloud", annualValue: 6_000_000,
    features: ["allStarter", "vocabulary", "webhooks", "pii"],
  },
  {
    id: "enterprise", price: 4_000_000, period: "year", includedHours: 50_000, overagePerHour: 25, setupFee: 3_500_000,
    deployment: "onprem", annualValue: 10_000_000,
    features: ["onprem", "customPack", "d5", "sla", "gpu"],
  },
]

export const planById = (id: PlanId) => PLANS.find((p) => p.id === id)!

export interface Estimate {
  subscription: number
  includedHours: number
  extraHours: number
  extraCost: number
  total: number            // subscription + extra usage, for one period; the setup fee is not in it
  setupFee: number
}

export function estimate(plan: Plan, hours: number): Estimate {
  const used = Number.isFinite(hours) ? Math.max(0, hours) : 0
  const extraHours = Math.max(0, used - plan.includedHours)
  const extraCost = extraHours * plan.overagePerHour
  return {
    subscription: plan.price,
    includedHours: plan.includedHours,
    extraHours,
    extraCost,
    total: plan.price + extraCost,
    setupFee: plan.setupFee,
  }
}

const NUMBER_LOCALE = { en: "en-US", fr: "fr-FR", ar: "ar-DZ" } as const

export function formatNumber(n: number, locale: keyof typeof NUMBER_LOCALE) {
  return new Intl.NumberFormat(NUMBER_LOCALE[locale], { maximumFractionDigits: 2, numberingSystem: "latn" }).format(n)
}
