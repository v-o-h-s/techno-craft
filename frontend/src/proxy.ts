import { NextResponse, type NextRequest } from "next/server"

const PUBLIC = ["/login", "/register"]

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl
  const signedIn = request.cookies.has("spectral_token")
  const isPublic = PUBLIC.some((p) => pathname.startsWith(p))

  if (!signedIn && !isPublic) {
    const url = new URL("/login", request.url)
    if (pathname !== "/") url.searchParams.set("next", pathname + search)
    return NextResponse.redirect(url)
  }
  if (signedIn && isPublic) return NextResponse.redirect(new URL("/", request.url))
  return NextResponse.next()
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|ico|webp)$).*)"],
}
