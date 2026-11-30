import { NextResponse, type NextRequest } from 'next/server';

// Pages anyone can open. Everything else needs a login (the backend checks the
// session on every API call; this only sends logged-out visitors to /login).
const PUBLIC_PAGES = ['/login', '/signup', '/admin/login'];

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (PUBLIC_PAGES.includes(pathname) || request.cookies.has('jrc_session')) {
    return NextResponse.next();
  }
  const isAdminArea = pathname === '/admin' || pathname.startsWith('/admin/');
  const login = new URL(isAdminArea ? '/admin/login' : '/login', request.url);
  if (pathname !== '/' && !isAdminArea) login.searchParams.set('next', `${pathname}${search}`);
  return NextResponse.redirect(login);
}

export const config = {
  // Not the backend proxy, the PDF print pages (they use a render token), or static files.
  matcher: ['/((?!api|print|auth/callback|docs|redoc|openapi.json|_next|favicon|logo|.*\\..*).*)'],
};
