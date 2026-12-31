/**
 * Lets pages wait for the splash screen before starting entrance
 * animations, so the animation isn't hidden behind the splash.
 */
const SPLASH_DONE_EVENT = 'raqeeb:splash-done';
let splashActive = false;

export function markSplashActive() {
  splashActive = true;
}

export function markSplashDone() {
  if (!splashActive) return;
  splashActive = false;
  window.dispatchEvent(new Event(SPLASH_DONE_EVENT));
}

/** Runs `callback` now if no splash is showing, otherwise when it starts fading out. */
export function onSplashDone(callback: () => void): () => void {
  if (!splashActive) {
    callback();
    return () => {};
  }
  window.addEventListener(SPLASH_DONE_EVENT, callback, { once: true });
  return () => window.removeEventListener(SPLASH_DONE_EVENT, callback);
}
