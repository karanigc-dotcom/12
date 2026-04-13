import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Input } from '@/components/ui/input';
import { Flame, Clock, Store, Target, Phone, Eye, ChevronDown, ChevronUp, Filter, RotateCcw, Users, Building2, Download } from 'lucide-react';
import LeadDetailDrawer from '@/components/crm/LeadDetailDrawer';
import { devLog } from '@/utils/logger';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const PowerLeads = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [expandedStore, setExpandedStore] = useState(null);
  const [storeLeads, setStoreLeads] = useState([]);
  const [selectedLead, setSelectedLead] = useState(null);
  const [options, setOptions] = useState({ retailHeads: [], stores: [], promoters: [] });
  const [filterHead, setFilterHead] = useState('all');
  const [filterStore, setFilterStore] = useState('all');
  const [filterPromoter, setFilterPromoter] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const fetchOptions = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/leads/filter-options`);
      setOptions(res.data);
    } catch (err) { devLog('Failed to load filter options:', err.message); }
  }, []);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (filterHead && filterHead !== 'all') params.append('retail_head_id', filterHead);
      if (filterStore && filterStore !== 'all') params.append('store_id', filterStore);
      if (filterPromoter && filterPromoter !== 'all') params.append('promoter_id', filterPromoter);
      if (dateFrom) params.append('date_from', dateFrom);
      if (dateTo) params.append('date_to', dateTo);
      const res = await axios.get(`${API}/leads/dashboard/power?${params}`);
      setData(res.data);
    } catch (err) {
      devLog('Failed to load power lead dashboard:', err.message);
    } finally {
      setLoading(false);
    }
  }, [filterHead, filterStore, filterPromoter, dateFrom, dateTo]);

  useEffect(() => { fetchOptions(); }, [fetchOptions]);
  useEffect(() => { fetchData(); }, [fetchData]);

  const clearFilters = () => {
    setFilterHead('all'); setFilterStore('all'); setFilterPromoter('all');
    setDateFrom(''); setDateTo('');
  };
  const hasFilters = filterHead !== 'all' || filterStore !== 'all' || filterPromoter !== 'all' || dateFrom || dateTo;

  const toggleStore = useCallback(async (storeId) => {
    if (expandedStore === storeId) { setExpandedStore(null); return; }
    setExpandedStore(storeId);
    try {
      const res = await axios.get(`${API}/leads/list?store_id=${storeId}&page_size=50`);
      setStoreLeads(res.data.leads || []);
    } catch (err) { devLog('Failed to load store leads:', err.message); }
  }, [expandedStore]);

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
        <Card className="bg-blue-50 border-none" data-testid="power-leads-total">
          <CardContent className="p-3 flex items-center gap-2">
            <Target className="w-4 h-4 text-blue-600" />
            <div>
              <div className="text-xl font-bold text-blue-600">{summary.totalLeads || 0}</div>
              <div className="text-[9px] uppercase text-muted-foreground">Total</div>
            </div>
          </CardContent>
        </Card>
        <Card className="bg-indigo-50 border-none" data-testid="power-leads-contacted">
          <CardContent className="p-3 flex items-center gap-2">
            <Phone className="w-4 h-4 text-indigo-600" />
            <div>
              <div className="text-xl font-bold text-indigo-600">{summary.contacted || 0}</div>
              <div className="text-[9px] uppercase text-muted-foreground">Contacted ({summary.contactedRate || 0}%)</div>
            </div>
          </CardContent>
        </Card>
        <Card className="bg-red-50 border-none" data-testid="power-leads-hot">
          <CardContent className="p-3 flex items-center gap-2">
            <Flame className="w-4 h-4 text-red-600" />
            <div>
              <div className="text-xl font-bold text-red-600">{summary.hotLeads || 0}</div>
              <div className="text-[9px] uppercase text-muted-foreground">Hot Leads</div>
            </div>
          </CardContent>
        </Card>
        <Card className="bg-yellow-50 border-none" data-testid="power-leads-overdue">
          <CardContent className="p-3 flex items-center gap-2">
            <Clock className="w-4 h-4 text-yellow-600" />
            <div>
              <div className="text-xl font-bold text-yellow-600">{summary.overdueFollowups || 0}</div>
              <div className="text-[9px] uppercase text-muted-foreground">Overdue</div>
            </div>
          </CardContent>
        </Card>
        <Card className="bg-green-50 border-none" data-testid="power-leads-won">
          <CardContent className="p-3 flex items-center gap-2">
            <Target className="w-4 h-4 text-green-600" />
            <div>
              <div className="text-xl font-bold text-green-600">{summary.closedWon || 0}</div>
              <div className="text-[9px] uppercase text-muted-foreground">Won ({summary.conversionRate || 0}%)</div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Filters */}
      <Card className="border-dashed" data-testid="power-leads-filters">
        <CardContent className="p-3">
          <div className="flex items-center gap-2 mb-2">
            <Filter className="w-4 h-4 text-muted-foreground" />
            <span className="text-xs font-semibold uppercase text-muted-foreground">Filters</span>
            {hasFilters && (
              <Button variant="ghost" size="sm" onClick={clearFilters} className="ml-auto h-7 text-xs" data-testid="power-filter-clear">
                <RotateCcw className="w-3 h-3 mr-1" />Clear
              </Button>
            )}
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
            <Select value={filterHead} onValueChange={(v) => { setFilterHead(v); setFilterStore('all'); }}>
              <SelectTrigger className="text-xs h-9" data-testid="power-filter-head">
                <SelectValue placeholder="Retail Head" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Heads</SelectItem>
                {(options.retailHeads || []).map((h) => (
                  <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={filterStore} onValueChange={setFilterStore}>
              <SelectTrigger className="text-xs h-9" data-testid="power-filter-store">
                <SelectValue placeholder="Store" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Stores</SelectItem>
                {(options.stores || []).map((s) => (
                  <SelectItem key={s.storeId} value={s.storeId}>{s.name || s.storeId}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={filterPromoter} onValueChange={setFilterPromoter}>
              <SelectTrigger className="text-xs h-9" data-testid="power-filter-promoter">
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
              className="text-xs h-9" data-testid="power-filter-from" />
            <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)}
              className="text-xs h-9" data-testid="power-filter-to" />
          </div>
        </CardContent>
      </Card>

      {/* Head Breakdown */}
      {(data.headBreakdown || []).length > 0 && (
        <Card data-testid="power-head-breakdown">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <Building2 className="w-4 h-4" />Retail Head Performance
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left py-2 px-3 font-medium">Retail Head</th>
                    <th className="text-center py-2 px-3 font-medium">Stores</th>
                    <th className="text-center py-2 px-3 font-medium">Total Leads</th>
                    <th className="text-center py-2 px-3 font-medium">Contacted</th>
                    <th className="text-center py-2 px-3 font-medium">Ctd %</th>
                    <th className="text-center py-2 px-3 font-medium">Won</th>
                    <th className="text-center py-2 px-3 font-medium">Lost</th>
                    <th className="text-center py-2 px-3 font-medium">Hot</th>
                    <th className="text-center py-2 px-3 font-medium">Won %</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data.headBreakdown.map((h) => (
                    <tr key={h.retailHeadId}>
                      <td className="py-2 px-3 font-medium">{h.retailHeadEmail || h.retailHeadId}</td>
                      <td className="py-2 px-3 text-center">{h.storeCount}</td>
                      <td className="py-2 px-3 text-center">{h.totalLeads}</td>
                      <td className="py-2 px-3 text-center text-indigo-600 font-medium">{h.contacted || 0}</td>
                      <td className="py-2 px-3 text-center text-indigo-600">{h.contactedRate || 0}%</td>
                      <td className="py-2 px-3 text-center text-green-600 font-semibold">{h.closedWon}</td>
                      <td className="py-2 px-3 text-center text-red-500">{h.closedLost}</td>
                      <td className="py-2 px-3 text-center">
                        {h.hotPending > 0 && <Badge className="bg-red-500 text-white text-[9px] px-1.5">{h.hotPending}</Badge>}
                      </td>
                      <td className="py-2 px-3 text-center">
                        <div className="flex items-center justify-center gap-2">
                          <div className="w-12 bg-gray-200 rounded-full h-2">
                            <div className="bg-blue-500 h-2 rounded-full" style={{ width: `${Math.min(h.conversionRate, 100)}%` }} />
                          </div>
                          <span className="text-xs">{h.conversionRate}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Store Performance */}
      <Card data-testid="power-store-performance">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <Target className="w-4 h-4" />Store Performance
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {(data.stores || []).length === 0 ? (
            <p className="text-sm text-muted-foreground text-center py-6">No lead data for your area</p>
          ) : (
            <div className="divide-y">
              {data.stores.map((store) => (
                <div key={store.storeId}>
                  <div className="flex items-center justify-between p-3 cursor-pointer hover:bg-muted/30"
                    onClick={() => toggleStore(store.storeId)} data-testid={`power-store-${store.storeId}`}>
                    <div className="flex-1 min-w-0">
                      <div className="font-medium text-sm">{store.storeName}</div>
                      <div className="flex items-center gap-3 text-xs text-muted-foreground mt-0.5">
                        <span className="text-muted-foreground/70">{store.retailHeadEmail}</span>
                        <span>{store.totalLeads} leads</span>
                        <span className="text-indigo-600">{store.contacted || 0} contacted ({store.contactedRate || 0}%)</span>
                        <span className="text-green-600">{store.closedWon} won</span>
                        <span className="font-medium">{store.conversionRate}%</span>
                        {store.hotPending > 0 && <Badge className="bg-red-500 text-white text-[9px] px-1 py-0">{store.hotPending} hot</Badge>}
                        {store.escalations > 0 && <Badge className="bg-orange-500 text-white text-[9px] px-1 py-0">{store.escalations} esc</Badge>}
                      </div>
                    </div>
                    {expandedStore === store.storeId ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                  </div>
                  {expandedStore === store.storeId && (
                    <div className="bg-muted/20 border-t p-2 space-y-1.5">
                      {storeLeads.length === 0 ? (
                        <p className="text-xs text-muted-foreground text-center py-3">No leads</p>
                      ) : storeLeads.map((lead) => (
                        <div key={lead.id} className="flex items-center justify-between bg-white p-2 rounded border text-xs">
                          <div className="flex-1 min-w-0">
                            <span className="font-medium">{lead.customerName}</span>
                            <span className="ml-2 text-muted-foreground">{lead.productInterested}</span>
                            <div className="flex items-center gap-2 mt-0.5">
                              <Badge variant="outline" className="text-[9px]">{lead.status}</Badge>
                              <Badge className={`text-[9px] px-1 py-0 ${lead.priority === 'Hot' ? 'bg-red-500 text-white' : 'bg-gray-200'}`}>
                                {lead.aiScore?.temperature || lead.priority}
                              </Badge>
                              {lead.assignedPromoterName && (
                                <Badge variant="outline" className="text-[9px] bg-purple-50 text-purple-700 border-purple-200">
                                  {lead.assignedPromoterName}
                                </Badge>
                              )}
                            </div>
                          </div>
                          <div className="flex gap-1">
                            <a href={`tel:${lead.mobileNumber}`}>
                              <Button variant="ghost" size="sm" className="h-7 w-7 p-0 text-green-600"><Phone className="w-3.5 h-3.5" /></Button>
                            </a>
                            <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={() => setSelectedLead(lead)}>
                              <Eye className="w-3.5 h-3.5" />
                            </Button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Promoter Breakdown */}
      {(data.promoterBreakdown || []).length > 0 && (
        <Card data-testid="power-promoter-breakdown">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <Users className="w-4 h-4" />Promoter Performance
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left py-2 px-3 font-medium">Promoter</th>
                    <th className="text-center py-2 px-3 font-medium">Leads</th>
                    <th className="text-center py-2 px-3 font-medium">Won</th>
                    <th className="text-center py-2 px-3 font-medium">Lost</th>
                    <th className="text-center py-2 px-3 font-medium">Conv %</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data.promoterBreakdown.map((p) => (
                    <tr key={p.promoterId}>
                      <td className="py-2 px-3 font-medium">{p.promoterName}</td>
                      <td className="py-2 px-3 text-center">{p.totalLeads}</td>
                      <td className="py-2 px-3 text-center text-green-600 font-semibold">{p.closedWon}</td>
                      <td className="py-2 px-3 text-center text-red-500">{p.closedLost}</td>
                      <td className="py-2 px-3 text-center">
                        <div className="flex items-center justify-center gap-2">
                          <div className="w-12 bg-gray-200 rounded-full h-2">
                            <div className="bg-purple-500 h-2 rounded-full" style={{ width: `${Math.min(p.conversionRate, 100)}%` }} />
                          </div>
                          <span className="text-xs">{p.conversionRate}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {selectedLead && (
        <LeadDetailDrawer lead={selectedLead} onClose={() => setSelectedLead(null)}
          onRefresh={() => { setSelectedLead(null); fetchData(); }} />
      )}
    </div>
  );
};

export default PowerLeads;
