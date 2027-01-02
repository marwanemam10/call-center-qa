import React, { useEffect, useLayoutEffect, useState } from 'react';
import { Headset } from './Headset';
import { markSplashActive, markSplashDone } from '../../utils/splashSignal';

/** Total time on screen before fading out. Change this to make the splash longer or shorter. */
const ANIMATION_MS = 10_000;
/** Tail of that time spent pulling back to the whole logo and holding on it. */
const REVEAL_MS = 2500;
const FADE_MS = 480;

/** Wave surface at y=0 with a deep body below; one wavelength is 140 units. */
const WAVE_PATH = `M640 0q35 -18 70 0${'t70 0'.repeat(9)}V400H640Z`;

interface SplashScreenProps {
  onComplete?: () => void;
}

/**
 * Shown on every full page load: liquid fills the logo's headset up close,
 * then the view pulls back to the whole logo.
 */
export const SplashScreen: React.FC<SplashScreenProps> = ({ onComplete }) => {
  const [shouldRender, setShouldRender] = useState<boolean>(() => {
    markSplashActive();
    return true;
  });
  const [isFadingOut, setIsFadingOut] = useState(false);

  useEffect(() => {
    if (!shouldRender) return;

    const fadeTimer = setTimeout(() => {
      setIsFadingOut(true);
      markSplashDone();
    }, ANIMATION_MS);

    const removeTimer = setTimeout(() => {
      setShouldRender(false);
      onComplete?.();
    }, ANIMATION_MS + FADE_MS);

    return () => {
      clearTimeout(fadeTimer);
      clearTimeout(removeTimer);
    };
  }, [shouldRender, onComplete]);

  // No page scrollbar during the splash. It returns as the fade starts, so the
  // small layout shift stays hidden behind the splash.
  const lockScroll = shouldRender && !isFadingOut;
  useLayoutEffect(() => {
    if (!lockScroll) return;
    const root = document.documentElement;
    const previous = root.style.overflow;
    root.style.overflow = 'hidden';
    return () => {
      root.style.overflow = previous;
    };
  }, [lockScroll]);

  if (!shouldRender) return null;

  return (
    <div
      className={`fixed inset-0 z-[100] flex h-screen w-screen items-center justify-center overflow-hidden transition-opacity duration-500 ease-out ${
        isFadingOut ? 'pointer-events-none opacity-0' : 'opacity-100'
      }`}
      style={{ background: '#070B1A', '--splash-fill': `${ANIMATION_MS - REVEAL_MS}ms` } as React.CSSProperties}
    >
      {/* Same coordinates as raqeeb-logo-light.svg, so the headset lines up with it. */}
      <svg
        viewBox="415 555 615 300"
        role="img"
        aria-label="Loading RAQEEB (رقيب)"
        className="h-auto w-80 overflow-visible sm:w-[420px]"
      >
        {/* The waves are masks over a static headset, so nothing is ever painted outside it. */}
        <mask id="splash-wave-back" maskUnits="userSpaceOnUse" x="780" y="555" width="210" height="200">
          <g className="splash-rise splash-rise-back">
            <path className="splash-drift splash-drift-back" d={WAVE_PATH} fill="#fff" />
          </g>
        </mask>
        <mask id="splash-wave" maskUnits="userSpaceOnUse" x="780" y="555" width="210" height="200">
          <g className="splash-rise">
            <path className="splash-drift" d={WAVE_PATH} fill="#fff" />
          </g>
        </mask>

        <g className="splash-zoom">
          <g opacity="0.16">
            <Headset color="#fff" />
          </g>
          <g mask="url(#splash-wave-back)">
            <Headset color="#8b7cff" />
          </g>
          <g mask="url(#splash-wave)">
            <Headset color="#fff" />
          </g>
          <image
            className="splash-reveal"
            href="/raqeeb-logo-light.svg"
            x="415"
            y="555"
            width="615"
            height="300"
          />
        </g>
      </svg>
    </div>
  );
};
