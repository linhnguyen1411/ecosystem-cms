import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { ChevronDown, LayoutDashboard, LogIn, Menu, Phone, Plus, Search, X } from 'lucide-react';

import type { AuthUser } from '../../types';
import { getAuthToken, getCurrentUser } from '../../services/api';
import { isUserSuperAdmin } from '../../app/navigation/sidebarConfig';

import {
  MENU_CTA,
  MENU_HOTLINE,
  PRIMARY_MENU,
  isMenuLinkActive,
  resolveMenu,
  type MenuCounts,
  type MenuItem,
  type MenuLink,
} from '../../seo/menuConfig';
import { CONTACT } from '../../seo/siteConfig';
import {
  trackGa4Event,
  trackMenuClick,
  trackPhoneClick,
  trackPostListingClick,
  trackZaloClick,
} from '../../leadGen/analytics';
import SiteLogo from './SiteLogo';

let countsCache: MenuCounts | undefined;
let countsPromise: Promise<void> | null = null;

function useMenuCounts(): MenuCounts | undefined {
  const [counts, setCounts] = useState<MenuCounts | undefined>(countsCache);

  useEffect(() => {
    if (countsCache) {
      setCounts(countsCache);
      return;
    }
    if (!countsPromise) {
      countsPromise = fetch('/api/public/menu-counts')
        .then(response => response.json())
        .then(json => {
          if (json?.data?.counts) countsCache = json.data as MenuCounts;
        })
        .catch(() => undefined);
    }
    let cancelled = false;
    countsPromise.then(() => {
      if (!cancelled && countsCache) setCounts(countsCache);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  return counts;
}

function menuPanelWidth(columns: number) {
  if (columns >= 4) return 'w-[min(94vw,58rem)]';
  if (columns === 3) return 'w-[min(94vw,48rem)]';
  return 'w-[min(94vw,34rem)]';
}

function usePublicAuthUser(pathname: string) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [checked, setChecked] = useState(() => !getAuthToken());

  useEffect(() => {
    let cancelled = false;
    const hasToken = Boolean(getAuthToken());
    if (!hasToken) {
      setUser(null);
      setChecked(true);
      return;
    }
    setChecked(false);
    getCurrentUser()
      .then(current => {
        if (cancelled) return;
        setUser(current);
        setChecked(true);
      })
      .catch(() => {
        if (cancelled) return;
        setUser(null);
        setChecked(true);
      });
    return () => {
      cancelled = true;
    };
  }, [pathname]);

  useEffect(() => {
    const onAuthChange = () => {
      if (!getAuthToken()) {
        setUser(null);
        setChecked(true);
        return;
      }
      setChecked(false);
      getCurrentUser()
        .then(current => {
          setUser(current);
          setChecked(true);
        })
        .catch(() => {
          setUser(null);
          setChecked(true);
        });
    };
    window.addEventListener('real-estate-auth-change', onAuthChange);
    return () => window.removeEventListener('real-estate-auth-change', onAuthChange);
  }, []);

  const dashboardHref = user && isUserSuperAdmin(user) ? '/admin/dashboard' : '/my/dashboard';
  return { user, checked, dashboardHref };
}

function DesktopMenuItem({
  item,
  openId,
  setOpenId,
}: {
  item: MenuItem;
  openId: string | null;
  setOpenId: (id: string | null) => void;
}) {
  const location = useLocation();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const openedByRef = useRef<'hover' | 'click'>('hover');
  const isOpen = openId === item.id;
  const active = isMenuLinkActive(location.pathname, item);
  const columns = item.columns || [];

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpenId(null);
        triggerRef.current?.focus();
      }
    };
    const onPointerDown = (event: PointerEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) setOpenId(null);
    };
    document.addEventListener('keydown', onKeyDown);
    document.addEventListener('pointerdown', onPointerDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('pointerdown', onPointerDown);
    };
  }, [isOpen, setOpenId]);

  const linkHref = (link: MenuLink) => link.href;
  const onLinkClick = (link: MenuLink) => {
    trackMenuClick({ label: link.label, href: linkHref(link), placement: 'desktop', parent: item.label });
    setOpenId(null);
  };

  if (!columns.length) {
    return (
      <Link
        to={item.href}
        aria-current={active ? 'page' : undefined}
        onClick={() => trackMenuClick({ label: item.label, href: item.href, placement: 'desktop' })}
        className={`flex min-h-10 items-center whitespace-nowrap rounded-lg px-2 text-[13px] font-semibold transition-colors ${
          active ? 'text-invest-blue' : 'text-invest-text hover:text-invest-blue'
        }`}
      >
        <span className={active ? 'border-b-2 border-invest-gold pb-0.5' : ''}>{item.label}</span>
      </Link>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`relative ${isOpen ? 'z-50' : ''}`}
      onMouseEnter={() => {
        if (!window.matchMedia?.('(hover: hover)').matches) return;
        openedByRef.current = 'hover';
        setOpenId(item.id);
      }}
      onMouseLeave={() => {
        if (!window.matchMedia?.('(hover: hover)').matches) return;
        setOpenId(null);
      }}
      onBlur={event => {
        if (!containerRef.current?.contains(event.relatedTarget as Node)) setOpenId(null);
      }}
    >
      <button
        ref={triggerRef}
        type="button"
        className={`flex min-h-10 items-center gap-1 whitespace-nowrap rounded-lg px-2 text-[13px] font-semibold transition-colors ${
          active ? 'text-invest-blue' : 'text-invest-text hover:text-invest-blue'
        }`}
        aria-expanded={isOpen}
        aria-haspopup="true"
        aria-controls={`menu-panel-${item.id}`}
        aria-current={active ? 'page' : undefined}
        onClick={() => {
          if (isOpen && openedByRef.current === 'click') {
            openedByRef.current = 'hover';
            setOpenId(null);
            return;
          }
          openedByRef.current = 'click';
          setOpenId(item.id);
        }}
        onKeyDown={event => {
          if (event.key === 'ArrowDown') {
            event.preventDefault();
            setOpenId(item.id);
            requestAnimationFrame(() => {
              containerRef.current?.querySelector<HTMLAnchorElement>('[data-menu-link]')?.focus();
            });
          }
        }}
      >
        <span className={active ? 'border-b-2 border-invest-gold pb-0.5' : ''}>{item.label}</span>
        <ChevronDown
          className={`h-3.5 w-3.5 opacity-70 transition-transform ${isOpen ? 'rotate-180' : ''}`}
          aria-hidden
        />
      </button>

      {isOpen ? (
        <div
          id={`menu-panel-${item.id}`}
          className={`absolute top-full z-50 pt-3 ${
            item.align === 'right' || columns.length >= 4 ? 'right-0' : 'left-0'
          }`}
        >
          <div className={`${menuPanelWidth(columns.length)} max-w-[calc(100vw-1rem)] rounded-2xl border border-invest-border bg-white p-5 shadow-xl`}>
            <div className={`grid gap-6 sm:grid-cols-2 ${columns.length >= 4 ? 'lg:grid-cols-4' : ''}`}>
              {columns.map(column => (
                <div key={column.title} className="min-w-0">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-slate-400">{column.title}</p>
                  <ul className="mt-2 space-y-0.5">
                    {column.links.map(link => (
                      <li key={`${column.title}-${link.href}-${link.label}`}>
                        <Link
                          data-menu-link
                          to={link.href}
                          onClick={() => onLinkClick(link)}
                          className="block rounded-lg px-2 py-2 text-[13px] font-semibold leading-snug text-invest-text transition-colors hover:bg-invest-blue-muted hover:text-invest-blue focus-visible:bg-invest-blue-muted focus-visible:text-invest-blue focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-invest-blue"
                        >
                          {link.label}
                          {link.description ? (
                            <span className="mt-0.5 block text-[11px] font-medium text-slate-400">{link.description}</span>
                          ) : null}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function MobileMenuLink({
  link,
  parent,
  onNavigate,
}: {
  link: MenuLink;
  parent?: string;
  onNavigate: () => void;
}) {
  return (
    <Link
      to={link.href}
      onClick={() => {
        trackMenuClick({ label: link.label, href: link.href, placement: 'mobile', parent });
        onNavigate();
      }}
      className="flex min-h-11 items-center rounded-lg px-3 text-sm font-semibold text-invest-text hover:bg-invest-blue-muted hover:text-invest-blue"
    >
      {link.label}
    </Link>
  );
}

function MobileMenu({ onNavigate }: { onNavigate: () => void }) {
  const counts = useMenuCounts();
  const menu = resolveMenu(PRIMARY_MENU, counts);

  return (
    <nav aria-label="Menu chính" className="grid gap-1">
      {menu.map(item => {
        const columns = (item.columns || []).filter(column => column.links.length);
        if (!columns.length) {
          return <MobileMenuLink key={item.id} link={item} onNavigate={onNavigate} />;
        }
        return (
          <details key={item.id} className="group rounded-lg border border-invest-border/70">
            <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 rounded-lg px-3 text-sm font-semibold text-invest-text [&::-webkit-details-marker]:hidden">
              {item.label}
              <ChevronDown className="h-4 w-4 shrink-0 text-slate-400 transition-transform group-open:rotate-180" aria-hidden />
            </summary>
            <div className="border-t border-invest-border/70 pb-1">
              <MobileMenuLink link={{ label: `Tổng quan ${item.label}`, href: item.href }} onNavigate={onNavigate} />
              {columns.map(column => (
                <div key={column.title} className="px-1 py-1">
                  <p className="px-2 py-1 text-[11px] font-bold uppercase tracking-wide text-slate-400">
                    {column.title}
                  </p>
                  {column.links.map(link => (
                    <MobileMenuLink
                      key={`${column.title}-${link.href}-${link.label}`}
                      link={link}
                      parent={item.label}
                      onNavigate={onNavigate}
                    />
                  ))}
                </div>
              ))}
            </div>
          </details>
        );
      })}
    </nav>
  );
}

export default function PublicHeader() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState('');
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const urlQuery = searchParams.get('q') || '';
  const counts = useMenuCounts();
  const desktopMenu = resolveMenu(PRIMARY_MENU, counts);
  const { user: authUser, checked: authChecked, dashboardHref } = usePublicAuthUser(location.pathname);

  useEffect(() => {
    setMobileMenuOpen(false);
    setOpenId(null);
    setSearchOpen(false);
  }, [location.pathname]);

  // Keep the header box in sync when listing pages change q (e.g. "Xóa bộ lọc").
  useEffect(() => {
    setQuery(urlQuery);
  }, [urlQuery, location.pathname]);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    document.body.classList.add('mobile-menu-open');
    return () => document.body.classList.remove('mobile-menu-open');
  }, [mobileMenuOpen]);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileMenuOpen(false);
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [mobileMenuOpen]);

  const submitSearch = (event: FormEvent) => {
    event.preventDefault();
    const value = query.trim();
    if (!value) return;
    trackGa4Event('search_submit', { query: value, placement: 'header' });
    setSearchOpen(false);
    setMobileMenuOpen(false);
    navigate(`/bat-dong-san?q=${encodeURIComponent(value)}`);
  };

  const postListing = (source: 'header' | 'mobile') => {
    trackPostListingClick(source);
  };

  return (
    <header className="public-header">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-[60] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-bold focus:text-invest-blue"
      >
        Bỏ qua điều hướng
      </a>

      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-3 py-2.5 sm:px-4">
        <SiteLogo
          imageClassName="h-9 w-auto max-w-[92px] object-contain sm:max-w-[132px]"
          nameClassName="hidden min-[420px]:inline text-sm font-extrabold tracking-wide text-invest-text"
        />

        <div className="hidden min-w-0 flex-1 justify-center xl:flex">
          <nav aria-label="Menu chính" className="flex flex-nowrap items-center gap-0 whitespace-nowrap">
            {desktopMenu.map(item => (
              <DesktopMenuItem key={item.id} item={item} openId={openId} setOpenId={setOpenId} />
            ))}
          </nav>
        </div>

        <div className="hidden shrink-0 items-center gap-1.5 xl:flex">
          <form onSubmit={submitSearch} className="hidden items-center min-[1360px]:flex">
            <label className="sr-only" htmlFor="header-search">Tìm nhà đất</label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
              <input
                id="header-search"
                type="search"
                value={query}
                onChange={event => setQuery(event.target.value)}
                placeholder="Tìm nhà đất…"
                className="h-9 w-44 rounded-lg border border-invest-border bg-white pl-8 pr-2 text-xs font-medium text-invest-text placeholder:text-slate-400 focus:border-invest-blue focus:outline-none focus:ring-2 focus:ring-invest-blue/20 2xl:w-60"
              />
            </div>
          </form>
          <button
            type="button"
            onClick={() => setSearchOpen(value => !value)}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-invest-border text-invest-text hover:border-invest-blue hover:text-invest-blue min-[1360px]:hidden"
            aria-label="Tìm kiếm bất động sản"
            aria-expanded={searchOpen}
          >
            <Search className="h-4 w-4" />
          </button>
          <a
            href={`tel:${MENU_HOTLINE.tel}`}
            onClick={() => trackPhoneClick('header')}
            className="flex min-h-9 items-center gap-1.5 rounded-lg px-2 text-xs font-bold text-invest-text hover:text-invest-blue"
            aria-label={`Gọi hotline ${MENU_HOTLINE.label}`}
          >
            <Phone className="h-4 w-4 text-invest-blue" aria-hidden />
            <span className="hidden 2xl:inline">{MENU_HOTLINE.label}</span>
          </a>
          <a
            href={CONTACT.zalo}
            target="_blank"
            rel="noreferrer"
            onClick={() => trackZaloClick('header')}
            className="flex min-h-9 items-center rounded-lg border border-invest-border px-2.5 text-xs font-bold text-invest-text hover:border-invest-blue hover:text-invest-blue"
          >
            Zalo
          </a>
          {authUser ? (
            <Link
              to={dashboardHref}
              className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-lg border border-invest-border px-2.5 text-xs font-semibold text-invest-text hover:border-invest-blue hover:text-invest-blue"
            >
              <LayoutDashboard className="h-4 w-4" aria-hidden />
              <span>Quản trị</span>
            </Link>
          ) : authChecked ? (
            <Link
              to="/dang-nhap"
              className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-lg border border-invest-border px-2.5 text-xs font-semibold text-invest-text hover:border-invest-blue hover:text-invest-blue"
            >
              <LogIn className="h-4 w-4" aria-hidden />
              <span>Đăng nhập</span>
            </Link>
          ) : null}
          <Link
            to={MENU_CTA.href}
            onClick={() => postListing('header')}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-invest-cta px-3 text-xs font-bold text-white shadow-sm transition-colors hover:bg-invest-cta-hover"
          >
            <Plus className="h-4 w-4" aria-hidden />
            {MENU_CTA.label}
          </Link>
        </div>

        <div className="flex items-center gap-1 xl:hidden">
          <Link
            to={MENU_CTA.href}
            onClick={() => postListing('mobile')}
            className="flex h-11 shrink-0 items-center gap-1 rounded-lg bg-invest-cta px-2.5 text-xs font-bold text-white"
          >
            <Plus className="h-4 w-4" aria-hidden />
            <span className="max-[340px]:hidden">Đăng tin</span>
          </Link>
          <a
            href={`tel:${MENU_HOTLINE.tel}`}
            onClick={() => trackPhoneClick('header_mobile')}
            className="flex h-11 w-11 min-w-11 shrink-0 items-center justify-center rounded-lg border border-invest-border text-invest-blue"
            aria-label={`Gọi hotline ${MENU_HOTLINE.label}`}
          >
            <Phone className="h-5 w-5" />
          </a>
          <a
            href={CONTACT.zalo}
            target="_blank"
            rel="noreferrer"
            onClick={() => trackZaloClick('header_mobile')}
            className="flex h-11 min-w-11 shrink-0 items-center justify-center rounded-lg border border-invest-border px-1.5 text-xs font-bold text-invest-blue"
            aria-label="Mở Zalo"
          >
            Zalo
          </a>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(value => !value)}
            className="flex h-11 w-11 min-w-11 shrink-0 items-center justify-center rounded-lg border border-invest-border text-invest-text"
            aria-label={mobileMenuOpen ? 'Đóng menu' : 'Mở menu'}
            aria-expanded={mobileMenuOpen}
            aria-controls="mobile-menu-panel"
          >
            {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {searchOpen ? (
        <form onSubmit={submitSearch} className="border-t border-invest-border px-4 py-2 min-[1360px]:hidden">
          <label className="sr-only" htmlFor="header-search-mobile">Tìm nhà đất</label>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
            <input
              id="header-search-mobile"
              type="search"
              value={query}
              onChange={event => setQuery(event.target.value)}
              placeholder="Tìm theo đường, dự án, khu vực…"
              className="h-11 w-full rounded-lg border border-invest-border bg-white pl-9 pr-3 text-sm focus:border-invest-blue focus:outline-none focus:ring-2 focus:ring-invest-blue/20"
            />
          </div>
        </form>
      ) : null}

      {mobileMenuOpen ? (
        <div
          id="mobile-menu-panel"
          data-mobile-menu="true"
          className="max-h-[calc(100dvh-3.75rem)] space-y-2 overflow-y-auto border-t border-invest-border px-4 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] xl:hidden"
        >
          <form onSubmit={submitSearch} className="flex gap-2">
            <label className="sr-only" htmlFor="mobile-menu-search">Tìm nhà đất</label>
            <div className="relative min-w-0 flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
              <input
                id="mobile-menu-search"
                type="search"
                value={query}
                onChange={event => setQuery(event.target.value)}
                placeholder="Tìm nhà đất…"
                className="h-11 w-full rounded-lg border border-invest-border bg-white pl-9 pr-3 text-sm focus:border-invest-blue focus:outline-none focus:ring-2 focus:ring-invest-blue/20"
              />
            </div>
            <button type="submit" className="btn-cta min-h-11 px-4 text-sm">
              Tìm
            </button>
          </form>

          <div className="grid grid-cols-3 gap-2">
            <a
              href={`tel:${MENU_HOTLINE.tel}`}
              onClick={() => trackPhoneClick('mobile_menu')}
              className="flex min-h-11 items-center justify-center gap-1.5 rounded-lg border border-invest-border text-xs font-bold text-invest-text"
            >
              <Phone className="h-4 w-4 text-invest-blue" aria-hidden />
              Gọi
            </a>
            <a
              href={CONTACT.zalo}
              target="_blank"
              rel="noreferrer"
              onClick={() => trackZaloClick('mobile_menu')}
              className="flex min-h-11 items-center justify-center rounded-lg border border-invest-border text-xs font-bold text-invest-text"
            >
              Zalo
            </a>
            <Link
              to={MENU_CTA.href}
              onClick={() => {
                postListing('mobile');
                setMobileMenuOpen(false);
              }}
              className="flex min-h-11 items-center justify-center gap-1 rounded-lg bg-invest-cta text-xs font-bold text-white"
            >
              <Plus className="h-4 w-4" aria-hidden />
              Đăng tin
            </Link>
          </div>

          <MobileMenu onNavigate={() => setMobileMenuOpen(false)} />

          {authUser ? (
            <div className="grid grid-cols-1 gap-2 border-t border-invest-border pt-2">
              <Link
                to={dashboardHref}
                onClick={() => setMobileMenuOpen(false)}
                className="flex min-h-11 items-center justify-center gap-1.5 rounded-lg bg-invest-blue text-xs font-semibold text-white"
              >
                <LayoutDashboard className="h-4 w-4" aria-hidden />
                Vào quản trị
              </Link>
            </div>
          ) : authChecked ? (
            <div className="grid grid-cols-2 gap-2 border-t border-invest-border pt-2">
              <Link
                to="/dang-nhap"
                onClick={() => setMobileMenuOpen(false)}
                className="flex min-h-11 items-center justify-center gap-1.5 rounded-lg border border-invest-border text-xs font-semibold text-invest-text"
              >
                <LogIn className="h-4 w-4" aria-hidden />
                Đăng nhập
              </Link>
              <Link
                to="/dang-nhap?mode=register"
                onClick={() => setMobileMenuOpen(false)}
                className="flex min-h-11 items-center justify-center rounded-lg bg-invest-blue text-xs font-semibold text-white"
              >
                Đăng ký
              </Link>
            </div>
          ) : null}
        </div>
      ) : null}
    </header>
  );
}
