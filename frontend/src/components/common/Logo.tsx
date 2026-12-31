import React from 'react';
import { useTheme } from '../../context/ThemeContext';

interface LogoProps {
  /** `auto` follows the app theme; `light` is for always-dark backgrounds. */
  variant?: 'auto' | 'light';
  alt?: string;
  className?: string;
}

/** RAQEEB logo with no background box; switches to a white version on dark surfaces. */
export const Logo: React.FC<LogoProps> = ({ variant = 'auto', alt = 'RAQEEB Logo', className }) => {
  const { theme } = useTheme();
  const useLight = variant === 'light' || theme === 'dark';
  return (
    <img
      src={useLight ? '/raqeeb-logo-light.svg' : '/raqeeb-logo.svg'}
      alt={alt}
      className={`object-contain ${className ?? ''}`}
    />
  );
};
