import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { format } from 'date-fns';
import {
  Bell,
  Calendar,
  ChevronDown,
  LogOut,
  Menu,
  Moon,
  Sun,
  UserCheck,
  CheckCheck,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { useAuth } from '../../context/AuthContext';
import { useAppData } from '../../context/AppDataContext';

interface HeaderProps {
  onOpenMobileMenu: () => void;
  onLogout: () => void;
}

const ROUTE_META: Record<string, { title: string; breadcrumb: string }> = {
  '/dashboard': { title: 'Dashboard Overview', breadcrumb: 'Operations / Overview' },
  '/agents-monitoring': {
    title: 'AI Agents Monitoring',
    breadcrumb: 'Pipeline / Live Tracking',
  },
  '/calls-management': {
    title: 'Calls Management',
    breadcrumb: 'Recordings / Search & Playback',
  },
  '/reports': {
    title: 'Reports & Analytics',
    breadcrumb: 'Reporting / Monthly & Weekly',
  },
  '/low-score-calls': {
    title: 'Low Score Calls — Quality Control',
    breadcrumb: 'Quality Control / Below 50%',
  },
};

export const Header: React.FC<HeaderProps> = ({ onOpenMobileMenu, onLogout }) => {
  const location = useLocation();
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();
  const { user } = useAuth();
  const initials = (user?.name ?? '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('');
  const { notifications, markAllNotificationsRead, markNotificationRead } = useAppData();

  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const notifRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);

  const meta = ROUTE_META[location.pathname] ?? {
    title: 'RAQEEB (رقيب)',
    breadcrumb: 'Admin Console',
  };

  const unreadCount = notifications.filter((n) => !n.read).length;

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setNotifOpen(false);
        setProfileOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  return (
    <header className="app-header sticky top-0 z-30 flex h-16 items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--surface-chrome)]/90 px-4 backdrop-blur-md sm:px-6">
      <div className="flex items-center gap-3 min-w-0">
        <button
          onClick={onOpenMobileMenu}
          className="rounded-lg p-2 text-[var(--text-600)] hover:bg-[var(--surface-muted)] lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        <div className="min-w-0">
          <p className="hidden text-[11px] font-medium text-[var(--text-500)] sm:block">
            {meta.breadcrumb}
          </p>
          <h1 className="truncate text-base font-semibold text-[var(--text-950)] sm:text-lg">
            {meta.title}
          </h1>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2 sm:gap-3">
        {/* Current Date */}
        <div className="hidden xl:flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-page)] px-3 py-1.5 text-xs font-medium text-[var(--text-700)]">
          <Calendar className="h-3.5 w-3.5 text-[var(--primary-500)]" />
          <span>{format(new Date(), 'EEE, MMM dd, yyyy')}</span>
        </div>

        {/* Theme Toggle */}
        <button
          onClick={toggleTheme}
          className="flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] text-[var(--text-700)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--primary-600)]"
          aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
          title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
        >
          {theme === 'light' ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
        </button>

        {/* Notifications */}
        <div className="relative" ref={notifRef}>
          <button
            onClick={() => setNotifOpen((o) => !o)}
            className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] text-[var(--text-700)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--primary-600)]"
            aria-label="Notifications"
          >
            <Bell className="h-4 w-4" />
            {unreadCount > 0 && (
              <span className="absolute -right-0.5 -top-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-[var(--accent-500)] text-[10px] font-bold text-white">
                {unreadCount}
              </span>
            )}
          </button>

          {notifOpen && (
            <div
              className="dropdown-enter absolute right-0 mt-2 w-80 rounded-2xl border border-[var(--border-default)] bg-[var(--surface-elevated)] p-2 shadow-xl"
              style={{ boxShadow: 'var(--shadow-elevated)' }}
            >
              <div className="flex items-center justify-between px-3 py-2 border-b border-[var(--border-subtle)]">
                <span className="text-xs font-semibold text-[var(--text-900)]">
                  Notifications ({unreadCount} unread)
                </span>
                {unreadCount > 0 && (
                  <button
                    onClick={markAllNotificationsRead}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--primary-600)] hover:underline"
                  >
                    <CheckCheck className="h-3 w-3" />
                    Mark all read
                  </button>
                )}
              </div>
              <div className="max-h-72 overflow-y-auto divide-y divide-[var(--border-subtle)]">
                {notifications.map((n) => (
                  <button
                    key={n.id}
                    onClick={() => {
                      markNotificationRead(n.id);
                      setNotifOpen(false);
                      if (n.link) navigate(n.link);
                    }}
                    className={`w-full text-left px-3 py-2.5 transition-colors hover:bg-[var(--surface-muted)] ${
                      !n.read ? 'bg-[var(--primary-50)]/50' : ''
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-[var(--text-900)]">{n.title}</span>
                      {!n.read && (
                        <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--accent-500)]" />
                      )}
                    </div>
                    <p className="mt-0.5 text-[11px] text-[var(--text-600)] line-clamp-2">
                      {n.description}
                    </p>
                    <span className="mt-1 block text-[10px] text-[var(--text-500)]">{n.timeAgo}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Admin Profile Menu */}
        <div className="relative" ref={profileRef}>
          <button
            onClick={() => setProfileOpen((o) => !o)}
            className="flex items-center gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] py-1.5 pl-2 pr-2.5 transition-colors hover:bg-[var(--surface-muted)]"
          >
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--primary-500)] text-xs font-semibold text-white">
              {initials}
            </div>
            <div className="hidden whitespace-nowrap text-left sm:block">
              <p className="text-xs font-semibold leading-none text-[var(--text-900)]">
                {user?.name ?? 'Admin'}
              </p>
              <p className="mt-0.5 text-[10px] font-medium leading-none text-[var(--primary-600)]">
                {user?.role.toUpperCase()}
              </p>
            </div>
            <ChevronDown className="h-3.5 w-3.5 text-[var(--text-500)]" />
          </button>

          {profileOpen && (
            <div
              className="dropdown-enter absolute right-0 mt-2 w-60 rounded-2xl border border-[var(--border-default)] bg-[var(--surface-elevated)] p-2 shadow-xl"
              style={{ boxShadow: 'var(--shadow-elevated)' }}
            >
              <div className="px-3 py-2 border-b border-[var(--border-subtle)]">
                <div className="flex items-center gap-2">
                  <UserCheck className="h-4 w-4 text-[var(--primary-500)]" />
                  <span className="text-xs font-semibold text-[var(--text-900)]">
                    {user?.name}
                  </span>
                </div>
                <p className="mt-0.5 text-[11px] text-[var(--text-500)]">{user?.email}</p>
                <span className="mt-1.5 inline-block rounded-md bg-[var(--primary-100)] px-2 py-0.5 text-[10px] font-semibold text-[var(--primary-700)]">
                  Role: {user?.role}
                </span>
              </div>
              <button
                onClick={onLogout}
                className="mt-1 flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-[var(--danger-fg)] hover:bg-[var(--danger-bg)]"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign out of Admin Console
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};
