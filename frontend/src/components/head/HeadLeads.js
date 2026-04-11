import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Flame, Clock, AlertTriangle, Store, Target, Phone, Eye, ChevronDown, ChevronUp } from 'lucide-react';
import LeadDetailDrawer from '@/components/crm/LeadDetailDrawer';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const HeadLeads = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [expandedStore, setExpandedStore] = useState(null);
  const [storeLeads, setStoreLeads] = useState([]);
  const [selectedLead, setSelectedLead] = useState(null);

  const fetchData = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/leads/dashboard/head`);
      setData(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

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
      console.error(err);
    }
  }, [expandedStore]);

  if (loading) return <div className="text-center py-8 text-muted-foreground">Loading lead data...</div>;
  if (!data) return <div className="text-center py-8 text-red-500">Failed to load</div>;

  const summary = data.summary || {};

  return (
    <div className="space-y-4">
      {/* Summary */}
      <div className="grid grid-cols-3 gap-2">
        <Card className="bg-red-50 border-none">
          <CardContent className="p-3 flex items-center gap-2">
            <Flame className="w-4 h-4 text-red-600" />
            <div>
              <div className="text-xl font-bold text-red-600">{summary.hotLeads || 0}</div>
              <div className="text-[9px] uppercase text-muted-foreground">Hot Leads</div>
            </div>
          </CardContent>
        </Card>
        <Card className="bg-yellow-50 border-none">
          <CardContent className="p-3 flex items-center gap-2">
            <Clock className="w-4 h-4 text-yellow-600" />
            <div>
              <div className="text-xl font-bold text-yellow-600">{summary.overdueFollowups || 0}</div>
              <div className="text-[9px] uppercase text-muted-foreground">Overdue</div>
            </div>
          </CardContent>
        </Card>
        <Card className="bg-blue-50 border-none">
          <CardContent className="p-3 flex items-center gap-2">
            <Store className="w-4 h-4 text-blue-600" />
            <div>
              <div className="text-xl font-bold text-blue-600">{summary.totalStores || 0}</div>
              <div className="text-[9px] uppercase text-muted-foreground">Stores</div>
            </div>
          </CardContent>
        </Card>
      </div>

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

      {selectedLead && (
        <LeadDetailDrawer lead={selectedLead} onClose={() => setSelectedLead(null)}
          onRefresh={() => { setSelectedLead(null); fetchData(); }} />
      )}
    </div>
  );
};

export default HeadLeads;
