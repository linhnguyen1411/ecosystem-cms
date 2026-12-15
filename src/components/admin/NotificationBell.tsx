import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Bell } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import {
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type AppNotification,
} from '../../features/notifications/services/notificationsApi';

const POLL_MS = 45_000;

export function resolveNotificationHref(link?: string | null): string | null {
  const raw = String(link || '').trim();
  if (!raw) return null;
  const salesMatch = /^\/admin\/sales\/([^/?#]+)$/.exec(raw);
  if (salesMatch) return `/admin/sales?userId=${encodeURIComponent(salesMatch[1])}`;
  if (/^\/admin\/moderation\/[^/?#]+/.test(raw)) return '/admin/moderation';
  if (/^\/my\/properties\/[^/?#]+/.test(raw)) return '/my/properties';
  return raw;
}

function formatDate(iso?: string | null): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleString('vi-VN', { hour12: false });
}

export default function NotificationBell() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [items, setItems] = useState<AppNotification[]>([]);
  const [loading, setLoading] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  const refresh = useCallback(async () => {
    try {
      const all = await listNotifications();
      const list = Array.isArray(all) ? all : [];
      setUnread(list.filter(item => !item.is_read && !item.read_at).length);
      setItems(list.slice(0, 12));
    } catch {
      /* ignore poll errors */
    }
  }, []);

  const loadRecent = useCallback(async () => {
    setLoading(true);
    try {
      const all = await listNotifications();
      const list = Array.isArray(all) ? all : [];
      setUnread(list.filter(item => !item.is_read && !item.read_at).length);
      setItems(list.slice(0, 12));
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  useEffect(() => {
    if (!open) return;
    void loadRecent();
  }, [open, loadRecent]);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, [open]);

  const openItem = async (item: AppNotification) => {
    const isUnread = !item.is_read && !item.read_at;
    if (isUnread) {
      try {
        await markNotificationRead(item.id);
        setUnread(prev => Math.max(0, prev - 1));
        setItems(prev =>
          prev.map(row =>
            row.id === item.id
              ? { ...row, is_read: true, read_at: row.read_at || new Date().toISOString() }
              : row,
          ),
        );
      } catch {
        /* ignore */
      }
    }
    setOpen(false);
    const href = resolveNotificationHref(item.link);
    if (href) navigate(href);
  };

  const markAll = async () => {
    try {
      await markAllNotificationsRead();
      setUnread(0);
      const now = new Date().toISOString();
      setItems(prev => prev.map(item => ({ ...item, is_read: true, read_at: item.read_at || now })));
    } catch {
      /* ignore */
    }
  };

  return (
    <div className="relative" ref={rootRef}>
      <button
        type="button"
        onClick={() => setOpen(prev => !prev)}
        className="relative flex h-11 w-11 items-center justify-center rounded-lg border border-transparent text-slate-400 transition-all hover:border-slate-800 hover:bg-slate-900 hover:text-white"
        aria-label="Thông báo"
        title="Thông báo"
      >
        <Bell className="w-4 h-4" />
        {unread > 0 && (
          <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-rose-600 text-[10px] font-bold text-white flex items-center justify-center">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 mt-2 w-[min(100vw-1.5rem,22rem)] rounded-xl border border-slate-800 bg-slate-950 shadow-2xl z-50 overflow-hidden">
          <div className="flex items-center justify-between px-3 py-2 border-b border-slate-900">
            <span className="text-xs font-bold text-slate-300 uppercase tracking-wide">
              Thông báo
            </span>
            <div className="flex items-center gap-2">
              {unread > 0 && (
                <button
                  type="button"
                  onClick={() => void markAll()}
                  className="text-[11px] text-rose-400 hover:text-rose-300 font-semibold"
                >
                  Đọc hết
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  navigate('/my/profile');
                }}
                className="text-[11px] text-slate-500 hover:text-slate-300"
              >
                Hồ sơ
              </button>
            </div>
          </div>

          <div className="max-h-80 overflow-y-auto app-scroll">
            {loading && items.length === 0 ? (
              <p className="p-4 text-xs text-slate-500">Đang tải…</p>
            ) : items.length === 0 ? (
              <p className="p-4 text-xs text-slate-500">Chưa có thông báo.</p>
            ) : (
              <ul>
                {items.map(item => {
                  const isUnread = !item.is_read && !item.read_at;
                  return (
                    <li key={item.id} className="border-t border-slate-900/80 first:border-t-0">
                      <button
                        type="button"
                        onClick={() => void openItem(item)}
                        className={`w-full text-left px-3 py-2.5 hover:bg-slate-900/70 transition-colors ${
                          isUnread ? 'bg-rose-950/20' : ''
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <p
                            className={`text-xs leading-snug ${
                              isUnread ? 'text-white font-semibold' : 'text-slate-300'
                            }`}
                          >
                            {item.title}
                          </p>
                          {isUnread && (
                            <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-rose-500" />
                          )}
                        </div>
                        {item.body && (
                          <p className="mt-0.5 text-[11px] text-slate-500 line-clamp-2">{item.body}</p>
                        )}
                        <p className="mt-1 text-[10px] text-slate-600">
                          {item.type ? `${item.type} · ` : ''}
                          {formatDate(item.created_at)}
                        </p>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
