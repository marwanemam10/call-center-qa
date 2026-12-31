import React, { createContext, useContext, useState } from 'react';
import type { Call, NotificationItem } from '../types';
import { mockCalls } from '../data/mockCalls';

interface AppDataContextValue {
  calls: Call[];
  notifications: NotificationItem[];
  markAllNotificationsRead: () => void;
  markNotificationRead: (id: string) => void;
}

const AppDataContext = createContext<AppDataContextValue | undefined>(undefined);

const initialNotifications: NotificationItem[] = [
  {
    id: 'notif-2',
    title: 'Pipeline Error: ASR Confidence Low',
    description: 'CALL-9051 failed during Analysis Context stage (truncated audio).',
    timeAgo: '48 mins ago',
    read: false,
    type: 'alert',
    link: '/agents-monitoring',
  },
  {
    id: 'notif-3',
    title: 'Weekly Employee Reports Ready',
    description: 'Week 50 aggregations completed for all 10 evaluated employees.',
    timeAgo: '2 hours ago',
    read: true,
    type: 'success',
    link: '/reports',
  },
];

export const AppDataProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [notifications, setNotifications] = useState<NotificationItem[]>(initialNotifications);

  const markAllNotificationsRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  };

  const markNotificationRead = (id: string) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
  };

  return (
    <AppDataContext.Provider
      value={{
        calls: mockCalls,
        notifications,
        markAllNotificationsRead,
        markNotificationRead,
      }}
    >
      {children}
    </AppDataContext.Provider>
  );
};

export function useAppData(): AppDataContextValue {
  const ctx = useContext(AppDataContext);
  if (!ctx) {
    throw new Error('useAppData must be used within an AppDataProvider');
  }
  return ctx;
}
