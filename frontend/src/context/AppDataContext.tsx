import React, { createContext, useContext, useState } from 'react';
import type { Call, LowScoreReviewStatus, NotificationItem } from '../types';
import { mockCalls } from '../data/mockCalls';

interface AppDataContextValue {
  calls: Call[];
  updateCallReviewStatus: (callId: string, status: LowScoreReviewStatus) => void;
  updateCallReviewComment: (callId: string, comment: string) => void;
  notifications: NotificationItem[];
  markAllNotificationsRead: () => void;
  markNotificationRead: (id: string) => void;
}

const AppDataContext = createContext<AppDataContextValue | undefined>(undefined);

const initialNotifications: NotificationItem[] = [
  {
    id: 'notif-1',
    title: 'Low Score Call Flagged (34%)',
    description: 'CALL-9048 by Thomas Lindqvist scored below 50% and requires QC review.',
    timeAgo: '12 mins ago',
    read: false,
    type: 'alert',
    link: '/low-score-calls',
  },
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
  const [calls, setCalls] = useState<Call[]>(mockCalls);
  const [notifications, setNotifications] = useState<NotificationItem[]>(initialNotifications);

  const updateCallReviewStatus = (callId: string, reviewStatus: LowScoreReviewStatus) => {
    setCalls((prev) =>
      prev.map((call) => (call.id === callId ? { ...call, reviewStatus } : call))
    );
  };

  const updateCallReviewComment = (callId: string, reviewComment: string) => {
    setCalls((prev) =>
      prev.map((call) => (call.id === callId ? { ...call, reviewComment } : call))
    );
  };

  const markAllNotificationsRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  };

  const markNotificationRead = (id: string) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
  };

  return (
    <AppDataContext.Provider
      value={{
        calls,
        updateCallReviewStatus,
        updateCallReviewComment,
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
