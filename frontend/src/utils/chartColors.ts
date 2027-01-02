/**
 * Brand palette for charts (recharts takes literal colors, not CSS vars).
 * Burgundy #340A0E is the primary series; olive #81815D the secondary.
 *
 * Score tiers run best to lowest in one burgundy hue, fading toward the card
 * surface, so the color itself shows the order.
 */
export function getChartColors(theme: 'light' | 'dark') {
  const dark = theme === 'dark';
  return {
    primary: dark ? '#e0a0a7' : '#340A0E',
    secondary: dark ? '#a5a57c' : '#81815D',
    scoreTiers: dark
      ? ['#f4d5d8', '#e0a0a7', '#c4727d', '#a04d59', '#7c3843']
      : ['#340A0E', '#6e2a34', '#984f59', '#bb7c84', '#d3a5aa'],
  };
}
