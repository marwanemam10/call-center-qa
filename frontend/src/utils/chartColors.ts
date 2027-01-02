/**
 * Brand palette for charts (recharts takes literal colors, not CSS vars).
 * Violet is the primary series; cyan the secondary.
 *
 * Score tiers run best to lowest in one violet hue, fading toward the card
 * surface, so the color itself shows the order.
 */
export function getChartColors(theme: 'light' | 'dark') {
  const dark = theme === 'dark';
  return {
    primary: dark ? '#8b7cff' : '#5a48d6',
    secondary: dark ? '#10aab6' : '#008a9c',
    scoreTiers: dark
      ? ['#dcd7ff', '#b3a8ff', '#8b7cff', '#6a58d8', '#51459f']
      : ['#2a1f78', '#4535ad', '#6a58e6', '#9487ee', '#b6adf5'],
  };
}
