import { getDictionary } from "@/i18n/server"
import { cookies } from "next/headers"

import { Landing } from "@/components/marketing/landing"

export async function generateMetadata() {
  const { platform } = await getDictionary()
  return { title: { absolute: "Spectral · " + platform.welcomeTitle }, description: platform.welcomeDescription }
}

export default async function WelcomePage() {
  return <Landing signedIn={(await cookies()).has("spectral_token")} />
}
