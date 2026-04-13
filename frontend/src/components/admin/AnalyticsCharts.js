import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';

const TOOLTIP_STYLE = { backgroundColor: '#FFFFFF', border: '1px solid #E2E8F0', borderRadius: '8px' };

const BAR_RADIUS = [2, 2, 0, 0];
const formatShortDate = (value) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
const formatDayOnly = (value) => new Date(value).toLocaleDateString('en-US', { day: 'numeric' });
const formatFullDate = (value) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });

const AnalyticsCharts = ({ chartData, monthlyChartData }) => (
  <>
    <Card data-testid="trend-chart">
      <CardHeader>
        <CardTitle className="text-lg">7-Day Submission Trend</CardTitle>
        <CardDescription>Track daily submission patterns across all stores</CardDescription>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
            <XAxis
              dataKey="date"
              stroke="#64748B"
              fontSize={12}
              tickFormatter={formatShortDate}
            />
            <YAxis stroke="#64748B" fontSize={12} />
            <Tooltip contentStyle={TOOLTIP_STYLE} />
            <Legend />
            <Line type="monotone" dataKey="completed" stroke="#10B981" strokeWidth={2} name="Completed" />
            <Line type="monotone" dataKey="pending" stroke="#F59E0B" strokeWidth={2} name="Pending" />
          </LineChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>

    <Card data-testid="monthly-chart">
      <CardHeader>
        <CardTitle className="text-lg">30-Day Monthly Trend</CardTitle>
        <CardDescription>Monthly submission overview with daily breakdown</CardDescription>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={monthlyChartData || []}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
            <XAxis
              dataKey="date"
              stroke="#64748B"
              fontSize={10}
              tickFormatter={formatDayOnly}
              interval={2}
            />
            <YAxis stroke="#64748B" fontSize={12} />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              labelFormatter={formatFullDate}
            />
            <Legend />
            <Bar dataKey="completed" fill="#10B981" name="Completed" radius={BAR_RADIUS} />
            <Bar dataKey="pending" fill="#F59E0B" name="Pending" radius={BAR_RADIUS} />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  </>
);

export default AnalyticsCharts;
