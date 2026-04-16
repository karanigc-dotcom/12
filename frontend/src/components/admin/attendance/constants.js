export const pctColor = (p) => p >= 80 ? 'text-green-600' : p >= 50 ? 'text-yellow-600' : 'text-red-600';
export const pctBg = (p) => p >= 80 ? '#10B981' : p >= 50 ? '#F59E0B' : '#EF4444';
export const BAR_RADIUS = [3, 3, 0, 0];
export const CHART_MARGIN = { top: 5, right: 10, left: -20, bottom: 5 };
export const CHART_MARGIN_STORE = { top: 5, right: 30, left: 10, bottom: 5 };
export const TICK_SM = { fontSize: 10 };
export const TICK_XS = { fontSize: 9 };
export const TOOLTIP_STYLE = { fontSize: 12 };

export const DATE_PRESETS = [
  { label: 'Today', getValue: () => { const d = new Date(); const s = d.toISOString().split('T')[0]; return [s, s]; } },
  { label: 'Yesterday', getValue: () => { const d = new Date(); d.setDate(d.getDate() - 1); const s = d.toISOString().split('T')[0]; return [s, s]; } },
  { label: 'Last 7 Days', getValue: () => { const e = new Date(); const s = new Date(); s.setDate(s.getDate() - 6); return [s.toISOString().split('T')[0], e.toISOString().split('T')[0]]; } },
  { label: 'Last 30 Days', getValue: () => { const e = new Date(); const s = new Date(); s.setDate(s.getDate() - 29); return [s.toISOString().split('T')[0], e.toISOString().split('T')[0]]; } },
];
