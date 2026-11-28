import { getDictionary } from "@/i18n/server"
import { PricingPage } from "@/components/marketing/pricing-page"

export async function generateMetadata() {
  const { platform } = await getDictionary()
  return { title: platform.pricingTitle, description: platform.pricingDescription }
}

export default function Page() {
  return <PricingPage />
}
