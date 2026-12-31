import { useEffect } from 'react';
import type { RefObject } from 'react';

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Big stat numbers ("61", "78.7%", "18.3s") that get a count-up and whose card gets the 3D pop. */
const STAT_VALUE_SELECTOR = '.text-2xl.font-bold, .text-3xl.font-bold';
const NUMBER_RE = /^(\D*?)(\d[\d,]*(?:\.\d+)?)(.*)$/;

/**
 * Counts the number in an element up from 0, keeping any prefix/suffix.
 * It edits the existing text node React rendered (never replaces it), so
 * later React updates still reach the screen; if React changes the value
 * mid-count (live data), the count stops and React's value wins.
 */
function countUp(el: HTMLElement, durationMs = 900) {
  const node = Array.from(el.childNodes).find(
    (n): n is Text => n.nodeType === Node.TEXT_NODE && /\d/.test(n.nodeValue ?? '')
  );
  if (!node) return;
  const original = node.nodeValue ?? '';
  const match = original.match(NUMBER_RE);
  if (!match) return;
  const [, prefix, numText, suffix] = match;
  const target = Number(numText.replace(/,/g, ''));
  if (!Number.isFinite(target) || target === 0) return;
  const decimals = numText.includes('.') ? numText.split('.')[1].length : 0;
  const format = (n: number) =>
    `${prefix}${n.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}${suffix}`;

  let lastWritten = format(0);
  node.nodeValue = lastWritten;
  const t0 = performance.now();
  const tick = (now: number) => {
    if (node.nodeValue !== lastWritten) return; // React updated it: stop
    const p = Math.min(1, (now - t0) / durationMs);
    lastWritten = p < 1 ? format(target * (1 - Math.pow(1 - p, 3))) : original;
    node.nodeValue = lastWritten;
    if (p < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

/**
 * Dashboard-wide motion, applied to whatever page is rendered inside `rootRef`:
 * - stat cards (cards holding a big bold number) get a 3D tilt/pop on hover
 *   and their number counts up when the page opens
 * Page/section entrances, table rows and dialogs are animated in CSS (index.css).
 * Mouse only for the tilt; reduced-motion users get no motion.
 */
export function useDashboardMotion(rootRef: RefObject<HTMLElement | null>, pageKey: string) {
  // Tag stat cards and count their numbers up each time a page opens.
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const frame = requestAnimationFrame(() => {
      root.querySelectorAll<HTMLElement>(STAT_VALUE_SELECTOR).forEach((valueEl) => {
        const card = valueEl.closest<HTMLElement>('.rounded-2xl, .rounded-xl');
        // Only compact stat tiles (p-3/p-4), not big section cards or dialogs.
        if (!card || !root.contains(card) || card.matches('section, [role="dialog"] *')) return;
        if (!card.classList.contains('p-4') && !card.classList.contains('p-3')) return;
        card.setAttribute('data-tilt', '');
        if (!reducedMotion()) countUp(valueEl);
      });
    });
    return () => cancelAnimationFrame(frame);
  }, [rootRef, pageKey]);

  // One delegated listener drives the tilt for every tagged card.
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    let active: HTMLElement | null = null;

    const reset = (el: HTMLElement | null) => {
      if (!el) return;
      el.style.transform = '';
      el.classList.remove('is-tilting');
    };

    const onMove = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse' || reducedMotion()) return;
      const card = (e.target as Element | null)?.closest<HTMLElement>('[data-tilt]') ?? null;
      if (card !== active) {
        reset(active);
        active = card;
      }
      if (!card) return;
      const rect = card.getBoundingClientRect();
      const px = (e.clientX - rect.left) / rect.width - 0.5;
      const py = (e.clientY - rect.top) / rect.height - 0.5;
      card.style.transform = `perspective(800px) rotateX(${(-py * 12).toFixed(2)}deg) rotateY(${(px * 12).toFixed(
        2
      )}deg) scale(1.06)`;
      card.style.setProperty('--gx', `${((px + 0.5) * 100).toFixed(1)}%`);
      card.style.setProperty('--gy', `${((py + 0.5) * 100).toFixed(1)}%`);
      card.classList.add('is-tilting');
    };

    const onLeave = () => {
      reset(active);
      active = null;
    };

    root.addEventListener('pointermove', onMove);
    root.addEventListener('pointerleave', onLeave);
    return () => {
      root.removeEventListener('pointermove', onMove);
      root.removeEventListener('pointerleave', onLeave);
      reset(active);
    };
  }, [rootRef]);
}
