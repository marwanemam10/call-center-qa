import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Moon, Sun } from 'lucide-react';
import { Logo } from '../../components/common/Logo';
import { useTheme } from '../../context/ThemeContext';
import { useAuth } from '../../context/AuthContext';
import { mockCalls } from '../../data/mockCalls';
import { onSplashDone } from '../../utils/splashSignal';
import { copy } from './landingCopy';
import type { Lang } from './landingCopy';
import { Tilt } from './Tilt';

const LANG_STORAGE_KEY = 'raqeeb_landing_lang';
const REVIEW_LINE = 50;

/** Inline style that sets the stagger delay used by the landing animations. */
const delay = (ms: number) => ({ '--d': `${ms}ms` }) as React.CSSProperties;

const prefersReducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Counts from 0 to `target` once `start` is true (final value right away under reduced motion). */
function useCountUp(target: number, start: boolean, durationMs = 1200) {
  const [value, setValue] = useState(0);
  useEffect(() => {
    if (!start || prefersReducedMotion()) return;
    let frame = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      const p = Math.min(1, (now - t0) / durationMs);
      setValue(target * (1 - Math.pow(1 - p, 3))); // ease-out cubic
      if (p < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target, start, durationMs]);
  return start && prefersReducedMotion() ? target : value;
}

function readInitialLang(): Lang {
  try {
    return localStorage.getItem(LANG_STORAGE_KEY) === 'ar' ? 'ar' : 'en';
  } catch {
    return 'en';
  }
}

/** Every scored sample call as a mark on the 0-100 rule; calls in the same 2-point slot stack up. */
const scoredCalls = (() => {
  const stack = new Map<number, number>();
  return mockCalls
    .filter((c) => c.status === 'Completed' && c.score !== null)
    .map((c) => ({ id: c.id, score: c.score as number }))
    .sort((a, b) => a.score - b.score)
    .map((c) => {
      const slot = Math.floor(c.score / 2);
      const level = stack.get(slot) ?? 0;
      stack.set(slot, level + 1);
      return { ...c, x: slot * 2 + 1, level };
    });
})();
const lowCount = scoredCalls.filter((c) => c.score < REVIEW_LINE).length;

/** The review sheet that carries the hero: one call, its score, and the three findings behind it. */
const ReviewSheet: React.FC<{ ready: boolean; t: (typeof copy)[Lang]['sheet'] }> = ({ ready, t }) => {
  const score = useCountUp(34, ready);
  return (
    <div
      role="group"
      aria-label={t.aria}
      className="overflow-hidden rounded-2xl border border-[var(--border-default)] bg-[var(--surface-card)] text-[var(--text-900)]"
    >
      <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-[var(--border-subtle)] px-5 py-3 text-sm sm:px-7">
        <bdi dir="ltr" className="font-mono font-semibold">CALL-9048</bdi>
        <span className="text-[var(--text-600)]">{t.category}</span>
        <bdi dir="ltr" className="font-mono text-[var(--text-600)]">{t.duration}</bdi>
        <span className="ms-auto text-[var(--text-500)]">{t.sample}</span>
      </div>
      <div className="grid md:grid-cols-[250px_1fr]">
        <div className="border-b border-[var(--border-subtle)] px-5 py-6 sm:px-7 md:border-b-0 md:border-e">
          <p className="font-mono text-8xl font-bold leading-none tracking-tighter text-[var(--danger-fg)] tabular-nums">
            {Math.round(score)}
          </p>
          <p className="mt-2 text-sm text-[var(--text-600)]">{t.outOf}</p>
          <p className="mt-5 text-sm font-semibold">{t.verdict}</p>
        </div>
        <div>
          <ul>
            {t.findings.map((f, i) => (
              <li
                key={f.check}
                style={delay(650 + i * 110)}
                className="landing-enter grid grid-cols-[1fr_auto] items-baseline gap-x-5 gap-y-0.5 border-b border-[var(--border-subtle)] px-5 py-4 sm:grid-cols-[110px_1fr_auto] sm:px-7"
              >
                <span className="col-span-2 text-sm text-[var(--text-500)] sm:col-span-1">{f.check}</span>
                <span className="text-base font-medium">{f.text}</span>
                <span className="font-semibold text-[var(--danger-fg)] underline decoration-2 underline-offset-4">
                  {f.result}
                </span>
              </li>
            ))}
          </ul>
          <p className="px-5 py-3.5 text-sm text-[var(--text-500)] sm:px-7">{t.reference}</p>
        </div>
      </div>
    </div>
  );
};

/** All scored calls on a 0-100 rule with the review line at 50. Always left-to-right, like the scale. */
const ScoreRule: React.FC<{ label: string; description: string }> = ({ label, description }) => (
  <div dir="ltr" role="img" aria-label={description} className="relative mt-14 h-44">
    <div className="absolute inset-y-0 start-0 w-1/2 rounded-s-xl bg-[var(--danger-bg)]" />
    <div className="absolute -top-7 bottom-0 left-1/2 border-l-2 border-[var(--danger-solid)]">
      <span className="absolute left-2 top-0 whitespace-nowrap text-sm font-semibold text-[var(--danger-fg)]">
        {label}
      </span>
    </div>
    {scoredCalls.map((c) => (
      <span
        key={c.id}
        className={`absolute h-3 w-3 -translate-x-1/2 rounded-full max-sm:h-2 max-sm:w-2 ${
          c.score < REVIEW_LINE ? 'bg-[var(--danger-solid)]' : 'bg-[var(--success-solid)]'
        }`}
        style={{ left: `${c.x}%`, bottom: 10 + c.level * 15 }}
      />
    ))}
    <div className="landing-bar absolute inset-x-0 bottom-0 h-0.5 bg-[var(--text-950)]" style={delay(300)} />
    <div className="absolute inset-x-0 -bottom-7 flex justify-between font-mono text-sm text-[var(--text-600)]">
      <span>0</span>
      <span>50</span>
      <span>100</span>
    </div>
  </div>
);

export const LandingPage: React.FC = () => {
  const { theme, toggleTheme } = useTheme();
  const { isAuthenticated } = useAuth();
  const [lang, setLang] = useState<Lang>(readInitialLang);
  const t = copy[lang];
  const isDark = theme === 'dark';
  const isAr = lang === 'ar';
  const rootRef = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);

  // Start the hero entrance once the splash screen (if any) is fading out.
  useEffect(() => onSplashDone(() => requestAnimationFrame(() => setReady(true))), []);

  // Reveal sections as they scroll into view.
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const targets = Array.from(root.querySelectorAll<HTMLElement>('[data-reveal]:not(.is-visible)'));
    if (prefersReducedMotion() || !('IntersectionObserver' in window)) {
      targets.forEach((el) => el.classList.add('is-visible'));
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible');
            observer.unobserve(entry.target);
          }
        });
      },
      { rootMargin: '0px 0px -10% 0px', threshold: 0.15 }
    );
    targets.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [lang]);

  useEffect(() => {
    try {
      localStorage.setItem(LANG_STORAGE_KEY, lang);
    } catch {
      /* storage unavailable: keep the choice for this visit only */
    }
  }, [lang]);

  const primaryHref = isAuthenticated ? '/dashboard' : '/login';
  const primaryLabel = isAuthenticated ? t.ctaDashboard : t.ctaSignIn;
  const press =
    'transition duration-200 ease-out hover:scale-105 hover:shadow-xl active:scale-95 motion-reduce:hover:scale-100';
  const navControl = `inline-flex h-11 items-center justify-center rounded-xl border border-[#f2f2f2]/30 text-sm font-semibold hover:bg-[#f2f2f2]/10 ${press}`;
  const primaryCta = (
    <Link
      to={primaryHref}
      className={`group inline-flex h-12 items-center gap-2 rounded-xl bg-[#f2f2f2] px-5 text-sm font-semibold text-[#340A0E] hover:bg-white ${press}`}
    >
      {primaryLabel}
      <ArrowRight
        className={`h-4 w-4 transition-transform duration-200 ${
          isAr ? 'rotate-180 group-hover:-translate-x-1' : 'group-hover:translate-x-1'
        }`}
        aria-hidden="true"
      />
    </Link>
  );

  return (
    <div
      ref={rootRef}
      lang={lang}
      dir={isAr ? 'rtl' : 'ltr'}
      className={`min-h-screen overflow-x-clip bg-[var(--surface-page)] text-[var(--text-900)] ${ready ? 'landing-ready' : ''}`}
    >
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:start-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-[#340A0E]"
      >
        {t.skip}
      </a>

      <header className="on-burgundy bg-[#340A0E] pb-44 text-[#f2f2f2] md:pb-36">
        <nav
          className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-5 py-4 sm:px-8"
          aria-label="Primary"
        >
          <Link to="/" aria-label={t.home} className="shrink-0">
            <Logo variant="light" className="h-12 w-auto sm:h-14" />
          </Link>
          <div className="flex items-center gap-2 sm:gap-4">
            <a href="#checks" className="hidden text-sm font-medium underline-offset-4 hover:underline md:inline">
              {t.navChecks}
            </a>
            <a href="#how-it-works" className="hidden text-sm font-medium underline-offset-4 hover:underline md:inline">
              {t.navHow}
            </a>
            <button
              onClick={() => setLang(isAr ? 'en' : 'ar')}
              className={`${navControl} px-3`}
              aria-label={t.switchLangLabel}
              lang={isAr ? 'en' : 'ar'}
            >
              {t.switchLang}
            </button>
            <button
              onClick={toggleTheme}
              className={`${navControl} w-11`}
              aria-label={isDark ? t.themeToLight : t.themeToDark}
            >
              {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link to={primaryHref} className={`${navControl} max-sm:hidden px-4`}>
              {isAuthenticated ? t.dashboard : t.signIn}
            </Link>
          </div>
        </nav>

        <div className="mx-auto max-w-6xl px-5 pt-12 sm:px-8 lg:pt-16">
          <h1
            style={delay(90)}
            className={`landing-enter text-4xl font-bold sm:text-5xl lg:text-6xl ${isAr ? 'leading-snug' : 'leading-[1.1]'}`}
          >
            {t.titleA}
            <br />
            <span className="text-[#b9b98f]">{t.titleB}</span>
          </h1>
          <div className="mt-8 flex flex-col gap-7 md:flex-row md:items-end md:justify-between">
            <p style={delay(180)} className="landing-enter max-w-xl text-lg leading-relaxed text-[#f2f2f2]/85">
              {t.subtitle}
            </p>
            <div style={delay(270)} className="landing-enter shrink-0">
              {primaryCta}
            </div>
          </div>
        </div>
      </header>

      <main id="main">
        <div className="relative z-10 mx-auto -mt-32 max-w-6xl px-5 sm:px-8 md:-mt-24">
          <div style={delay(350)} className="landing-enter">
            <Tilt max={2.5} scale={1.01} className="rounded-2xl">
              <ReviewSheet ready={ready} t={t.sheet} />
            </Tilt>
          </div>
        </div>

        <section aria-labelledby="line-title" className="mx-auto max-w-6xl px-5 pb-28 pt-24 sm:px-8">
          <div data-reveal>
            <h2 id="line-title" className="max-w-3xl text-3xl font-bold leading-tight text-[var(--text-950)]">
              {t.lineTitle}
            </h2>
            <p className="mt-4 max-w-2xl text-base leading-relaxed text-[var(--text-600)]">
              {t.lineBody(lowCount, scoredCalls.length)}
            </p>
            <ScoreRule label={t.lineLabel} description={t.lineBody(lowCount, scoredCalls.length)} />
          </div>
        </section>

        <section
          id="checks"
          aria-labelledby="checks-title"
          className="scroll-mt-6 border-y border-[var(--border-subtle)] bg-[var(--surface-card)]"
        >
          <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8">
            <h2 id="checks-title" data-reveal className="text-3xl font-bold leading-tight text-[var(--text-950)]">
              {t.checksTitle}
            </h2>
            <dl className="mt-10 border-t-2 border-[var(--text-950)]">
              {t.checks.map((c, i) => (
                <div key={c.title} data-reveal style={delay(i * 60)} className="border-b border-[var(--border-subtle)]">
                  <Tilt
                    max={2}
                    scale={1.015}
                    className="grid gap-x-10 gap-y-1 rounded-xl py-5 hover:bg-[var(--surface-page)] md:grid-cols-2 md:px-4"
                  >
                    <dt className="text-lg font-semibold text-[var(--text-950)]">{c.title}</dt>
                    <dd className="text-base leading-relaxed text-[var(--text-600)]">{c.body}</dd>
                  </Tilt>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section id="how-it-works" aria-labelledby="how-title" className="scroll-mt-6">
          <div className="mx-auto grid max-w-6xl gap-12 px-5 py-20 sm:px-8 lg:grid-cols-[1fr_1.5fr]">
            <div data-reveal>
              <h2 id="how-title" className="text-3xl font-bold leading-tight text-[var(--text-950)]">
                {t.howTitle}
              </h2>
              <p className="mt-4 text-base text-[var(--text-600)]">{t.howIntro}</p>
            </div>
            <ol>
              {t.steps.map((s, i) => (
                <li key={s.title} data-reveal style={delay(i * 110)} className="grid grid-cols-[3.5rem_1fr] pb-9 last:pb-0">
                  <span className="font-mono text-3xl font-bold leading-none text-[var(--accent-600)]">{i + 1}</span>
                  <div>
                    <h3 className="text-lg font-semibold leading-none text-[var(--text-950)]">{s.title}</h3>
                    <p className="mt-3 max-w-lg text-base leading-relaxed text-[var(--text-600)]">{s.body}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </main>

      <footer className="on-burgundy bg-[#340A0E] text-[#f2f2f2]">
        <div className="mx-auto max-w-6xl px-5 sm:px-8">
          <div data-reveal className="flex flex-col gap-7 py-16 md:flex-row md:items-center md:justify-between">
            <h2 className="max-w-xl text-3xl font-bold leading-tight">{t.ctaTitle}</h2>
            <div className="shrink-0">{primaryCta}</div>
          </div>
          <div className="flex flex-col items-start justify-between gap-4 border-t border-[#f2f2f2]/20 py-7 text-sm text-[#f2f2f2]/80 sm:flex-row sm:items-center">
            <Logo variant="light" className="h-10 w-auto" />
            <span>{t.footer}</span>
          </div>
        </div>
      </footer>
    </div>
  );
};
