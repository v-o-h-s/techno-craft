import { NextResponse, type NextRequest } from "next/server"

const AUTH = ["/login", "/register"]
// The public site: open to everyone, signed in or not.
const MARKETING = ["/welcome", "/pricing"]

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl
  const signedIn = request.cookies.has("spectral_token")
  const isAuth = AUTH.some((p) => pathname.startsWith(p))

  if (MARKETING.some((p) => pathname.startsWith(p))) return NextResponse.next()
  // Visitors see the landing page at the root; signed-in users get the app there.
  if (!signedIn && pathname === "/") return NextResponse.rewrite(new URL("/welcome", request.url))
  if (!signedIn && !isAuth) {
    const url = new URL("/login", request.url)
    url.searchParams.set("next", pathname + search)
    return NextResponse.redirect(url)
  }
  if (signedIn && isAuth) return NextResponse.redirect(new URL("/", request.url))
  return NextResponse.next()
}

export const config = {
  matcher: ["/((?!api|v1|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|ico|webp)$).*)"],
}
