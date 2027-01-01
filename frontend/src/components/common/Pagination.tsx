import React from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

interface PaginationProps {
  page: number;
  pageCount: number;
  onChange: (page: number) => void;
}

const BUTTON_CLASS =
  'rounded-lg border border-[var(--border-default)] p-1.5 hover:bg-[var(--surface-muted)] disabled:opacity-40';

export const Pagination: React.FC<PaginationProps> = ({ page, pageCount, onChange }) => {
  if (pageCount <= 1) return null;

  return (
    <div className="mt-4 flex items-center justify-end gap-2 text-xs text-[var(--text-600)]">
      <span>
        Page {page} of {pageCount}
      </span>
      <button
        onClick={() => onChange(page - 1)}
        disabled={page <= 1}
        aria-label="Previous page"
        className={BUTTON_CLASS}
      >
        <ChevronLeft className="h-3.5 w-3.5" />
      </button>
      <button
        onClick={() => onChange(page + 1)}
        disabled={page >= pageCount}
        aria-label="Next page"
        className={BUTTON_CLASS}
      >
        <ChevronRight className="h-3.5 w-3.5" />
      </button>
    </div>
  );
};
