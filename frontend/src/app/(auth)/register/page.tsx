import { getDictionary } from "@/i18n/server"
import { Suspense } from "react"

import { AuthForm } from "@/components/auth-form"

export async function generateMetadata() {
  const { platform } = await getDictionary()
  return { title: platform.registerTitle }
}

export default function RegisterPage() {
  return (
    <Suspense>
      <AuthForm mode="register" />
    </Suspense>
  )
}
