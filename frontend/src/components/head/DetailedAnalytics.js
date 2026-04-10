import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts';
import { Download, TrendingUp, Clock, CheckCircle, XCircle, AlertCircle, Smartphone, ShieldCheck, AlertTriangle } from 'lucide-react';
import { toast } from 'sonner';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const COLORS = ['#10B981', '#F59E0B', '#EF4444'];

const DetailedAnalytics = () => {
  const [period, setPeriod] = useState('monthly');
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [filters, setFilters] = useState({
    startDate: '',
    endDate: '',
    storeId: 'all'
  });

  useEffect(() => {
    fetchDetailedAnalytics();
  }, [period]);

  const fetchDetailedAnalytics = async () => {
    setLoading(true);
    try {
      const response = await axios.get(`${API}/head/detailed-analytics?period=${period}`);
      setAnalytics(response.data);
    } catch (error) {
      console.error('Failed to fetch analytics:', error);
      toast.error('Failed to load analytics');
    } finally {
      setLoading(false);
    }
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      const response = await axios.get(`${API}/head/export-report?period=${period}`, {
        responseType: 'blob',
      });
      
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `RetailFlow_Report_${period}_${new Date().toISOString().split('T')[0]}.xlsx`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      
      toast.success('Report exported successfully!');
    } catch (error) {
      console.error('Export failed:', error);
      toast.error('Failed to export report');
    } finally {
      setExporting(false);
    }
  };

  const applyFilters = () => {
    fetchDetailedAnalytics();
    toast.success('Filters applied');
  };

  const resetFilters = () => {
    setFilters({ startDate: '', endDate: '', storeId: 'all' });
    fetchDetailedAnalytics();
    toast.success('Filters reset');
  };

  if (loading || !analytics) {
    return <div className="flex items-center justify-center py-12">Loading analytics...</div>;
  }

  const completionData = [
    { name: 'On Time', value: analytics.onTimeCount, color: '#10B981' },
    { name: 'Late', value: analytics.lateCount, color: '#F59E0B' },
    { name: 'Not Submitted', value: analytics.notSubmittedCount, color: '#EF4444' },
  ];

  const filteredStoreSummary = filters.storeId === 'all'
    ? Object.entries(analytics.storeSummary)
    : Object.entries(analytics.storeSummary).filter(([storeId]) => storeId === filters.storeId);

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold">Detailed Analytics</h2>
          <p className="text-sm text-muted-foreground mt-1">
            Comprehensive performance tracking for your stores
          </p>
        </div>
        <div className="flex space-x-2">
          <Button
            variant={period === 'daily' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setPeriod('daily')}
            data-testid="analytics-daily-button"
          >
            Daily
          </Button>
          <Button
            variant={period === 'monthly' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setPeriod('monthly')}
            data-testid="analytics-monthly-button"
          >
            Monthly
          </Button>
          <Button
            onClick={handleExport}
            disabled={exporting}
            className="btn-primary"
            data-testid="export-report-button"
          >
            <Download className="w-4 h-4 mr-2" />
            {exporting ? 'Exporting...' : 'Export Excel'}
          </Button>
          <PdfDownloadButton
            endpoint={`/head/export-analytics-pdf?period=${period}`}
            filename={`ValuePlus_Analytics_${period}_${new Date().toISOString().split('T')[0]}.pdf`}
            label="PDF"
            testId="head-analytics-pdf-btn"
          />
        </div>
      </div>

      {/* Advanced Filters */}
      <Card data-testid="filters-card">
        <CardHeader>
          <CardTitle className="text-base">Advanced Filters</CardTitle>
          <CardDescription>Filter analytics by date range and store</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <Label className="text-sm">Start Date</Label>
              <Input
                type="date"
                value={filters.startDate}
                onChange={(e) => setFilters({ ...filters, startDate: e.target.value })}
                className="mt-1"
                data-testid="filter-start-date"
              />
            </div>
            <div>
              <Label className="text-sm">End Date</Label>
              <Input
                type="date"
                value={filters.endDate}
                onChange={(e) => setFilters({ ...filters, endDate: e.target.value })}
                className="mt-1"
                data-testid="filter-end-date"
              />
            </div>
            <div>
              <Label className="text-sm">Store</Label>
              <Select value={filters.storeId} onValueChange={(value) => setFilters({ ...filters, storeId: value })}>
                <SelectTrigger className="mt-1" data-testid="filter-store-select">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Stores</SelectItem>
                  {Object.entries(analytics.storeSummary).map(([storeId, data]) => (
                    <SelectItem key={storeId} value={storeId}>
                      {data.storeName} ({storeId})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="flex items-end space-x-2">
              <Button onClick={applyFilters} className="btn-primary" data-testid="apply-filters-button">
                Apply
              </Button>
              <Button variant="outline" onClick={resetFilters} data-testid="reset-filters-button">
                Reset
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card data-testid="on-time-card">
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase tracking-wider flex items-center">
              <CheckCircle className="w-4 h-4 mr-1 text-green-600" />
              On Time Submissions
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-4xl font-bold text-green-600">{analytics.onTimeCount}</div>
          </CardContent>
        </Card>

        <Card data-testid="late-card">
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase tracking-wider flex items-center">
              <Clock className="w-4 h-4 mr-1 text-yellow-600" />
              Late Submissions
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-4xl font-bold text-yellow-600">{analytics.lateCount}</div>
          </CardContent>
        </Card>

        <Card data-testid="not-submitted-card">
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase tracking-wider flex items-center">
              <XCircle className="w-4 h-4 mr-1 text-red-600" />
              Not Submitted
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-4xl font-bold text-red-600">{analytics.notSubmittedCount}</div>
          </CardContent>
        </Card>
      </div>

      {/* Mobile Audit Analytics */}
      {analytics.mobileAuditAnalytics && (
        <Card data-testid="mobile-audit-analytics-card">
          <CardHeader>
            <CardTitle className="text-lg flex items-center">
              <Smartphone className="w-5 h-5 mr-2 text-indigo-600" />
              Mobile Audit Analytics
            </CardTitle>
            <CardDescription>AI-verified serial number audit performance for your stores</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Weekly Stats */}
              <div className="p-4 bg-gradient-to-br from-indigo-50 to-purple-50 rounded-lg border border-indigo-100">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="font-semibold text-indigo-900">Weekly (Last 7 Days)</h3>
                  <span className={`text-2xl font-bold ${
                    analytics.mobileAuditAnalytics.weekly.correctPercentage >= 80 ? 'text-green-600' :
                    analytics.mobileAuditAnalytics.weekly.correctPercentage >= 50 ? 'text-yellow-600' :
                    'text-red-600'
                  }`} data-testid="weekly-audit-percentage">
                    {analytics.mobileAuditAnalytics.weekly.correctPercentage}%
                  </span>
                </div>
                <div className="space-y-2 text-sm">
                  <div className="flex justify-between items-center">
                    <span className="flex items-center text-gray-600">
                      <ShieldCheck className="w-4 h-4 mr-1 text-green-600" />
                      Verified
                    </span>
                    <span className="font-medium text-green-700">{analytics.mobileAuditAnalytics.weekly.verifiedAudits}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="flex items-center text-gray-600">
                      <AlertTriangle className="w-4 h-4 mr-1 text-yellow-600" />
                      Needs Review
                    </span>
                    <span className="font-medium text-yellow-700">{analytics.mobileAuditAnalytics.weekly.needsReviewAudits}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="flex items-center text-gray-600">
                      <XCircle className="w-4 h-4 mr-1 text-red-600" />
                      Failed
                    </span>
                    <span className="font-medium text-red-700">{analytics.mobileAuditAnalytics.weekly.failedAudits}</span>
                  </div>
                  <div className="pt-2 border-t border-indigo-200">
                    <div className="flex justify-between items-center">
                      <span className="text-gray-600">Total Audits</span>
                      <span className="font-semibold text-indigo-700">{analytics.mobileAuditAnalytics.weekly.totalAudits}</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Monthly Stats */}
              <div className="p-4 bg-gradient-to-br from-emerald-50 to-teal-50 rounded-lg border border-emerald-100">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="font-semibold text-emerald-900">Monthly (Last 30 Days)</h3>
                  <span className={`text-2xl font-bold ${
                    analytics.mobileAuditAnalytics.monthly.correctPercentage >= 80 ? 'text-green-600' :
                    analytics.mobileAuditAnalytics.monthly.correctPercentage >= 50 ? 'text-yellow-600' :
                    'text-red-600'
                  }`} data-testid="monthly-audit-percentage">
                    {analytics.mobileAuditAnalytics.monthly.correctPercentage}%
                  </span>
                </div>
                <div className="space-y-2 text-sm">
                  <div className="flex justify-between items-center">
                    <span className="flex items-center text-gray-600">
                      <ShieldCheck className="w-4 h-4 mr-1 text-green-600" />
                      Verified
                    </span>
                    <span className="font-medium text-green-700">{analytics.mobileAuditAnalytics.monthly.verifiedAudits}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="flex items-center text-gray-600">
                      <AlertTriangle className="w-4 h-4 mr-1 text-yellow-600" />
                      Needs Review
                    </span>
                    <span className="font-medium text-yellow-700">{analytics.mobileAuditAnalytics.monthly.needsReviewAudits}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="flex items-center text-gray-600">
                      <XCircle className="w-4 h-4 mr-1 text-red-600" />
                      Failed
                    </span>
                    <span className="font-medium text-red-700">{analytics.mobileAuditAnalytics.monthly.failedAudits}</span>
                  </div>
                  <div className="pt-2 border-t border-emerald-200">
                    <div className="flex justify-between items-center">
                      <span className="text-gray-600">Total Audits</span>
                      <span className="font-semibold text-emerald-700">{analytics.mobileAuditAnalytics.monthly.totalAudits}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Line Chart - Daily Trend */}
        <Card data-testid="trend-chart">
          <CardHeader>
            <CardTitle className="text-lg">{period === 'daily' ? '7-Day' : '30-Day'} Completion Trend</CardTitle>
            <CardDescription>Track daily task completion patterns</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={300}>
              <LineChart data={period === 'daily' ? analytics.chartData : analytics.monthlyChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis 
                  dataKey="date" 
                  stroke="#64748B"
                  fontSize={12}
                  tickFormatter={(value) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
                />
                <YAxis stroke="#64748B" fontSize={12} />
                <Tooltip 
                  contentStyle={{ backgroundColor: '#FFFFFF', border: '1px solid #E2E8F0', borderRadius: '8px' }}
                />
                <Legend />
                <Line type="monotone" dataKey="completed" stroke="#10B981" strokeWidth={2} name="Completed" />
                <Line type="monotone" dataKey="pending" stroke="#F59E0B" strokeWidth={2} name="Pending" />
                <Line type="monotone" dataKey="onTime" stroke="#3B82F6" strokeWidth={2} name="On Time" />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        {/* Pie Chart - Completion Status */}
        <Card data-testid="completion-chart">
          <CardHeader>
            <CardTitle className="text-lg">Task Completion Status</CardTitle>
            <CardDescription>Overall submission breakdown</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={300}>
              <PieChart>
                <Pie
                  data={completionData}
                  cx="50%"
                  cy="50%"
                  labelLine={false}
                  label={({ name, percent }) => `${name}: ${(percent * 100).toFixed(0)}%`}
                  outerRadius={100}
                  fill="#8884d8"
                  dataKey="value"
                >
                  {completionData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Monthly Chart (30 days) */}
      <Card data-testid="monthly-chart">
        <CardHeader>
          <CardTitle className="text-lg">30-Day Monthly Trend</CardTitle>
          <CardDescription>Monthly submission overview with daily breakdown</CardDescription>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={analytics.monthlyChartData || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis 
                dataKey="date" 
                stroke="#64748B"
                fontSize={10}
                tickFormatter={(value) => new Date(value).toLocaleDateString('en-US', { day: 'numeric' })}
                interval={2}
              />
              <YAxis stroke="#64748B" fontSize={12} />
              <Tooltip 
                contentStyle={{ backgroundColor: '#FFFFFF', border: '1px solid #E2E8F0', borderRadius: '8px' }}
                labelFormatter={(value) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}
              />
              <Legend />
              <Bar dataKey="completed" fill="#10B981" name="Completed" radius={[2, 2, 0, 0]} />
              <Bar dataKey="pending" fill="#F59E0B" name="Pending" radius={[2, 2, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      {/* Store-wise Summary Table */}
      <Card data-testid="store-summary-card">
        <CardHeader>
          <CardTitle className="text-lg">Store-wise Performance Summary</CardTitle>
          <CardDescription>Detailed breakdown by store</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left py-3 px-4 font-semibold text-sm">Store</th>
                  <th className="text-center py-3 px-4 font-semibold text-sm">Completed</th>
                  <th className="text-center py-3 px-4 font-semibold text-sm">Total</th>
                  <th className="text-center py-3 px-4 font-semibold text-sm">Completion Rate</th>
                  <th className="text-center py-3 px-4 font-semibold text-sm">On Time</th>
                  <th className="text-center py-3 px-4 font-semibold text-sm">Pending Reviews</th>
                </tr>
              </thead>
              <tbody>
                {filteredStoreSummary.map(([storeId, data]) => (
                  <tr key={storeId} className="border-b border-border hover:bg-secondary" data-testid={`store-row-${storeId}`}>
                    <td className="py-3 px-4">
                      <div className="font-medium">{data.storeName}</div>
                      <div className="text-xs text-muted-foreground">{storeId}</div>
                    </td>
                    <td className="text-center py-3 px-4">{data.completedTasks}</td>
                    <td className="text-center py-3 px-4">{data.totalTasks}</td>
                    <td className="text-center py-3 px-4">
                      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                        data.completionRate >= 80 ? 'bg-green-100 text-green-800' :
                        data.completionRate >= 50 ? 'bg-yellow-100 text-yellow-800' :
                        'bg-red-100 text-red-800'
                      }`}>
                        {data.completionRate}%
                      </span>
                    </td>
                    <td className="text-center py-3 px-4">{data.onTimeSubmissions}</td>
                    <td className="text-center py-3 px-4">
                      {data.pendingReviews > 0 ? (
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-yellow-100 text-yellow-800">
                          {data.pendingReviews}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">0</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};

export default DetailedAnalytics;
