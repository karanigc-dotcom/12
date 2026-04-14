import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Input } from '@/components/ui/input';
import { Flame, Clock, Target, Phone, Filter, RotateCcw, Download } from 'lucide-react';
import LeadDetailDrawer from '@/components/crm/LeadDetailDrawer';
import { HeadBreakdownTable, StorePerformanceRow } from './PowerLeadsParts';
import { devLog } from '@/utils/logger';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const PowerLeads = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [expandedStore, setExpandedStore] = useState(null);
  const [storeLeads, setStoreLeads] = useState([]);
  const [selectedLead, setSelectedLead] = useState(null);
  const [options, setOptions] = useState({ stores: [], heads: [] });
  const [filterHead, setFilterHead] = useState('all');
  const [filterStore, setFilterStore] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const fetchOptions = useCallback(async () => {
    try { const r = await axios.get(`${API}/leads/filter-options`); setOptions(r.data); }
    catch (err) { devLog('Failed to load filter options:', err.message); }
  }, []);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (filterHead !== 'all') params.append('retail_head_id', filterHead);
      if (filterStore !== 'all') params.append('store_id', filterStore);
      if (dateFrom) params.append('date_from', dateFrom);
      if (dateTo) params.append('date_to', dateTo);
      const r = await axios.get(`${API}/leads/dashboard/power?${params}`);
      setData(r.data);
    } catch (err) { devLog('Failed to load power leads:', err.message); }
    finally { setLoading(false); }
  }, [filterHead, filterStore, dateFrom, dateTo]);

  useEffect(() => { fetchOptions(); }, [fetchOptions]);
  useEffect(() => { fetchData(); }, [fetchData]);

  const toggleStore = async (storeId) => {
    if (expandedStore === storeId) { setExpandedStore(null); return; }
    setExpandedStore(storeId);
    try { const r = await axios.get(`${API}/leads/list?store_id=${storeId}&page_size=50`); setStoreLeads(r.data.leads || []); }
    catch (err) { devLog('Failed to load store leads:', err.message); }
  };

  const handleExportLeads = async () => {
    try {
      toast.info('Generating Excel...');
      const res = await axios.get(`${API}/leads/export-excel`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a'); link.href = url;
      link.setAttribute('download', `Leads_Export_${new Date().toISOString().split('T')[0]}.xlsx`);
      document.body.appendChild(link); link.click(); link.remove();
      toast.success('Export downloaded');
    } catch { toast.error('Export failed'); }
  };

  if (loading && !data) return <div className="text-center py-8 text-muted-foreground">Loading lead data...</div>;
  if (!data) return <div className="text-center py-8 text-red-500">Failed to load</div>;

  const summary = data.summary || {};
  const hasFilters = filterHead !== 'all' || filterStore !== 'all' || dateFrom || dateTo;

  return (
    <div className="space-y-4">
      {/* Header with Export */}
      <div className="flex items-center justify-end">
        <Button variant="outline" size="sm" onClick={handleExportLeads} data-testid="power-export-leads-btn">
          <Download className="w-3.5 h-3.5 mr-1.5" />Export Leads
        </Button>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
        <Card className="border-none bg-blue-50" data-testid="power-leads-total">
          <CardContent className="p-3 flex items-center gap-2"><Target className="w-4 h-4 text-blue-600" />
            <div><div className="text-xl font-bold text-blue-600">{summary.totalLeads || 0}</div><div className="text-[9px] uppercase text-muted-foreground">Total</div></div>
          </CardContent></Card>
        <Card className="border-none bg-indigo-50" data-testid="power-leads-contacted">
          <CardContent className="p-3 flex items-center gap-2"><Phone className="w-4 h-4 text-indigo-600" />
            <div><div className="text-xl font-bold text-indigo-600">{summary.contacted || 0}</div><div className="text-[9px] uppercase text-muted-foreground">Contacted ({summary.contactedRate || 0}%)</div></div>
          </CardContent></Card>
        <Card className="border-none bg-red-50" data-testid="power-leads-hot">
          <CardContent className="p-3 flex items-center gap-2"><Flame className="w-4 h-4 text-red-600" />
            <div><div className="text-xl font-bold text-red-600">{summary.hotLeads || 0}</div><div className="text-[9px] uppercase text-muted-foreground">Hot Leads</div></div>
          </CardContent></Card>
        <Card className="border-none bg-yellow-50" data-testid="power-leads-overdue">
          <CardContent className="p-3 flex items-center gap-2"><Clock className="w-4 h-4 text-yellow-600" />
            <div><div className="text-xl font-bold text-yellow-600">{summary.overdueFollowups || 0}</div><div className="text-[9px] uppercase text-muted-foreground">Overdue</div></div>
          </CardContent></Card>
        <Card className="border-none bg-green-50" data-testid="power-leads-won">
          <CardContent className="p-3 flex items-center gap-2"><Target className="w-4 h-4 text-green-600" />
            <div><div className="text-xl font-bold text-green-600">{summary.closedWon || 0}</div><div className="text-[9px] uppercase text-muted-foreground">Won ({summary.conversionRate || 0}%)</div></div>
          </CardContent></Card>
      </div>

      {/* Filters */}
      <Card className="p-3" data-testid="power-leads-filters">
        <div className="flex flex-wrap items-center gap-3">
          <Filter className="w-4 h-4 text-muted-foreground" />
          <Select value={filterHead} onValueChange={v => { setFilterHead(v); setFilterStore('all'); }}>
            <SelectTrigger className="w-[180px] h-8 text-xs"><SelectValue placeholder="All Heads" /></SelectTrigger>
            <SelectContent><SelectItem value="all">All Heads</SelectItem>
              {(options.heads || []).map(h => <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={filterStore} onValueChange={setFilterStore}>
            <SelectTrigger className="w-[180px] h-8 text-xs"><SelectValue placeholder="All Stores" /></SelectTrigger>
            <SelectContent><SelectItem value="all">All Stores</SelectItem>
              {(options.stores || []).map(s => <SelectItem key={s.storeId} value={s.storeId}>{s.name}</SelectItem>)}
            </SelectContent>
          </Select>
          <Input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)} className="w-36 h-8 text-xs" />
          <Input type="date" value={dateTo} onChange={e => setDateTo(e.target.value)} className="w-36 h-8 text-xs" />
          {hasFilters && (
            <Button variant="ghost" size="sm" className="h-8" onClick={() => { setFilterHead('all'); setFilterStore('all'); setDateFrom(''); setDateTo(''); }}>
              <RotateCcw className="w-3 h-3 mr-1" />Reset
            </Button>
          )}
        </div>
      </Card>

      {/* Head Breakdown Table */}
      <HeadBreakdownTable headBreakdown={data.headBreakdown} />

      {/* Store Performance */}
      <Card data-testid="power-store-performance">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-medium flex items-center gap-2"><Target className="w-4 h-4" />Store Performance</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {(data.stores || []).length === 0
            ? <p className="text-sm text-muted-foreground text-center py-6">No lead data for your area</p>
            : <div className="divide-y">
                {data.stores.map(store => (
                  <StorePerformanceRow key={store.storeId} store={store}
                    isExpanded={expandedStore === store.storeId}
                    onToggle={() => toggleStore(store.storeId)}
                    storeLeads={expandedStore === store.storeId ? storeLeads : []}
                    onSelectLead={setSelectedLead} />
                ))}
              </div>
          }
        </CardContent>
      </Card>

      {selectedLead && <LeadDetailDrawer lead={selectedLead} onClose={() => setSelectedLead(null)}
        onRefresh={() => { setSelectedLead(null); fetchData(); }} />}
    </div>
  );
};

export default PowerLeads;
