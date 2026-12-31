/**
 * Brand palette for charts (recharts takes literal colors, not CSS vars).
 * Burgundy #340A0E is the primary series; olive #81815D the secondary.
 *
 * Score tiers follow the score badges: olive = best, navy = good, grey = fair,
 * light burgundy = needs attention, burgundy = low. Fills are flat, so both
 * ends of each pair are the same color.
 */
const flat = (color: string): [string, string] => [color, color];

export function getChartColors(theme: 'light' | 'dark') {
  const dark = theme === 'dark';
  return {
    primary: dark ? '#e0a0a7' : '#340A0E',
    secondary: dark ? '#a5a57c' : '#81815D',
    tiers: {
      excellent: flat(dark ? '#a5a57c' : '#81815D'),
      good: flat(dark ? '#8792d0' : '#020c45'),
      fair: flat(dark ? '#8f7f82' : '#a59b9c'),
      attention: flat(dark ? '#e0a0a7' : '#b98a8f'),
      low: flat(dark ? '#b8505c' : '#340A0E'),
    },
  };
}
