import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts';
import { Download, Clock, CheckCircle, XCircle } from 'lucide-react';
import { toast } from 'sonner';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';
import { AuditStatsPanel, StoreSummaryTable } from './AnalyticsSubComponents';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const TOOLTIP_STYLE = { backgroundColor: '#FFFFFF', border: '1px solid #E2E8F0', borderRadius: '8px' };
const formatShortDate = (v) => new Date(v).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
const formatDayOnly = (v) => new Date(v).toLocaleDateString('en-US', { day: 'numeric' });
const formatFullDate = (v) => new Date(v).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });

const COMPLETION_COLORS = ['#10B981', '#F59E0B', '#EF4444'];
const BAR_RADIUS = [2, 2, 0, 0];

const DetailedAnalytics = () => {
  const [period, setPeriod] = useState('monthly');
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [filters, setFilters] = useState({ startDate: '', endDate: '', storeId: 'all' });

  const fetchDetailedAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const response = await axios.get(`${API}/head/detailed-analytics?period=${period}`);
      setAnalytics(response.data);
    } catch (error) {
      toast.error('Failed to load analytics');
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => { fetchDetailedAnalytics(); }, [fetchDetailedAnalytics]);

  const handleExport = async () => {
    setExporting(true);
    try {
      const response = await axios.get(`${API}/head/export-report?period=${period}`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `RetailFlow_Report_${period}_${new Date().toISOString().split('T')[0]}.xlsx`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast.success('Report exported successfully!');
    } catch (error) {
      toast.error('Failed to export report');
    } finally {
      setExporting(false);
    }
  };

  if (loading || !analytics) {
    return <div className="flex items-center justify-center py-12">Loading analytics...</div>;
  }

  const completionData = [
    { name: 'On Time', value: analytics.onTimeCount, color: '#10B981' },
    { name: 'Late', value: analytics.lateCount, color: '#F59E0B' },
    { name: 'Not Submitted', value: analytics.notSubmittedCount, color: '#EF4444' },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold">Detailed Analytics</h2>
          <p className="text-sm text-muted-foreground mt-1">Comprehensive performance tracking for your stores</p>
        </div>
        <div className="flex space-x-2">
          <Button variant={period === 'daily' ? 'default' : 'outline'} size="sm" onClick={() => setPeriod('daily')} data-testid="analytics-daily-button">Daily</Button>
          <Button variant={period === 'monthly' ? 'default' : 'outline'} size="sm" onClick={() => setPeriod('monthly')} data-testid="analytics-monthly-button">Monthly</Button>
          <Button onClick={handleExport} disabled={exporting} className="btn-primary" data-testid="export-report-button">
            <Download className="w-4 h-4 mr-2" />{exporting ? 'Exporting...' : 'Export Excel'}
          </Button>
          <PdfDownloadButton endpoint={`/head/export-analytics-pdf?period=${period}`}
            filename={`ValuePlus_Analytics_${period}_${new Date().toISOString().split('T')[0]}.pdf`} label="PDF" testId="head-analytics-pdf-btn" />
        </div>
      </div>

      {/* Filters */}
      <Card data-testid="filters-card">
        <CardHeader>
          <CardTitle className="text-base">Advanced Filters</CardTitle>
          <CardDescription>Filter analytics by date range and store</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <Label className="text-sm">Start Date</Label>
              <Input type="date" value={filters.startDate} onChange={(e) => setFilters({ ...filters, startDate: e.target.value })} className="mt-1" data-testid="filter-start-date" />
            </div>
            <div>
              <Label className="text-sm">End Date</Label>
              <Input type="date" value={filters.endDate} onChange={(e) => setFilters({ ...filters, endDate: e.target.value })} className="mt-1" data-testid="filter-end-date" />
            </div>
            <div>
              <Label className="text-sm">Store</Label>
              <Select value={filters.storeId} onValueChange={(value) => setFilters({ ...filters, storeId: value })}>
                <SelectTrigger className="mt-1" data-testid="filter-store-select"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Stores</SelectItem>
                  {Object.entries(analytics.storeSummary).map(([storeId, d]) => (
                    <SelectItem key={storeId} value={storeId}>{d.storeName} ({storeId})</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="flex items-end space-x-2">
              <Button onClick={() => { fetchDetailedAnalytics(); toast.success('Filters applied'); }} className="btn-primary" data-testid="apply-filters-button">Apply</Button>
              <Button variant="outline" onClick={() => { setFilters({ startDate: '', endDate: '', storeId: 'all' }); fetchDetailedAnalytics(); toast.success('Filters reset'); }} data-testid="reset-filters-button">Reset</Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {[
          { label: 'On Time Submissions', value: analytics.onTimeCount, color: 'text-green-600', icon: CheckCircle, testId: 'on-time-card' },
          { label: 'Late Submissions', value: analytics.lateCount, color: 'text-yellow-600', icon: Clock, testId: 'late-card' },
          { label: 'Not Submitted', value: analytics.notSubmittedCount, color: 'text-red-600', icon: XCircle, testId: 'not-submitted-card' },
        ].map((c) => {
          const Icon = c.icon;
          return (
            <Card key={c.testId} data-testid={c.testId}>
              <CardHeader className="pb-3">
                <CardDescription className="text-xs uppercase tracking-wider flex items-center">
                  <Icon className={`w-4 h-4 mr-1 ${c.color}`} />{c.label}
                </CardDescription>
              </CardHeader>
              <CardContent><div className={`text-4xl font-bold ${c.color}`}>{c.value}</div></CardContent>
            </Card>
          );
        })}
      </div>

      {/* Mobile Audit Analytics */}
      <AuditStatsPanel analytics={analytics.mobileAuditAnalytics} />

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card data-testid="trend-chart">
          <CardHeader>
            <CardTitle className="text-lg">{period === 'daily' ? '7-Day' : '30-Day'} Completion Trend</CardTitle>
            <CardDescription>Track daily task completion patterns</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={300}>
              <LineChart data={period === 'daily' ? analytics.chartData : analytics.monthlyChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="date" stroke="#64748B" fontSize={12} tickFormatter={formatShortDate} />
                <YAxis stroke="#64748B" fontSize={12} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Line type="monotone" dataKey="completed" stroke="#10B981" strokeWidth={2} name="Completed" />
                <Line type="monotone" dataKey="pending" stroke="#F59E0B" strokeWidth={2} name="Pending" />
                <Line type="monotone" dataKey="onTime" stroke="#3B82F6" strokeWidth={2} name="On Time" />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card data-testid="completion-chart">
          <CardHeader>
            <CardTitle className="text-lg">Task Completion Status</CardTitle>
            <CardDescription>Overall submission breakdown</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={300}>
              <PieChart>
                <Pie data={completionData} cx="50%" cy="50%" labelLine={false}
                  label={({ name, percent }) => `${name}: ${(percent * 100).toFixed(0)}%`}
                  outerRadius={100} fill="#8884d8" dataKey="value">
                  {completionData.map((entry, index) => (
                    <Cell key={`cell-${entry.name}`} fill={COMPLETION_COLORS[index]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Monthly Bar Chart */}
      <Card data-testid="monthly-chart">
        <CardHeader>
          <CardTitle className="text-lg">30-Day Monthly Trend</CardTitle>
          <CardDescription>Monthly submission overview with daily breakdown</CardDescription>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={analytics.monthlyChartData || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis dataKey="date" stroke="#64748B" fontSize={10} tickFormatter={formatDayOnly} interval={2} />
              <YAxis stroke="#64748B" fontSize={12} />
              <Tooltip contentStyle={TOOLTIP_STYLE} labelFormatter={formatFullDate} />
              <Legend />
              <Bar dataKey="completed" fill="#10B981" name="Completed" radius={BAR_RADIUS} />
              <Bar dataKey="pending" fill="#F59E0B" name="Pending" radius={BAR_RADIUS} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      {/* Store Summary Table */}
      <StoreSummaryTable storeSummary={analytics.storeSummary} storeFilter={filters.storeId} />
    </div>
  );
};

export default DetailedAnalytics;
