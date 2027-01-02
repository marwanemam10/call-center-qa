import React, { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  Cpu,
  PhoneCall,
  FileBarChart2,
  AlertTriangle,
  Settings,
  LogOut,
  ChevronLeft,
  ChevronRight,
  X,
} from 'lucide-react';
import { fetchLowScoreSummary } from '../../api/calls';
import { HeadsetMark } from '../common/Headset';
import { Logo } from '../common/Logo';

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onOpenSettings: () => void;
  onLogout: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  onOpenSettings,
  onLogout,
}) => {
  const [lowScoreCount, setLowScoreCount] = useState(0);

  useEffect(() => {
    // The badge is a hint only; without it the navigation still works.
    fetchLowScoreSummary().then(
      (summary) => setLowScoreCount(summary.total),
      () => {}
    );
  }, []);

  const navItems = [
    { to: '/dashboard', label: 'Overview', icon: LayoutDashboard },
    { to: '/agents-monitoring', label: 'Agents Monitoring', icon: Cpu },
    { to: '/calls-management', label: 'Calls Management', icon: PhoneCall },
    { to: '/reports', label: 'Reports & Analytics', icon: FileBarChart2 },
    {
      to: '/low-score-calls',
      label: 'Low Score Calls',
      icon: AlertTriangle,
      badge: lowScoreCount > 0 ? lowScoreCount : undefined,
    },
  ];

  const renderNavContent = (isMobile: boolean) => {
    const isCompact = !isMobile && collapsed;

    return (
      <div className="app-sidebar flex h-full flex-col justify-between bg-[var(--surface-chrome)] border-r border-[var(--border-subtle)]">
        {/* Top Logo */}
        <div>
          <div
            className={`flex h-16 items-center border-b border-[var(--border-subtle)] px-4 ${
              isCompact ? 'justify-center' : 'justify-between'
            }`}
          >
            {isCompact ? (
              <HeadsetMark className="h-8 w-8 shrink-0 text-white" />
            ) : (
              <div className="flex min-w-0 items-center gap-2.5 overflow-hidden">
                <Logo variant="light" className="h-12 w-auto shrink-0" />
                <span className="min-w-0 text-[11px] font-medium leading-tight text-[var(--text-500)]">
                  Call Quality Ops
                </span>
              </div>
            )}

            {isMobile && (
              <button
                onClick={onCloseMobile}
                className="rounded-lg p-1.5 text-[var(--text-500)] hover:bg-[var(--surface-muted)]"
                aria-label="Close navigation menu"
              >
                <X className="h-5 w-5" />
              </button>
            )}
            {!isMobile && !isCompact && (
              <button
                onClick={onToggleCollapse}
                className="ml-2 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[var(--border-subtle)] text-[var(--text-500)] transition-colors hover:bg-[var(--surface-muted)] hover:text-[var(--text-900)]"
                aria-label="Collapse sidebar"
                title="Collapse sidebar"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
            )}
          </div>

          {isCompact && (
            <div className="flex justify-center pt-3">
              <button
                onClick={onToggleCollapse}
                className="flex h-7 w-7 items-center justify-center rounded-lg border border-[var(--border-subtle)] text-[var(--text-500)] transition-colors hover:bg-[var(--surface-muted)] hover:text-[var(--text-900)]"
                aria-label="Expand sidebar"
                title="Expand sidebar"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          )}

          {/* Primary Nav */}
          <nav className="mt-4 space-y-1 px-2.5" aria-label="Main navigation">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={isMobile ? onCloseMobile : undefined}
                  title={isCompact ? item.label : undefined}
                  className={({ isActive }) =>
                    `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
                      isCompact ? 'justify-center' : ''
                    } ${
                      isActive
                        ? 'nav-active bg-[var(--nav-active-bg)] text-[var(--nav-active-fg)]'
                        : 'text-[var(--text-700)] hover:bg-[var(--surface-hover)] hover:text-[var(--text-950)]'
                    }`
                  }
                >
                  {({ isActive }) => (
                    <>
                      <Icon
                        className={`h-4.5 w-4.5 shrink-0 ${
                          isActive
                            ? 'text-[var(--nav-active-icon)]'
                            : 'text-[var(--text-500)] group-hover:text-[var(--primary-600)]'
                        }`}
                      />
                      {!isCompact && <span className="flex-1 truncate">{item.label}</span>}
                      {!isCompact && item.badge !== undefined && (
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            isActive
                              ? 'bg-[#340A0E] text-[#f2f2f2]'
                              : 'bg-[var(--danger-bg)] text-[var(--danger-fg)]'
                          }`}
                        >
                          {item.badge}
                        </span>
                      )}
                    </>
                  )}
                </NavLink>
              );
            })}
          </nav>
        </div>

        {/* Bottom Actions */}
        <div className="border-t border-[var(--border-subtle)] p-2.5 space-y-1">
          <button
            onClick={() => {
              onOpenSettings();
              if (isMobile) onCloseMobile();
            }}
            title={isCompact ? 'Settings' : undefined}
            className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-[var(--text-700)] transition-colors hover:bg-[var(--surface-muted)] hover:text-[var(--text-900)] ${
              isCompact ? 'justify-center' : ''
            }`}
          >
            <Settings className="h-4.5 w-4.5 shrink-0 text-[var(--text-500)]" />
            {!isCompact && <span>Settings</span>}
          </button>

          <button
            onClick={onLogout}
            title={isCompact ? 'Logout' : undefined}
            className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-[var(--text-700)] transition-colors hover:bg-[var(--surface-hover)] hover:text-[var(--text-950)] ${
              isCompact ? 'justify-center' : ''
            }`}
          >
            <LogOut className="h-4.5 w-4.5 shrink-0" />
            {!isCompact && <span>Logout</span>}
          </button>
        </div>
      </div>
    );
  };

  return (
    <>
      {/* Desktop Fixed Sidebar */}
      <aside
        className={`hidden lg:block shrink-0 transition-all duration-200 ${
          collapsed ? 'w-[72px]' : 'w-64'
        }`}
      >
        <div className="sticky top-0 h-screen">{renderNavContent(false)}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/50 backdrop-blur-xs" onClick={onCloseMobile} />
          <div className="relative z-10 h-full w-64">{renderNavContent(true)}</div>
        </div>
      )}
    </>
  );
};
