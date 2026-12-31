import { format, parseISO } from 'date-fns';

export function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export function formatCallDate(isoDate: string): string {
  try {
    return format(parseISO(isoDate), 'MMM dd, yyyy HH:mm');
  } catch {
    return isoDate;
  }
}

export function formatShortDate(isoDate: string): string {
  try {
    return format(parseISO(isoDate), 'MMM dd, yyyy');
  } catch {
    return isoDate;
  }
}

export function getScoreColorClass(score: number | null): string {
  if (score === null) return 'text-[var(--text-500)]';
  if (score >= 90) return 'text-[var(--success-fg)]';
  if (score >= 80) return 'text-[var(--info-fg)]';
  if (score >= 70) return 'text-[var(--accent-600)]';
  if (score >= 50) return 'text-[var(--warning-fg)]';
  return 'text-[var(--danger-fg)]';
}

export function getScoreBadgeClasses(score: number | null): string {
  if (score === null) {
    return 'bg-[var(--surface-muted)] text-[var(--text-600)] border-[var(--border-subtle)]';
  }
  if (score >= 90) {
    return 'bg-[var(--success-bg)] text-[var(--success-fg)] border-[var(--success-border)]';
  }
  if (score >= 80) {
    return 'bg-[var(--info-bg)] text-[var(--info-fg)] border-[var(--info-border)]';
  }
  if (score >= 70) {
    return 'bg-[var(--surface-muted)] text-[var(--text-700)] border-[var(--border-default)]';
  }
  if (score >= 50) {
    return 'bg-[var(--warning-bg)] text-[var(--warning-fg)] border-[var(--warning-border)]';
  }
  return 'bg-[var(--danger-bg)] text-[var(--danger-fg)] border-[var(--danger-border)]';
}
