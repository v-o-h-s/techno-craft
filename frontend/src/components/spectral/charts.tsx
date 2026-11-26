"use client"

import { useI18n, type EnumGroup } from "@/i18n/provider"
import { cn } from "@/lib/utils"

type Item = { key: string; count: number; pct?: number | null }

const SENTIMENT_COLORS: Record<string, string> = {
  positive: "bg-positive",
  neutral: "bg-subtle",
  negative: "bg-negative",
  satisfied: "bg-positive",
  unsatisfied: "bg-negative",
  resolved: "bg-positive",
  follow_up: "bg-subtle",
  unresolved: "bg-warning",
  escalated: "bg-negative",
  low: "bg-chart-4",
  medium: "bg-chart-3",
  high: "bg-warning",
  critical: "bg-negative",
  darija: "bg-chart-1",
  french: "bg-chart-3",
  arabic: "bg-chart-4",
  other: "bg-chart-5",
}

/** 100% stacked bar with a legend underneath. */
export function StackedBar({ items, order, group = "enum" }: { items: Item[]; order?: string[]; group?: EnumGroup }) {
  const { t, tl } = useI18n()
  const total = items.reduce((s, i) => s + i.count, 0)
  const sorted = order ? order.map((k) => items.find((i) => i.key === k) ?? { key: k, count: 0 }) : items
  if (!total) return <p className="text-subtle text-sm">{t("common.noData")}</p>
  return (
    <div>
      <div className="flex h-2.5 w-full gap-0.5 overflow-hidden rounded-full">
        {sorted
          .filter((i) => i.count)
          .map((i) => (
            <div
              key={i.key}
              className={cn("h-full first:rounded-s-full last:rounded-e-full", SENTIMENT_COLORS[i.key] ?? "bg-chart-3")}
              style={{ width: `${(i.count / total) * 100}%` }}
              title={`${tl(group, i.key)}: ${i.count}`}
            />
          ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
        {sorted.map((i) => (
          <li key={i.key} className="flex items-center gap-1.5 text-xs">
            <span className={cn("size-2 rounded-sm", SENTIMENT_COLORS[i.key] ?? "bg-chart-3")} />
            <span className="text-muted-foreground">{tl(group, i.key)}</span>
            <span className="tabular font-medium">{i.count}</span>
            <span className="text-subtle tabular">{Math.round((i.count / total) * 100)}%</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Ranked horizontal bars. */
export function RankedBars({
  items,
  group = "enum",
  max,
  valueSuffix,
  colorFor,
  limit,
}: {
  items: Item[]
  group?: EnumGroup
  max?: number
  valueSuffix?: string
  colorFor?: (key: string) => string
  limit?: number
}) {
  const { t, tl } = useI18n()
  const shown = limit ? items.slice(0, limit) : items
  const top = max ?? Math.max(1, ...shown.map((i) => i.count))
  if (!shown.length) return <p className="text-subtle text-sm">{t("common.noData")}</p>
  return (
    <ul className="flex flex-col gap-2.5">
      {shown.map((i) => (
        <li key={i.key} className="grid grid-cols-[minmax(0,140px)_1fr_auto] items-center gap-3 text-sm">
          <span className="truncate">{tl(group, i.key)}</span>
          <div className="bg-gray-alpha-100 h-2 overflow-hidden rounded-full">
            <div
              className={cn("h-full rounded-full", colorFor?.(i.key) ?? "bg-foreground")}
              style={{ width: `${(i.count / top) * 100}%` }}
            />
          </div>
          <span className="tabular text-muted-foreground min-w-12 text-end text-xs whitespace-nowrap">
            {i.count}
            {valueSuffix}
            {i.pct != null && !valueSuffix && <span className="text-subtle"> · {Math.round(i.pct)}%</span>}
          </span>
        </li>
      ))}
    </ul>
  )
}

export function countBy<T>(rows: T[], key: (r: T) => string | null | undefined): Item[] {
  const m = new Map<string, number>()
  rows.forEach((r) => {
    const k = key(r)
    if (k) m.set(k, (m.get(k) ?? 0) + 1)
  })
  const total = rows.length
  return [...m.entries()].map(([key, count]) => ({ key, count, pct: total ? (count / total) * 100 : null })).sort((a, b) => b.count - a.count)
}
