import { cookies } from "next/headers"

import { SiteFooter, SiteHeader } from "@/components/marketing/site-chrome"

export default async function MarketingLayout({ children }: { children: React.ReactNode }) {
  const signedIn = (await cookies()).has("spectral_token")
  return (
    <div className="flex min-h-full flex-col bg-background">
      <SiteHeader signedIn={signedIn} />
      <main className="flex-1">{children}</main>
      <SiteFooter />
    </div>
  )
}
