import { cn } from "@/lib/utils"

/** Spectral mark: five bars of a voice spectrum, tallest at the centre. */
export function SpectralMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden className={cn("size-5", className)}>
      <rect x="1" y="7.5" width="2.4" height="5" rx="1.2" />
      <rect x="5" y="4.5" width="2.4" height="11" rx="1.2" />
      <rect x="8.8" y="1.5" width="2.4" height="17" rx="1.2" />
      <rect x="12.6" y="5.5" width="2.4" height="9" rx="1.2" />
      <rect x="16.6" y="8.5" width="2.4" height="3" rx="1.2" />
    </svg>
  )
}

export function SpectralLogo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-foreground", className)}>
      <SpectralMark className="size-[18px]" />
      <span className="font-heading text-[17px] font-medium tracking-[-0.02em]">Spectral</span>
    </span>
  )
}
