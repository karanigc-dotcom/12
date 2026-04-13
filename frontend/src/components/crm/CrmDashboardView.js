import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Flame, Clock, AlertTriangle, TrendingUp, CalendarCheck, Target, Filter, RotateCcw, Download } from 'lucide-react';
import { devLog } from '@/utils/logger';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const CrmDashboardView = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [retailHeads, setRetailHeads] = useState([]);
  const [selectedHead, setSelectedHead] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const fetchOptions = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/leads/filter-options`);
      setRetailHeads(res.data.retailHeads || []);
    } catch (err) { devLog('Failed to load filter options:', err.message); }
  }, []);

  const fetchDashboard = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (selectedHead && selectedHead !== 'all') params.append('retail_head_id', selectedHead);
      if (dateFrom) params.append('date_from', dateFrom);
      if (dateTo) params.append('date_to', dateTo);
      const res = await axios.get(`${API}/leads/dashboard/crm?${params}`);
      setData(res.data);
    } catch (err) {
      console.error('Failed to load CRM dashboard:', err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedHead, dateFrom, dateTo]);

  useEffect(() => { fetchOptions(); }, [fetchOptions]);
  useEffect(() => { fetchDashboard(); }, [fetchDashboard]);

  const clearFilters = () => { setSelectedHead('all'); setDateFrom(''); setDateTo(''); };

  const handleExportLeads = async () => {
    try {
      toast.info('Generating Excel...');
      const params = new URLSearchParams();
      if (selectedHead !== 'all') params.append('store_id', selectedHead);
      const res = await axios.get(`${API}/leads/export-excel?${params}`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a'); link.href = url;
      link.setAttribute('download', `Leads_Export_${new Date().toISOString().split('T')[0]}.xlsx`);
      document.body.appendChild(link); link.click(); link.remove();
      toast.success('Export downloaded');
    } catch { toast.error('Export failed'); }
  };

  if (loading) return <div className="text-center py-12 text-muted-foreground">Loading dashboard...</div>;
  if (!data) return <div className="text-center py-12 text-red-500">Failed to load dashboard</div>;

  const hasFilters = selectedHead !== 'all' || dateFrom || dateTo;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold mb-1">CRM Control Center</h2>
          <p className="text-sm text-muted-foreground">Real-time lead overview {data ? `• ${data.totalLeads} total leads` : ''}</p>
        </div>
        <Button size="sm" variant="outline" onClick={handleExportLeads} data-testid="crm-export-leads-btn">
          <Download className="w-4 h-4 mr-1.5" />Export Leads
        </Button>
      </div>

      {/* Filters */}
      <Card className="border-dashed" data-testid="crm-dashboard-filters">
        <CardContent className="p-3">
          <div className="flex items-center gap-2 mb-2">
            <Filter className="w-4 h-4 text-muted-foreground" />
            <span className="text-xs font-semibold uppercase text-muted-foreground">Filters</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
            <Select value={selectedHead} onValueChange={setSelectedHead}>
              <SelectTrigger className="text-xs h-9" data-testid="crm-filter-head">
                <SelectValue placeholder="Retail Head" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Retail Heads</SelectItem>
                {retailHeads.map((h) => (
                  <SelectItem key={h.id} value={h.id}>{h.email} ({h.role})</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)}
              className="text-xs h-9" placeholder="From" data-testid="crm-filter-from" />
            <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)}
              className="text-xs h-9" placeholder="To" data-testid="crm-filter-to" />
            {hasFilters && (
              <Button variant="ghost" size="sm" onClick={clearFilters} className="h-9 text-xs" data-testid="crm-filter-clear">
                <RotateCcw className="w-3 h-3 mr-1" />Clear
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Card className="bg-blue-50 border-none" data-testid="crm-card-totalLeads">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <Target className="w-4 h-4 text-blue-600" />
              <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">Total Leads</span>
            </div>
            <div className="text-3xl font-bold text-blue-600">{data.totalLeads || 0}</div>
          </CardContent>
        </Card>
        <Card className="bg-indigo-50 border-none" data-testid="crm-card-contacted">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <TrendingUp className="w-4 h-4 text-indigo-600" />
              <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">Contacted ({data.contactedRate || 0}%)</span>
            </div>
            <div className="text-3xl font-bold text-indigo-600">{data.contacted || 0}</div>
          </CardContent>
        </Card>
        <Card className="bg-green-50 border-none" data-testid="crm-card-closedWon">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <Target className="w-4 h-4 text-green-600" />
              <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">Won ({data.conversionRate || 0}%)</span>
            </div>
            <div className="text-3xl font-bold text-green-600">{data.closedWon || 0}</div>
          </CardContent>
        </Card>
        <Card className="bg-red-50 border-none" data-testid="crm-card-hotPending">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <Flame className="w-4 h-4 text-red-600" />
              <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">Hot Pending</span>
            </div>
            <div className="text-3xl font-bold text-red-600">{data.hotPending || 0}</div>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          { key: 'highProbNotClosed', label: 'High Prob. Open', icon: TrendingUp, color: 'text-orange-600', bg: 'bg-orange-50' },
          { key: 'overdueFollowups', label: 'Overdue Follow-ups', icon: Clock, color: 'text-yellow-600', bg: 'bg-yellow-50' },
          { key: 'todayFollowups', label: 'Today Follow-ups', icon: CalendarCheck, color: 'text-blue-600', bg: 'bg-blue-50' },
          { key: 'todayClosures', label: 'Today Closures', icon: Target, color: 'text-green-600', bg: 'bg-green-50' },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <Card key={card.key} className={`${card.bg} border-none shadow-sm`} data-testid={`crm-card-${card.key}`}>
              <CardContent className="p-4">
                <div className="flex items-center gap-2 mb-2">
                  <Icon className={`w-4 h-4 ${card.color}`} />
                  <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">{card.label}</span>
                </div>
                <div className={`text-3xl font-bold ${card.color}`}>{data[card.key] || 0}</div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Status & Priority Breakdown */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">By Status</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {Object.entries(data.byStatus || {}).map(([status, count]) => (
                <div key={status} className="flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">{status}</span>
                  <span className="font-semibold">{count}</span>
                </div>
              ))}
              {Object.keys(data.byStatus || {}).length === 0 && (
                <p className="text-xs text-muted-foreground">No leads yet</p>
              )}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">By Priority</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {Object.entries(data.byPriority || {}).map(([priority, count]) => (
                <div key={priority} className="flex justify-between items-center text-sm">
                  <div className="flex items-center gap-2">
                    <div className={`w-2 h-2 rounded-full ${priority === 'Hot' ? 'bg-red-500' : priority === 'Warm' ? 'bg-yellow-500' : 'bg-blue-400'}`} />
                    <span className="text-muted-foreground">{priority}</span>
                  </div>
                  <span className="font-semibold">{count}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};

export default CrmDashboardView;
