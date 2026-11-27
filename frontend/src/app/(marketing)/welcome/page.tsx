import { cookies } from "next/headers"

import { Landing } from "@/components/marketing/landing"

export const metadata = {
  title: { absolute: "Spectral · Call transcription for Algerian call centers" },
  description: "Transcribe call-center conversations in Darija, French and Arabic, and turn each one into a ticket.",
}

export default async function WelcomePage() {
  return <Landing signedIn={(await cookies()).has("spectral_token")} />
}
