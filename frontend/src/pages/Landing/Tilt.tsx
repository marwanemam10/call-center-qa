import React, { useRef } from 'react';

interface TiltProps extends React.HTMLAttributes<HTMLElement> {
  /** Element to render, e.g. 'article' or 'li'. */
  as?: 'div' | 'article' | 'li';
  /** Maximum tilt angle in degrees. */
  max?: number;
  /** Scale while hovered. */
  scale?: number;
}

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/**
 * 3D "pop out of the screen" hover: the element scales up, lifts toward the
 * viewer and tilts to follow the mouse, with a light glare. Children marked
 * `.tilt-pop` float above the surface for depth. Mouse only; touch and
 * reduced-motion users get no tilt.
 */
export const Tilt: React.FC<TiltProps> = ({
  as = 'div',
  max = 10,
  scale = 1.05,
  className = '',
  children,
  ...rest
}) => {
  const ref = useRef<HTMLElement>(null);
  const Tag = as as React.ElementType;

  const handleMove = (e: React.PointerEvent<HTMLElement>) => {
    const el = ref.current;
    if (!el || e.pointerType !== 'mouse' || reducedMotion()) return;
    const rect = el.getBoundingClientRect();
    const px = (e.clientX - rect.left) / rect.width - 0.5;
    const py = (e.clientY - rect.top) / rect.height - 0.5;
    el.style.transform = `perspective(900px) rotateX(${(-py * max).toFixed(2)}deg) rotateY(${(px * max).toFixed(
      2
    )}deg) scale(${scale}) translateZ(0)`;
    el.style.setProperty('--gx', `${((px + 0.5) * 100).toFixed(1)}%`);
    el.style.setProperty('--gy', `${((py + 0.5) * 100).toFixed(1)}%`);
    el.classList.add('is-tilting');
  };

  const handleLeave = () => {
    const el = ref.current;
    if (!el) return;
    el.style.transform = '';
    el.classList.remove('is-tilting');
  };

  return (
    <Tag
      ref={ref}
      className={`tilt ${className}`}
      onPointerMove={handleMove}
      onPointerLeave={handleLeave}
      {...rest}
    >
      <span className="tilt-glare" aria-hidden="true" />
      {children}
    </Tag>
  );
};
