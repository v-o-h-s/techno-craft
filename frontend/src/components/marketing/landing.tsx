"use client"

import { Cloud, Search, Server } from "lucide-react"
import Link from "next/link"

import { HeroDemo } from "@/components/marketing/hero-demo"
import { PricingCards, SALES_URL } from "@/components/marketing/pricing"
import { PillLink } from "@/components/marketing/site-chrome"
import { useI18n } from "@/i18n/provider"
import { cn } from "@/lib/utils"

// The integration guide lives in the app's Developers page (sign-in required).
const DOCS_URL = "/developers"

function Section({ id, className, children }: { id?: string; className?: string; children: React.ReactNode }) {
  return (
    <section id={id} className={cn("mx-auto max-w-6xl scroll-mt-20 px-4 sm:px-6", className)}>
      {children}
    </section>
  )
}

function Heading({ title, subtitle, center }: { title: string; subtitle?: string; center?: boolean }) {
  return (
    <div className={cn("mb-10 max-w-2xl sm:mb-12", center && "mx-auto text-center")}>
      <h2 className="font-heading text-[32px] leading-[1.08] tracking-[-0.03em] text-balance sm:text-[44px]">{title}</h2>
      {subtitle && <p className="mt-4 text-[17px] leading-relaxed text-muted-foreground text-pretty">{subtitle}</p>}
    </div>
  )
}

export function Landing({ signedIn }: { signedIn: boolean }) {
  return (
    <>
      <Hero signedIn={signedIn} />
      <Languages />
      <Features />
      <Steps />
      <Deploy />
      <PricingTeaser />
      <ClosingCta />
    </>
  )
}

function Hero({ signedIn }: { signedIn: boolean }) {
  const { t } = useI18n()
  return (
    <Section className="pt-14 pb-10 sm:pt-20 sm:pb-14">
      <div className="mx-auto max-w-3xl text-center">
        <h1 className="font-heading text-[44px] leading-[1.02] tracking-[-0.045em] text-balance sm:text-[64px] lg:text-[76px]">
          {t("marketing.hero.title")}
        </h1>
        <p className="mx-auto mt-6 max-w-[58ch] text-[17px] leading-relaxed text-muted-foreground text-pretty sm:text-[19px]">
          {t("marketing.hero.subtitle")}
        </p>
        <div className="mt-9 flex flex-wrap justify-center gap-3">
          <PillLink href={signedIn ? "/" : "/register"}>{signedIn ? t("marketing.nav.openApp") : t("marketing.hero.primary")}</PillLink>
          <PillLink href="/pricing" variant="outline">{t("marketing.hero.secondary")}</PillLink>
        </div>
      </div>
      <div className="mt-14 sm:mt-20">
        <HeroDemo />
      </div>
    </Section>
  )
}

// One real code-switched sentence, word by word. "fr" words are French, the rest Darija.
const SENTENCE: [string, "dz" | "fr"][] = [
  ["السلام عليكم،", "dz"], ["la facture", "fr"], ["تاع", "dz"], ["الغاز", "dz"], ["جاتني", "dz"],
  ["غالية بزاف", "dz"], ["هاد", "dz"], ["le trimestre", "fr"], ["و", "dz"], ["déjà", "fr"], ["خلصت", "dz"], ["en ligne", "fr"],
]

function Languages() {
  const { t, dict } = useI18n()
  return (
    <Section id="product" className="py-14 sm:py-20">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] lg:gap-16">
        <div>
          <Heading title={t("marketing.languages.title")} subtitle={t("marketing.languages.body")} />
          <ul className="space-y-6">
            {dict.marketing.languages.points.map((p) => (
              <li key={p.title} className="border-s-2 border-gray-alpha-200 ps-4">
                <h3 className="text-[16px] font-medium">{p.title}</h3>
                <p className="mt-1 text-[15px] leading-relaxed text-muted-foreground">{p.body}</p>
              </li>
            ))}
          </ul>
        </div>
        <div className="flex flex-col justify-center rounded-[28px] bg-surface p-6 sm:p-10">
          <p dir="rtl" lang="ar" className="text-[26px] leading-[2.1] sm:text-[32px]">
            {SENTENCE.map(([w, lang], i) => (
              <span key={i}>
                <span
                  dir={lang === "fr" ? "ltr" : "rtl"}
                  lang={lang === "fr" ? "fr" : "ar"}
                  className={cn(
                    "underline underline-offset-[10px]",
                    lang === "fr" ? "decoration-foreground decoration-2" : "decoration-foreground/30 decoration-dotted decoration-2",
                  )}
                >
                  {w}
                </span>{" "}
              </span>
            ))}
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-[14px] text-muted-foreground">
            <span className="inline-flex items-center gap-2">
              <span className="h-0.5 w-6 bg-foreground" aria-hidden />
              {t("marketing.languages.french")}
            </span>
            <span className="inline-flex items-center gap-2">
              <span className="w-6 border-t-2 border-dotted border-foreground/30" aria-hidden />
              {t("marketing.languages.darija")}
            </span>
            <span className="text-subtle">{t("marketing.languages.legend")}</span>
          </div>
        </div>
      </div>
    </Section>
  )
}

function Features() {
  const { t, dict } = useI18n()
  const box = "rounded-[24px] border border-gray-alpha-200 p-6 sm:p-7"
  return (
    <Section className="py-14 sm:py-20">
      <Heading title={t("marketing.features.title")} subtitle={t("marketing.features.subtitle")} />
      <div className="grid gap-4 lg:grid-cols-5">
        <article className={cn(box, "lg:col-span-3")}>
          <SentimentChart />
          <h3 className="mt-6 text-[17px] font-medium">{t("marketing.features.sentimentTitle")}</h3>
          <p className="mt-1.5 max-w-md text-[15px] text-muted-foreground">{t("marketing.features.sentimentBody")}</p>
        </article>
        <article className={cn(box, "lg:col-span-2")}>
          <div className="flex flex-wrap gap-2" aria-hidden>
            {dict.marketing.features.tags.map((tag, i) => (
              <span
                key={tag}
                className={cn(
                  "rounded-full px-3 py-1 text-[13px]",
                  i === 3 ? "bg-negative-soft text-negative" : "bg-gray-alpha-100 text-foreground",
                )}
              >
                {tag}
              </span>
            ))}
          </div>
          <h3 className="mt-6 text-[17px] font-medium">{t("marketing.features.intentTitle")}</h3>
          <p className="mt-1.5 text-[15px] text-muted-foreground">{t("marketing.features.intentBody")}</p>
        </article>
        <article className={cn(box, "lg:col-span-2")}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[14px]" aria-hidden>
            <dt className="text-muted-foreground">{t("marketing.hero.contract")}</dt><dd className="font-mono" dir="ltr">0412 7789</dd>
            <dt className="text-muted-foreground">{t("marketing.features.amount")}</dt><dd className="font-mono" dir="ltr">8 450,00 DZD</dd>
            <dt className="text-muted-foreground">{t("marketing.features.address")}</dt><dd dir="auto">Cité 1500 logements, Blida</dd>
          </dl>
          <h3 className="mt-6 text-[17px] font-medium">{t("marketing.features.entitiesTitle")}</h3>
          <p className="mt-1.5 text-[15px] text-muted-foreground">{t("marketing.features.entitiesBody")}</p>
        </article>
        <article className={cn(box, "lg:col-span-3")}>
          <div className="flex h-11 items-center gap-2.5 rounded-full border border-gray-alpha-200 px-4" aria-hidden>
            <Search className="size-4 text-muted-foreground" />
            <span dir="rtl" lang="ar" className="text-[15px]">{t("marketing.features.searchExample")}</span>
          </div>
          <h3 className="mt-6 text-[17px] font-medium">{t("marketing.features.searchTitle")}</h3>
          <p className="mt-1.5 max-w-md text-[15px] text-muted-foreground">{t("marketing.features.searchBody")}</p>
        </article>
      </div>
    </Section>
  )
}

/** Per-turn sentiment of the demo call: a frustrated start that the agent brings back. */
function SentimentChart() {
  const pts = [-0.15, -0.55, -0.7, -0.45, -0.3, 0.05, 0.2, 0.35]
  const w = 560, h = 120
  const x = (i: number) => 8 + (i / (pts.length - 1)) * (w - 16)
  const y = (v: number) => h / 2 - v * (h / 2 - 10)
  const d = pts.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(" ")
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-28 w-full" aria-hidden>
      <line x1="0" x2={w} y1={h / 2} y2={h / 2} stroke="var(--gray-alpha-200)" strokeDasharray="3 5" />
      <path d={d} fill="none" stroke="var(--foreground)" strokeWidth="2" strokeLinejoin="round" />
      {pts.map((v, i) => (
        <circle key={i} cx={x(i)} cy={y(v)} r="3.5" fill={v < -0.2 ? "var(--negative)" : v > 0.1 ? "var(--positive)" : "var(--foreground)"} />
      ))}
    </svg>
  )
}

const CODE = `# When a call ends, your phone system sends the recording
curl https://your-spectral-host/v1/calls \\
  -H "Authorization: Bearer spk_…" \\
  -F file=@call-2026-11-27-0931.mp3 \\
  -F external_id=SGZ-3303-0931

# A minute later, your CRM receives a signed webhook
{
  "type": "call.completed",
  "data": {
    "external_id": "SGZ-3303-0931",
    "analysis": {
      "intent": "complaint",
      "sentiment": { "label": "negative", "trajectory": "improving" },
      "summary": "Paid online, bill still shows unpaid…"
    }
  }
}`

function Steps() {
  const { t, dict } = useI18n()
  return (
    <Section id="how-it-works" className="py-14 sm:py-20">
      <Heading title={t("marketing.steps.title")} subtitle={t("marketing.steps.subtitle")} />
      <div className="grid gap-10 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:gap-14">
        <ol className="space-y-8">
          {dict.marketing.steps.items.map((s, i) => (
            <li key={s.title} className="grid grid-cols-[40px_minmax(0,1fr)] gap-4">
              <span className="grid size-9 place-items-center rounded-full border border-gray-alpha-200 font-heading text-[15px] tabular-nums">
                {i + 1}
              </span>
              <div>
                <h3 className="text-[17px] font-medium">{s.title}</h3>
                <p className="mt-1 text-[15px] leading-relaxed text-muted-foreground">{s.body}</p>
              </div>
            </li>
          ))}
          <li className="ps-14">
            <Link href={DOCS_URL} className="focus-ring rounded text-[15px] font-medium underline underline-offset-4">
              {t("marketing.steps.docs")}
            </Link>
          </li>
        </ol>
        <pre dir="ltr" className="overflow-x-auto rounded-[24px] bg-foreground p-6 text-[13px] leading-relaxed text-background/85 sm:p-7">
          <code>{CODE}</code>
        </pre>
      </div>
    </Section>
  )
}

function Deploy() {
  const { t } = useI18n()
  const items = [
    { icon: Cloud, title: t("marketing.deploy.cloudTitle"), body: t("marketing.deploy.cloudBody") },
    { icon: Server, title: t("marketing.deploy.onpremTitle"), body: t("marketing.deploy.onpremBody") },
  ]
  return (
    <Section className="py-14 sm:py-20">
      <Heading title={t("marketing.deploy.title")} />
      <div className="grid gap-px overflow-hidden rounded-[24px] border border-gray-alpha-200 bg-gray-alpha-200 md:grid-cols-2">
        {items.map(({ icon: Icon, title, body }) => (
          <div key={title} className="bg-background p-6 sm:p-8">
            <Icon className="size-6" strokeWidth={1.5} />
            <h3 className="mt-6 font-heading text-[22px] tracking-[-0.02em]">{title}</h3>
            <p className="mt-2 max-w-md text-[15px] leading-relaxed text-muted-foreground">{body}</p>
          </div>
        ))}
      </div>
    </Section>
  )
}

function PricingTeaser() {
  const { t } = useI18n()
  return (
    <Section className="py-14 sm:py-20">
      <Heading title={t("marketing.pricingTeaser.title")} subtitle={t("marketing.pricingTeaser.subtitle")} />
      <PricingCards compact />
      <p className="mt-8">
        <Link href="/pricing" className="focus-ring rounded text-[15px] font-medium underline underline-offset-4">
          {t("marketing.pricingTeaser.compare")}
        </Link>
      </p>
    </Section>
  )
}

function ClosingCta() {
  const { t } = useI18n()
  return (
    <Section className="pt-10 pb-24 sm:pb-32">
      <div className="rounded-[32px] bg-surface px-6 py-16 text-center sm:px-12 sm:py-24">
        <h2 className="mx-auto max-w-2xl font-heading text-[32px] leading-[1.08] tracking-[-0.03em] text-balance sm:text-[48px]">
          {t("marketing.cta.title")}
        </h2>
        <p className="mx-auto mt-5 max-w-xl text-[17px] text-muted-foreground">{t("marketing.cta.body")}</p>
        <div className="mt-9 flex flex-wrap justify-center gap-3">
          <PillLink href="/register">{t("marketing.cta.primary")}</PillLink>
          <PillLink href={SALES_URL} variant="outline">{t("marketing.cta.secondary")}</PillLink>
        </div>
      </div>
    </Section>
  )
}
