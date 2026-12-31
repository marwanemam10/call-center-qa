import React from 'react';
import type { LowScoreReviewStatus, RecordedCallStatus } from '../../types';

export const AnalysisStatusBadge: React.FC<{ status: RecordedCallStatus }> = ({ status }) => {
  const styles: Record<RecordedCallStatus, string> = {
    Completed: 'bg-[var(--success-bg)] text-[var(--success-fg)] border-[var(--success-border)]',
    Processing: 'bg-[var(--info-bg)] text-[var(--info-fg)] border-[var(--info-border)]',
    Pending: 'bg-[var(--warning-bg)] text-[var(--warning-fg)] border-[var(--warning-border)]',
    Failed: 'bg-[var(--danger-bg)] text-[var(--danger-fg)] border-[var(--danger-border)]',
    'Not Sampled': 'bg-[var(--surface-muted)] text-[var(--text-600)] border-[var(--border-subtle)]',
  };

  const dotColors: Record<RecordedCallStatus, string> = {
    Completed: 'bg-[var(--success-solid)]',
    Processing: 'bg-[var(--info-solid)] animate-pulse',
    Pending: 'bg-[var(--warning-solid)]',
    Failed: 'bg-[var(--danger-solid)]',
    'Not Sampled': 'bg-[var(--text-400)]',
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[status]}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dotColors[status]}`} />
      {status}
    </span>
  );
};

export const ReviewStatusBadge: React.FC<{ status: LowScoreReviewStatus }> = ({ status }) => {
  const styles: Record<LowScoreReviewStatus, string> = {
    'Pending Review': 'bg-[var(--danger-bg)] text-[var(--danger-fg)] border-[var(--danger-border)]',
    'Under Review': 'bg-[var(--warning-bg)] text-[var(--warning-fg)] border-[var(--warning-border)]',
    Reviewed: 'bg-[var(--success-bg)] text-[var(--success-fg)] border-[var(--success-border)]',
  };

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[status]}`}
    >
      {status}
    </span>
  );
};
