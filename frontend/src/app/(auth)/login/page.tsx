import { getDictionary } from "@/i18n/server"
import { Suspense } from "react"

import { AuthForm } from "@/components/auth-form"

export async function generateMetadata() {
  const { platform } = await getDictionary()
  return { title: platform.loginTitle }
}

export default function LoginPage() {
  return (
    <Suspense>
      <AuthForm mode="login" />
    </Suspense>
  )
}
