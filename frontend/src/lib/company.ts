"use client"

import useSWR from "swr"

import { useI18n } from "@/i18n/provider"
import { fetcher, type User } from "@/lib/api"

export const ME_KEY = "/api/auth/me"

export function useMe() {
  return useSWR<User>(ME_KEY, fetcher)
}

export function useCompany() {
  return useMe().data?.company ?? null
}

/** Purpose label: the company's own wording for custom categories, else the translated preset. */
export function usePurposeLabel() {
  const { tl } = useI18n()
  const company = useCompany()
  return (key: string | null | undefined) => company?.categories.find((c) => c.key === key)?.label ?? tl("purpose", key)
}
