import {
  LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell
} from 'recharts';
import { pctBg, BAR_RADIUS, CHART_MARGIN, CHART_MARGIN_STORE, TICK_SM, TICK_XS, TOOLTIP_STYLE } from './constants';

export const TrendChart = ({ trend }) => {
  if (!trend?.length) return <div className="text-center py-8 text-muted-foreground text-sm">No trend data for this range</div>;
  const chartData = trend.map(t => ({ ...t, date: t.date?.slice(5) }));
  return (
    <div data-testid="trend-chart">
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={chartData} margin={CHART_MARGIN}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="date" tick={TICK_SM} />
          <YAxis tick={TICK_SM} />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Line type="monotone" dataKey="present" stroke="#10B981" name="Present" strokeWidth={2} dot={chartData.length < 15} />
          <Line type="monotone" dataKey="absent" stroke="#EF4444" name="Absent" strokeWidth={2} dot={chartData.length < 15} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
};

export const StoreChart = ({ storeStats }) => {
  const filtered = storeStats?.filter(s => s.storeId) || [];
  if (!filtered.length) return <div className="text-center py-8 text-muted-foreground text-sm">No store data</div>;
  return (
    <div data-testid="store-chart">
      <ResponsiveContainer width="100%" height={Math.max(200, filtered.length * 28)}>
        <BarChart data={filtered} layout="vertical" margin={CHART_MARGIN_STORE}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis type="number" domain={[0, 100]} tick={TICK_SM} />
          <YAxis dataKey="storeName" type="category" width={100} tick={TICK_XS} />
          <Tooltip formatter={(v) => `${v}%`} contentStyle={TOOLTIP_STYLE} />
          <Bar dataKey="pct" name="Attendance %" radius={BAR_RADIUS}>
            {filtered.map((s) => <Cell key={s.storeId} fill={pctBg(s.pct)} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

export const BrandChart = ({ brandStats }) => {
  const filtered = brandStats?.filter(b => b.brand) || [];
  if (!filtered.length) return <div className="text-center py-8 text-muted-foreground text-sm">No brand data</div>;
  return (
    <div data-testid="brand-chart">
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={filtered} margin={CHART_MARGIN}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="brand" tick={TICK_XS} angle={-30} textAnchor="end" height={60} />
          <YAxis domain={[0, 100]} tick={TICK_SM} />
          <Tooltip formatter={(v) => `${v}%`} contentStyle={TOOLTIP_STYLE} />
          <Bar dataKey="pct" name="Attendance %" radius={BAR_RADIUS}>
            {filtered.map((b) => <Cell key={b.brand} fill={pctBg(b.pct)} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};
