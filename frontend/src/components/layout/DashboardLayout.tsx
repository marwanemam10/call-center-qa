import React, { useCallback, useRef, useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { useAuth } from '../../context/AuthContext';
import { useTheme } from '../../context/ThemeContext';
import { useToast } from '../../context/ToastContext';
import { X, Sun, Moon, Sliders } from 'lucide-react';
import { useEscapeKey } from '../../hooks/useEscapeKey';
import { useDashboardMotion } from '../../hooks/useDashboardMotion';

export const DashboardLayout: React.FC = () => {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const { logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const { addToast } = useToast();
  const navigate = useNavigate();
  const closeSettings = useCallback(() => setSettingsOpen(false), []);
  const location = useLocation();
  const mainRef = useRef<HTMLElement>(null);
  useDashboardMotion(mainRef, location.pathname);
  useEscapeKey(settingsOpen, closeSettings);

  const handleLogout = () => {
    logout();
    addToast({
      title: 'Signed out',
      description: 'You have been logged out of the administrator console.',
      type: 'info',
    });
    navigate('/login');
  };

  return (
    <div className="flex min-h-screen bg-[var(--surface-page)] text-[var(--text-900)]">
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((c) => !c)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        onOpenSettings={() => setSettingsOpen(true)}
        onLogout={handleLogout}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Header onOpenMobileMenu={() => setMobileOpen(true)} onLogout={handleLogout} />
        <main ref={mainRef} className="flex-1 p-4 sm:p-6">
          {/* key: replay the page entrance animation on every navigation */}
          <div key={location.pathname} className="page-enter mx-auto max-w-[1440px]">
            <Outlet />
          </div>
        </main>
      </div>

      {/* General UI Settings Modal */}
      {settingsOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
          onClick={() => setSettingsOpen(false)}
          role="dialog"
          aria-modal="true"
        >
          <div
            className="w-full max-w-md rounded-2xl border border-[var(--border-default)] bg-[var(--surface-card)] p-6 shadow-xl"
            style={{ boxShadow: 'var(--shadow-elevated)' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-3">
              <div className="flex items-center gap-2">
                <Sliders className="h-4.5 w-4.5 text-[var(--primary-500)]" />
                <h2 className="text-base font-semibold text-[var(--text-900)]">
                  Display Preferences
                </h2>
              </div>
              <button
                onClick={() => setSettingsOpen(false)}
                className="rounded-lg p-1 text-[var(--text-500)] hover:bg-[var(--surface-muted)]"
                aria-label="Close settings"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-4 space-y-4">
              <div>
                <label className="text-xs font-semibold text-[var(--text-500)]">
                  Interface Theme
                </label>
                <div className="mt-2 grid grid-cols-2 gap-3">
                  <button
                    onClick={() => setTheme('light')}
                    className={`flex items-center justify-center gap-2 rounded-xl border p-3 text-sm font-medium transition-colors ${
                      theme === 'light'
                        ? 'border-[var(--primary-500)] bg-[var(--primary-50)] text-[var(--primary-700)]'
                        : 'border-[var(--border-subtle)] text-[var(--text-700)] hover:bg-[var(--surface-muted)]'
                    }`}
                  >
                    <Sun className="h-4 w-4" />
                    Light Mode
                  </button>
                  <button
                    onClick={() => setTheme('dark')}
                    className={`flex items-center justify-center gap-2 rounded-xl border p-3 text-sm font-medium transition-colors ${
                      theme === 'dark'
                        ? 'border-[var(--primary-500)] bg-[var(--primary-100)] text-[var(--primary-800)]'
                        : 'border-[var(--border-subtle)] text-[var(--text-700)] hover:bg-[var(--surface-muted)]'
                    }`}
                  >
                    <Moon className="h-4 w-4" />
                    Dark Mode
                  </button>
                </div>
              </div>

              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-page)] p-3.5 text-xs text-[var(--text-600)]">
                <p className="font-semibold text-[var(--text-900)]">Demo Environment Notice</p>
                <p className="mt-1">
                  This is an interactive frontend demonstration using centralized mock datasets and
                  simulated AI agent activity. Backend API & database connectors are ready for
                  integration in production.
                </p>
              </div>
            </div>

            <div className="mt-5 flex justify-end">
              <button
                onClick={() => setSettingsOpen(false)}
                className="rounded-xl bg-[var(--primary-500)] px-4 py-2 text-xs font-semibold text-white hover:bg-[var(--primary-hover)]"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
