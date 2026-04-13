import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { BarChart3, TrendingUp, Target, XCircle, Filter, RotateCcw, Users, Phone, Download } from 'lucide-react';
import { devLog } from '@/utils/logger';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const LeadReporting = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [options, setOptions] = useState({ retailHeads: [], stores: [], promoters: [] });
  const [selectedHead, setSelectedHead] = useState('all');
  const [selectedStore, setSelectedStore] = useState('all');
  const [selectedPromoter, setSelectedPromoter] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const fetchOptions = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/leads/filter-options`);
      setOptions(res.data);
    } catch (err) { devLog('Failed to load filter options:', err.message); }
  }, []);

  const fetchReport = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (selectedHead && selectedHead !== 'all') params.append('retail_head_id', selectedHead);
      if (selectedStore && selectedStore !== 'all') params.append('store_id', selectedStore);
      if (selectedPromoter && selectedPromoter !== 'all') params.append('promoter_id', selectedPromoter);
      if (dateFrom) params.append('date_from', dateFrom);
      if (dateTo) params.append('date_to', dateTo);
      const res = await axios.get(`${API}/leads/report/summary?${params}`);
      setData(res.data);
    } catch (err) {
      console.error('Failed to load lead report:', err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedHead, selectedStore, selectedPromoter, dateFrom, dateTo]);

  useEffect(() => { fetchOptions(); }, [fetchOptions]);
  useEffect(() => { fetchReport(); }, [fetchReport]);

  const clearFilters = () => {
    setSelectedHead('all'); setSelectedStore('all'); setSelectedPromoter('all');
    setDateFrom(''); setDateTo('');
  };
  const hasFilters = selectedHead !== 'all' || selectedStore !== 'all' || selectedPromoter !== 'all' || dateFrom || dateTo;

  const handleExportReport = async () => {
    try {
      toast.info('Generating report...');
      const params = new URLSearchParams();
      if (selectedHead !== 'all') params.append('retail_head_id', selectedHead);
      if (selectedStore !== 'all') params.append('store_id', selectedStore);
      if (selectedPromoter !== 'all') params.append('promoter_id', selectedPromoter);
      if (dateFrom) params.append('date_from', dateFrom);
      if (dateTo) params.append('date_to', dateTo);
      const res = await axios.get(`${API}/leads/export-report-excel?${params}`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a'); link.href = url;
      link.setAttribute('download', `Lead_Report_${new Date().toISOString().split('T')[0]}.xlsx`);
      document.body.appendChild(link); link.click(); link.remove();
      toast.success('Report downloaded');
    } catch { toast.error('Export failed'); }
  };

  const handleExportLeads = async () => {
    try {
      toast.info('Generating leads export...');
      const params = new URLSearchParams();
      if (selectedStore !== 'all') params.append('store_id', selectedStore);
      const res = await axios.get(`${API}/leads/export-excel?${params}`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a'); link.href = url;
      link.setAttribute('download', `Leads_Export_${new Date().toISOString().split('T')[0]}.xlsx`);
      document.body.appendChild(link); link.click(); link.remove();
      toast.success('Export downloaded');
    } catch { toast.error('Export failed'); }
  };

  if (loading && !data) return <div className="text-center py-12 text-muted-foreground">Loading reports...</div>;
  if (!data) return <div className="text-center py-12 text-red-500">Failed to load reports</div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-bold">Lead Reports</h2>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" onClick={handleExportLeads} data-testid="report-export-leads-btn">
            <Download className="w-4 h-4 mr-1.5" />Export Leads
          </Button>
          <Button size="sm" variant="outline" onClick={handleExportReport} data-testid="report-export-report-btn">
            <Download className="w-4 h-4 mr-1.5" />Export Report
          </Button>
        </div>
      </div>

      {/* Filters */}
      <Card className="border-dashed" data-testid="report-filters">
        <CardContent className="p-3">
          <div className="flex items-center gap-2 mb-2">
            <Filter className="w-4 h-4 text-muted-foreground" />
            <span className="text-xs font-semibold uppercase text-muted-foreground">Filters</span>
            {hasFilters && (
              <Button variant="ghost" size="sm" onClick={clearFilters} className="ml-auto h-7 text-xs" data-testid="report-filter-clear">
                <RotateCcw className="w-3 h-3 mr-1" />Clear
              </Button>
            )}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
            {(options.retailHeads || []).length > 0 && (
              <Select value={selectedHead} onValueChange={setSelectedHead}>
                <SelectTrigger className="text-xs h-9" data-testid="report-filter-head">
                  <SelectValue placeholder="Retail Head" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Heads</SelectItem>
                  {options.retailHeads.map((h) => (
                    <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            <Select value={selectedStore} onValueChange={setSelectedStore}>
              <SelectTrigger className="text-xs h-9" data-testid="report-filter-store">
                <SelectValue placeholder="Store" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Stores</SelectItem>
                {(options.stores || []).map((s) => (
                  <SelectItem key={s.storeId} value={s.storeId}>{s.name || s.storeId}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={selectedPromoter} onValueChange={setSelectedPromoter}>
              <SelectTrigger className="text-xs h-9" data-testid="report-filter-promoter">
                <SelectValue placeholder="Promoter" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Promoters</SelectItem>
                {(options.promoters || []).map((p) => (
                  <SelectItem key={p.id} value={p.id}>{p.name} ({p.brand})</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)}
              className="text-xs h-9" data-testid="report-filter-from" />
            <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)}
              className="text-xs h-9" data-testid="report-filter-to" />
          </div>
        </CardContent>
      </Card>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <Card className="bg-blue-50 border-none">
          <CardContent className="p-4 text-center">
            <BarChart3 className="w-5 h-5 mx-auto mb-1 text-blue-600" />
            <div className="text-2xl font-bold text-blue-600">{data.totalLeads}</div>
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Total Leads</div>
          </CardContent>
        </Card>
        <Card className="bg-indigo-50 border-none">
          <CardContent className="p-4 text-center">
            <Phone className="w-5 h-5 mx-auto mb-1 text-indigo-600" />
            <div className="text-2xl font-bold text-indigo-600">{data.contacted || 0}</div>
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Contacted ({data.contactedRate || 0}%)</div>
          </CardContent>
        </Card>
        <Card className="bg-green-50 border-none">
          <CardContent className="p-4 text-center">
            <Target className="w-5 h-5 mx-auto mb-1 text-green-600" />
            <div className="text-2xl font-bold text-green-600">{data.closedWon}</div>
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Won ({data.conversionRate}%)</div>
          </CardContent>
        </Card>
        <Card className="bg-red-50 border-none">
          <CardContent className="p-4 text-center">
            <XCircle className="w-5 h-5 mx-auto mb-1 text-red-500" />
            <div className="text-2xl font-bold text-red-500">{data.closedLost}</div>
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Closed Lost</div>
          </CardContent>
        </Card>
        <Card className="bg-purple-50 border-none">
          <CardContent className="p-4 text-center">
            <TrendingUp className="w-5 h-5 mx-auto mb-1 text-purple-600" />
            <div className="text-2xl font-bold text-purple-600">{data.active}</div>
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Active</div>
          </CardContent>
        </Card>
      </div>

      {/* Store-wise Conversion */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-medium">Store-wise Conversion</CardTitle>
        </CardHeader>
        <CardContent>
          {data.storeReport?.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left py-2 px-3 font-medium">Store</th>
                    <th className="text-center py-2 px-3 font-medium">Total</th>
                    <th className="text-center py-2 px-3 font-medium">Contacted</th>
                    <th className="text-center py-2 px-3 font-medium">Ctd %</th>
                    <th className="text-center py-2 px-3 font-medium">Won</th>
                    <th className="text-center py-2 px-3 font-medium">Won %</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data.storeReport.map((s) => (
                    <tr key={s.storeId}>
                      <td className="py-2 px-3">{s.storeName}</td>
                      <td className="py-2 px-3 text-center">{s.totalLeads}</td>
                      <td className="py-2 px-3 text-center text-indigo-600 font-medium">{s.contacted || 0}</td>
                      <td className="py-2 px-3 text-center text-indigo-600">{s.contactedRate || 0}%</td>
                      <td className="py-2 px-3 text-center text-green-600 font-medium">{s.closedWon}</td>
                      <td className="py-2 px-3 text-center">
                        <div className="flex items-center justify-center gap-2">
                          <div className="w-16 bg-gray-200 rounded-full h-2">
                            <div className="bg-green-500 h-2 rounded-full" style={{ width: `${Math.min(s.conversionRate, 100)}%` }} />
                          </div>
                          <span className="text-xs font-medium">{s.conversionRate}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground text-center py-4">No store data yet</p>
          )}
        </CardContent>
      </Card>

      {/* Promoter-wise Closures */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <Users className="w-4 h-4" />Promoter-wise Closures
          </CardTitle>
        </CardHeader>
        <CardContent>
          {data.promoterReport?.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm" data-testid="promoter-report-table">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left py-2 px-3 font-medium">Promoter</th>
                    <th className="text-left py-2 px-3 font-medium">Store</th>
                    <th className="text-center py-2 px-3 font-medium">Assigned</th>
                    <th className="text-center py-2 px-3 font-medium">Contacted</th>
                    <th className="text-center py-2 px-3 font-medium">Ctd %</th>
                    <th className="text-center py-2 px-3 font-medium">Won</th>
                    <th className="text-center py-2 px-3 font-medium">Lost</th>
                    <th className="text-center py-2 px-3 font-medium">Won %</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data.promoterReport.map((p) => (
                    <tr key={p.promoterId}>
                      <td className="py-2 px-3 font-medium">{p.promoterName}</td>
                      <td className="py-2 px-3 text-muted-foreground">{p.storeName}</td>
                      <td className="py-2 px-3 text-center">{p.totalLeads}</td>
                      <td className="py-2 px-3 text-center text-indigo-600 font-medium">{p.contacted || 0}</td>
                      <td className="py-2 px-3 text-center text-indigo-600">{p.contactedRate || 0}%</td>
                      <td className="py-2 px-3 text-center text-green-600 font-semibold">{p.closedWon}</td>
                      <td className="py-2 px-3 text-center text-red-500">{p.closedLost}</td>
                      <td className="py-2 px-3 text-center">
                        <div className="flex items-center justify-center gap-2">
                          <div className="w-16 bg-gray-200 rounded-full h-2">
                            <div className="bg-purple-500 h-2 rounded-full" style={{ width: `${Math.min(p.conversionRate, 100)}%` }} />
                          </div>
                          <span className="text-xs font-medium">{p.conversionRate}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground text-center py-4">No promoter closure data yet</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default LeadReporting;
