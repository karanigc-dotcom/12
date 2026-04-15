import { useState, useEffect, useCallback, useMemo } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Input } from '@/components/ui/input';
import { Flame, Clock, AlertTriangle, Store, Target, Phone, Eye, ChevronDown, ChevronUp, Filter, RotateCcw, Users, Mic, Download } from 'lucide-react';
import LeadDetailDrawer from '@/components/crm/LeadDetailDrawer';
import VoiceNotesDashboard from '@/components/crm/VoiceNotesDashboard';
import { HeadLeadSummaryCards, HeadLeadFilters } from '@/components/head/HeadLeadsParts';
import { devLog } from '@/utils/logger';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const HeadLeads = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [expandedStore, setExpandedStore] = useState(null);
  const [storeLeads, setStoreLeads] = useState([]);
  const [selectedLead, setSelectedLead] = useState(null);
  const [options, setOptions] = useState({ stores: [], promoters: [] });
  const [filterStore, setFilterStore] = useState('all');
  const [filterPromoter, setFilterPromoter] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [activeTab, setActiveTab] = useState('leads');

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
      if (filterStore && filterStore !== 'all') params.append('store_id', filterStore);
      if (filterPromoter && filterPromoter !== 'all') params.append('promoter_id', filterPromoter);
      if (dateFrom) params.append('date_from', dateFrom);
      if (dateTo) params.append('date_to', dateTo);
      const res = await axios.get(`${API}/leads/dashboard/head?${params}`);
      setData(res.data);
    } catch (err) {
      devLog('Failed to load head leads:', err.message);
    } finally {
      setLoading(false);
    }
  }, [filterStore, filterPromoter, dateFrom, dateTo]);

  useEffect(() => { fetchOptions(); }, [fetchOptions]);
  useEffect(() => { fetchData(); }, [fetchData]);

  const clearFilters = () => { setFilterStore('all'); setFilterPromoter('all'); setDateFrom(''); setDateTo(''); };
  const hasFilters = filterStore !== 'all' || filterPromoter !== 'all' || dateFrom || dateTo;

  const toggleStore = useCallback(async (storeId) => {
    if (expandedStore === storeId) {
      setExpandedStore(null);
      return;
    }
    setExpandedStore(storeId);
    try {
      const res = await axios.get(`${API}/leads/list?store_id=${storeId}&page_size=50`);
      setStoreLeads(res.data.leads || []);
    } catch (err) {
      devLog('Failed to load store leads:', err.message);
    }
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

  const voiceNoteFilterOptions = useMemo(() => ({ stores: options.stores }), [options.stores]);

  if (loading && !data) return <div className="text-center py-8 text-muted-foreground">Loading lead data...</div>;
  if (!data) return <div className="text-center py-8 text-red-500">Failed to load</div>;

  const summary = data.summary || {};

  return (
    <div className="space-y-4">
      {/* Tab Toggle */}
      <div className="flex items-center gap-2">
        <Button variant={activeTab === 'leads' ? 'default' : 'outline'} size="sm" onClick={() => setActiveTab('leads')}
          data-testid="head-tab-leads">
          <Target className="w-3.5 h-3.5 mr-1.5" />Leads
        </Button>
        <Button variant={activeTab === 'voice-notes' ? 'default' : 'outline'} size="sm" onClick={() => setActiveTab('voice-notes')}
          data-testid="head-tab-voice-notes">
          <Mic className="w-3.5 h-3.5 mr-1.5" />Voice Notes
        </Button>
        <Button variant="outline" size="sm" onClick={handleExportLeads} className="ml-auto" data-testid="head-export-leads-btn">
          <Download className="w-3.5 h-3.5 mr-1.5" />Export
        </Button>
      </div>

      {activeTab === 'voice-notes' ? (
        <VoiceNotesDashboard filterOptions={voiceNoteFilterOptions} />
      ) : (
      <>
      {/* Summary */}
      <HeadLeadSummaryCards summary={summary} />

      {/* Filters */}
      <HeadLeadFilters
        options={options} filterStore={filterStore} setFilterStore={setFilterStore}
        filterPromoter={filterPromoter} setFilterPromoter={setFilterPromoter}
        dateFrom={dateFrom} setDateFrom={setDateFrom} dateTo={dateTo} setDateTo={setDateTo}
        hasFilters={hasFilters} clearFilters={clearFilters}
      />

      {/* Store Performance */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-medium">Store Performance</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {(data.stores || []).length === 0 ? (
            <p className="text-sm text-muted-foreground text-center py-6">No lead data for your stores</p>
          ) : (
            <div className="divide-y">
              {data.stores.map((store) => (
                <div key={store.storeId}>
                  <div className="flex items-center justify-between p-3 cursor-pointer hover:bg-muted/30"
                    onClick={() => toggleStore(store.storeId)} data-testid={`head-store-${store.storeId}`}>
                    <div className="flex-1 min-w-0">
                      <div className="font-medium text-sm">{store.storeName}</div>
                      <div className="flex items-center gap-3 text-xs text-muted-foreground mt-0.5">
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

                  {/* Expanded store leads */}
                  {expandedStore === store.storeId && (
                    <div className="bg-muted/20 border-t p-2 space-y-1.5">
                      {storeLeads.length === 0 ? (
                        <p className="text-xs text-muted-foreground text-center py-3">No leads</p>
                      ) : (
                        storeLeads.map((lead) => (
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
                                <Button variant="ghost" size="sm" className="h-7 w-7 p-0 text-green-600">
                                  <Phone className="w-3.5 h-3.5" />
                                </Button>
                              </a>
                              <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={() => setSelectedLead(lead)}>
                                <Eye className="w-3.5 h-3.5" />
                              </Button>
                            </div>
                          </div>
                        ))
                      )}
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
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <Users className="w-4 h-4" />Promoter Performance
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-sm" data-testid="head-promoter-table">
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
      </>
      )}
    </div>
  );
};

export default HeadLeads;
