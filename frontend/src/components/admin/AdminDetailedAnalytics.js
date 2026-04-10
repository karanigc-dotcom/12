import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Download } from 'lucide-react';
import { toast } from 'sonner';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import AnalyticsSummaryCards from './AnalyticsSummaryCards';
import MobileAuditAnalyticsCard from './MobileAuditAnalyticsCard';
import AnalyticsCharts from './AnalyticsCharts';
import StorePerformanceTable from './StorePerformanceTable';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const AdminDetailedAnalytics = ({ apiPrefix }) => {
  const base = apiPrefix ? `${BACKEND_URL}${apiPrefix}` : `${API}/admin`;
  const [period, setPeriod] = useState('monthly');
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState(null);
  const [exporting, setExporting] = useState(false);
  const [filters, setFilters] = useState({ startDate: '', endDate: '', storeId: 'all' });
  const [stores, setStores] = useState([]);

  useEffect(() => {
    fetchStores();
    fetchDetailedAnalytics();
  }, [period]);

  const fetchStores = async () => {
    try {
      const response = await axios.get(`${base}/stores`);
      setStores(response.data);
    } catch (error) {
      console.error('Failed to fetch stores:', error);
    }
  };

  const fetchDetailedAnalytics = async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const params = new URLSearchParams({ period });
      if (filters.startDate) params.append('start_date', filters.startDate);
      if (filters.endDate) params.append('end_date', filters.endDate);
      if (filters.storeId && filters.storeId !== 'all') params.append('store_id', filters.storeId);
      const response = await axios.get(`${base}/detailed-analytics?${params.toString()}`);
      setAnalytics(response.data);
    } catch (error) {
      console.error('Failed to fetch analytics:', error);
      setLoadError(error.response?.data?.detail || error.message || 'Failed to load analytics — server may be busy');
      toast.error('Failed to load analytics — retrying may help');
    } finally {
      setLoading(false);
    }
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      const response = await axios.get(`${base}/export-report?period=${period}`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `RetailFlow_System_Report_${period}_${new Date().toISOString().split('T')[0]}.xlsx`);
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

  if (loading) {
    return <div className="flex items-center justify-center py-12">Loading analytics...</div>;
  }

  if (loadError) {
    return (
      <div className="text-center py-12 space-y-4">
        <p className="text-red-600 font-medium">Failed to load analytics</p>
        <p className="text-sm text-muted-foreground">{loadError}</p>
        <Button onClick={fetchDetailedAnalytics} variant="outline">Retry</Button>
      </div>
    );
  }

  if (!analytics) {
    return <div className="flex items-center justify-center py-12">No analytics data available</div>;
  }

  const filteredStoreSummary = filters.storeId === 'all'
    ? Object.entries(analytics.storeSummary)
    : Object.entries(analytics.storeSummary).filter(([storeId]) => storeId === filters.storeId);

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold">System Analytics</h2>
          <p className="text-sm text-muted-foreground mt-1">
            Comprehensive performance tracking across all stores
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
            endpoint={`${apiPrefix || '/admin'}/export-analytics-pdf?period=${period}`}
            filename={`ValuePlus_Analytics_${period}_${new Date().toISOString().split('T')[0]}.pdf`}
            label="PDF"
            testId="analytics-pdf-btn"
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
                  {stores.map((store) => (
                    <SelectItem key={store.id} value={store.storeId}>
                      {store.name} ({store.storeId})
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

      <AnalyticsSummaryCards analytics={analytics} />
      <MobileAuditAnalyticsCard mobileAuditAnalytics={analytics.mobileAuditAnalytics} />
      <AnalyticsCharts chartData={analytics.chartData} monthlyChartData={analytics.monthlyChartData} />
      <StorePerformanceTable filteredStoreSummary={filteredStoreSummary} />
    </div>
  );
};

export default AdminDetailedAnalytics;
