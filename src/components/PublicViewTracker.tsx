import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import { trackPageView } from '../leadGen/analytics';

const PORTAL_PATH_PREFIXES = ['/admin', '/my', '/dashboard', '/dang-nhap', '/dang-ky', '/login', '/register'];

function isPortalPath(pathname: string) {
  return PORTAL_PATH_PREFIXES.some(prefix => pathname === prefix || pathname.startsWith(`${prefix}/`));
}

export default function PublicViewTracker() {
  const { pathname } = useLocation();
  const lastPathRef = useRef('');

  useEffect(() => {
    if (isPortalPath(pathname)) return;
    if (lastPathRef.current === pathname) return;
    lastPathRef.current = pathname;
    trackPageView(pathname);
  }, [pathname]);

  return null;
}
