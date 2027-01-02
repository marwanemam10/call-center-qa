import React from 'react';

/** The headset from raqeeb-logo-light.svg, in the logo's own coordinates. */
export const Headset: React.FC<{ color: string }> = ({ color }) => (
  <g transform="translate(778 560)" fill="none" stroke={color} strokeLinecap="round">
    <path d="M32 95V82C32 42 64 12 104 12S176 42 176 82V95" strokeWidth="18" />
    <path d="M177 132C177 156 156 168 128 168" strokeWidth="12" />
    <g fill={color} stroke="none">
      <rect x="14" y="78" width="34" height="58" rx="16" />
      <rect x="160" y="78" width="34" height="58" rx="16" />
      <rect x="100" y="156" width="36" height="22" rx="11" />
    </g>
  </g>
);

/** The headset alone, for spots too narrow for the whole logo. Inherits the text color. */
export const HeadsetMark: React.FC<{ className?: string }> = ({ className }) => (
  <svg viewBox="788 556 188 188" role="img" aria-label="RAQEEB" className={className}>
    <Headset color="currentColor" />
  </svg>
);
