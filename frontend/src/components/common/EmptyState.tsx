import React from 'react';
import { SearchX } from 'lucide-react';

interface EmptyStateProps {
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  title,
  description,
  actionLabel,
  onAction,
}) => {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border-default)] bg-[var(--surface-muted)]/50 px-6 py-12 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-[var(--primary-100)] text-[var(--primary-600)]">
        <SearchX className="h-5 w-5" />
      </div>
      <h3 className="text-sm font-semibold text-[var(--text-900)]">{title}</h3>
      <p className="mt-1 max-w-sm text-xs text-[var(--text-600)]">{description}</p>
      {actionLabel && onAction && (
        <button
          onClick={onAction}
          className="mt-4 rounded-lg bg-[var(--primary-500)] px-3.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[var(--primary-hover)]"
        >
          {actionLabel}
        </button>
      )}
    </div>
  );
};
