"use client"

import { Check } from "lucide-react"
import { useId, useState } from "react"

import { PillLink } from "@/components/marketing/site-chrome"
import { useI18n } from "@/i18n/provider"
import { estimate, formatNumber, PLANS, planById, type Plan, type PlanId } from "@/lib/pricing"
import { cn } from "@/lib/utils"

// Where "Contact sales" goes. Set NEXT_PUBLIC_SALES_URL (e.g. a mailto: or a booking page) for production.
export const SALES_URL = process.env.NEXT_PUBLIC_SALES_URL || "/register?plan=enterprise"

function useMoney() {
  const { t, locale } = useI18n()
  const n = (v: number) => formatNumber(v, locale)
  return { n, money: (v: number) => `${n(v)} ${t("pricing.currency")}` }
}

function cta(plan: Plan) {
  return plan.id === "enterprise" ? SALES_URL : `/register?plan=${plan.id}`
}

export function PricingCards({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n()
  const { n } = useMoney()
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {PLANS.map((plan) => {
        const name = t(`pricing.plans.${plan.id}.name`)
        const dark = plan.id === "pro"
        return (
          <article
            key={plan.id}
            className={cn(
              "flex flex-col rounded-[24px] border p-6 sm:p-7",
              dark ? "border-foreground bg-foreground text-background" : "border-gray-alpha-200 bg-background",
            )}
          >
            <div className="flex items-baseline justify-between gap-3">
              <h3 className="font-heading text-[22px] tracking-[-0.02em]">{name}</h3>
              <span className={cn("text-[13px]", dark ? "text-background/60" : "text-muted-foreground")}>
                {t(`pricing.plans.${plan.id}.deployment`)}
              </span>
            </div>
            <p className="mt-6 flex flex-wrap items-baseline gap-x-1.5">
              <span className="font-heading text-[40px] leading-none tracking-[-0.03em]">{n(plan.price)}</span>
              <span className={cn("text-[15px]", dark ? "text-background/70" : "text-muted-foreground")}>
                {t("pricing.currency")} {plan.period === "month" ? t("pricing.perMonth") : t("pricing.perYear")}
              </span>
            </p>
            <ul className={cn("mt-5 space-y-1.5 text-[14px]", dark ? "text-background/80" : "text-muted-foreground")}>
              <li>{t(plan.period === "month" ? "pricing.hoursIncludedMonth" : "pricing.hoursIncludedYear", { hours: n(plan.includedHours) })}</li>
              <li>{t("pricing.extraHour", { price: n(plan.overagePerHour) })}</li>
              {plan.setupFee > 0 && <li>{t("pricing.setupFee", { price: n(plan.setupFee) })}</li>}
              <li>{t("pricing.fit", { seats: t(`pricing.plans.${plan.id}.seats`) })}</li>
            </ul>
            {!compact && (
              <ul className="mt-6 space-y-2.5 border-t border-current/10 pt-6 text-[14px]">
                {plan.features.map((f) => (
                  <li key={f} className="flex gap-2.5">
                    <Check className={cn("mt-0.5 size-4 shrink-0", dark ? "text-background/70" : "text-muted-foreground")} />
                    {t(`pricing.features.${f}`)}
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-auto pt-7">
              <PillLink
                href={cta(plan)}
                variant={dark ? "solid" : "outline"}
                className={cn("w-full", dark && "bg-background text-foreground hover:bg-background/90")}
              >
                {plan.id === "enterprise" ? t("pricing.contactSales") : t("pricing.getStarted")}
              </PillLink>
            </div>
          </article>
        )
      })}
    </div>
  )
}

const DEFAULT_HOURS: Record<PlanId, number> = { starter: 1200, pro: 4500, enterprise: 60000 }
const MAX_HOURS: Record<PlanId, number> = { starter: 3000, pro: 10000, enterprise: 150000 }

export function PricingCalculator() {
  const { t } = useI18n()
  const { n, money } = useMoney()
  const [planId, setPlanId] = useState<PlanId>("starter")
  const [hours, setHours] = useState<Record<PlanId, number>>(DEFAULT_HOURS)
  const id = useId()
  const plan = planById(planId)
  const h = hours[planId]
  const e = estimate(plan, h)
  const yearly = plan.period === "year"
  const usedPct = Math.min(100, (Math.min(h, plan.includedHours) / plan.includedHours) * 100)
  const setH = (v: number) => setHours((s) => ({ ...s, [planId]: Math.max(0, Math.round(v || 0)) }))

  return (
    <div className="grid overflow-hidden rounded-[28px] border border-gray-alpha-200 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div className="space-y-7 p-6 sm:p-8">
        <fieldset>
          <legend className="mb-2.5 text-[14px] font-medium">{t("pricing.calc.plan")}</legend>
          <div className="inline-flex rounded-full border border-gray-alpha-200 p-1" role="radiogroup">
            {PLANS.map((p) => (
              <button
                key={p.id}
                type="button"
                role="radio"
                aria-checked={p.id === planId}
                onClick={() => setPlanId(p.id)}
                className={cn(
                  "focus-ring rounded-full px-4 py-1.5 text-[14px] transition-colors",
                  p.id === planId ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground",
                )}
              >
                {t(`pricing.plans.${p.id}.name`)}
              </button>
            ))}
          </div>
        </fieldset>

        <div>
          <label htmlFor={`${id}-hours`} className="mb-2.5 block text-[14px] font-medium">
            {t(yearly ? "pricing.calc.hoursYear" : "pricing.calc.hoursMonth")}
          </label>
          <div className="flex items-center gap-3">
            <input
              id={`${id}-hours`}
              type="number"
              inputMode="numeric"
              min={0}
              value={h}
              onChange={(ev) => setH(Number(ev.target.value))}
              className="focus-ring h-11 w-36 rounded-xl border border-gray-alpha-200 bg-background px-3 text-[17px] tabular-nums"
            />
            <span className="text-[14px] text-muted-foreground">{t("pricing.calc.hoursUnit")}</span>
          </div>
          <input
            type="range"
            aria-label={t(yearly ? "pricing.calc.hoursYear" : "pricing.calc.hoursMonth")}
            min={0}
            max={MAX_HOURS[planId]}
            step={yearly ? 500 : 50}
            value={Math.min(h, MAX_HOURS[planId])}
            onChange={(ev) => setH(Number(ev.target.value))}
            className="mt-5 w-full accent-[var(--foreground)]"
          />
        </div>

        <div>
          <div className="mb-2 flex justify-between text-[13px] text-muted-foreground">
            <span>{t("pricing.calc.included")}: {n(plan.includedHours)} h</span>
            <span className={cn(e.extraHours > 0 && "text-foreground")}>
              {e.extraHours > 0
                ? t("pricing.calc.over", { hours: n(e.extraHours) })
                : t("pricing.calc.remaining", { hours: n(plan.includedHours - Math.min(h, plan.includedHours)) })}
            </span>
          </div>
          <div className="flex h-2 overflow-hidden rounded-full bg-gray-alpha-100">
            <div className="h-full bg-foreground transition-[width]" style={{ width: `${usedPct}%` }} />
            {e.extraHours > 0 && (
              <div className="h-full bg-warning" style={{ width: `${Math.min(40, (e.extraHours / plan.includedHours) * 100)}%` }} />
            )}
          </div>
        </div>
      </div>

      <div className="border-t border-gray-alpha-200 bg-surface p-6 sm:p-8 lg:border-t-0 lg:border-s" aria-live="polite">
        <dl className="space-y-3 text-[15px]">
          <Row label={t(yearly ? "pricing.calc.licence" : "pricing.calc.subscription")} value={money(e.subscription)} />
          <Row label={t("pricing.calc.included")} value={`${n(e.includedHours)} h`} />
          <Row label={t("pricing.calc.extraHours")} value={`${n(e.extraHours)} h`} />
          <Row
            label={t("pricing.calc.extraCost")}
            hint={e.extraHours > 0 ? t("pricing.calc.perHour", { price: n(plan.overagePerHour), hours: n(e.extraHours) }) : undefined}
            value={money(e.extraCost)}
          />
        </dl>
        <div className="mt-6 border-t border-gray-alpha-200 pt-6">
          <p className="text-[14px] text-muted-foreground">{t(yearly ? "pricing.calc.totalYear" : "pricing.calc.totalMonth")}</p>
          <p className="mt-1 font-heading text-[40px] leading-tight tracking-[-0.03em] tabular-nums">{money(e.total)}</p>
        </div>
        {e.setupFee > 0 && (
          <div className="mt-5 rounded-2xl border border-gray-alpha-200 bg-background p-4">
            <Row label={t("pricing.calc.setup")} value={money(e.setupFee)} />
            <p className="mt-1 text-[13px] text-muted-foreground">{t("pricing.calc.setupNote")}</p>
          </div>
        )}
        <p className="mt-6 text-[13px] text-subtle">{t("pricing.calc.disclaimer")}</p>
      </div>
    </div>
  )
}

function Row({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <dt className="text-muted-foreground">
        {label}
        {hint && <span className="ms-2 text-[12px] text-subtle" dir="ltr">{hint}</span>}
      </dt>
      <dd className="tabular-nums">{value}</dd>
    </div>
  )
}

export function ComparisonTable() {
  const { t } = useI18n()
  const { n, money } = useMoney()
  const rows: [string, (p: Plan) => React.ReactNode][] = [
    [t("pricing.table.deployment"), (p) => t(`pricing.plans.${p.id}.deployment`)],
    [t("pricing.table.price"), (p) => `${money(p.price)} ${p.period === "month" ? t("pricing.perMonth") : t("pricing.perYear")}`],
    [t("pricing.table.annual"), (p) => (p.id === "enterprise" ? t("pricing.table.annualTypical", { price: n(p.annualValue) }) : money(p.annualValue))],
    [t("pricing.table.hours"), (p) => t(p.period === "month" ? "pricing.table.hoursMonth" : "pricing.table.hoursYear", { hours: n(p.includedHours) })],
    [t("pricing.table.extra"), (p) => money(p.overagePerHour)],
    [t("pricing.table.setup"), (p) => (p.setupFee ? money(p.setupFee) : t("pricing.table.none"))],
    [t("pricing.table.features"), (p) => (
      <ul className="space-y-1">{p.features.map((f) => <li key={f}>{t(`pricing.features.${f}`)}</li>)}</ul>
    )],
  ]
  return (
    <div>
      <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
        <table className="w-full min-w-[640px] border-collapse text-start text-[14px]">
          <thead>
            <tr className="border-b border-gray-alpha-200">
              <th scope="col" className="w-[22%] py-3 pe-4 text-start font-normal text-muted-foreground">{t("pricing.table.detail")}</th>
              {PLANS.map((p) => (
                <th key={p.id} scope="col" className="py-3 pe-4 text-start font-heading text-[17px] font-normal">{t(`pricing.plans.${p.id}.name`)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, cell]) => (
              <tr key={label} className="border-b border-gray-alpha-100 align-top">
                <th scope="row" className="py-3.5 pe-4 text-start font-normal text-muted-foreground">{label}</th>
                {PLANS.map((p) => <td key={p.id} className="py-3.5 pe-4 tabular-nums">{cell(p)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 max-w-3xl text-[13px] text-muted-foreground">{t("pricing.table.enterpriseNote")}</p>
    </div>
  )
}
