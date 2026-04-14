import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';
import { Phone, MessageSquare, ArrowRightLeft, Eye, Search, Flame, AlertTriangle } from 'lucide-react';
import LeadDetailDrawer from '@/components/crm/LeadDetailDrawer';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUS_COLORS = {
  'New': 'bg-blue-100 text-blue-800',
  'Contacted': 'bg-indigo-100 text-indigo-800',
  'Interested': 'bg-green-100 text-green-800',
  'Not Reachable': 'bg-gray-100 text-gray-700',
  'Not Interested': 'bg-gray-200 text-gray-600',
  'Follow-up Required': 'bg-yellow-100 text-yellow-800',
  'Closed Won': 'bg-emerald-100 text-emerald-800',
  'Closed Lost': 'bg-red-100 text-red-800',
};

const PRIORITY_COLORS = {
  'Hot': 'bg-red-500 text-white',
  'Warm': 'bg-yellow-500 text-white',
  'Cold': 'bg-blue-400 text-white',
};

const CrmLeadList = ({ filterEscalated = false }) => {
  const [leads, setLeads] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [priorityFilter, setPriorityFilter] = useState('all');
  const [selectedLead, setSelectedLead] = useState(null);
  const [page, setPage] = useState(1);

  const fetchLeads = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: '50' });
      if (statusFilter !== 'all') params.append('status', statusFilter);
      if (priorityFilter !== 'all') params.append('priority', priorityFilter);
      if (search) params.append('search', search);
      if (filterEscalated) params.append('escalated', 'true');
      const res = await axios.get(`${API}/leads/list?${params.toString()}`);
      setLeads(res.data.leads || []);
      setTotal(res.data.total || 0);
    } catch (err) {
      devLog('Failed to fetch leads:', err.message);
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, priorityFilter, search, filterEscalated]);

  useEffect(() => { fetchLeads(); }, [fetchLeads]);

  const handleSearch = (e) => {
    e.preventDefault();
    setPage(1);
    fetchLeads();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold">{filterEscalated ? 'Escalations' : 'All Leads'}</h2>
          <p className="text-sm text-muted-foreground">{total} leads found</p>
        </div>
        <form onSubmit={handleSearch} className="flex gap-2">
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search name, phone, product..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 w-[250px]"
              data-testid="lead-search-input"
            />
          </div>
        </form>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-2">
        <Select value={statusFilter} onValueChange={(v) => { setStatusFilter(v); setPage(1); }}>
          <SelectTrigger className="w-[160px]" data-testid="lead-status-filter">
            <SelectValue placeholder="Status" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Status</SelectItem>
            {Object.keys(STATUS_COLORS).map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={priorityFilter} onValueChange={(v) => { setPriorityFilter(v); setPage(1); }}>
          <SelectTrigger className="w-[140px]" data-testid="lead-priority-filter">
            <SelectValue placeholder="Priority" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Priority</SelectItem>
            <SelectItem value="Hot">Hot</SelectItem>
            <SelectItem value="Warm">Warm</SelectItem>
            <SelectItem value="Cold">Cold</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* Lead Table */}
      {loading ? (
        <div className="text-center py-12 text-muted-foreground">Loading leads...</div>
      ) : leads.length === 0 ? (
        <Card><CardContent className="py-12 text-center text-muted-foreground">No leads found</CardContent></Card>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50">
              <tr>
                <th className="text-left py-2.5 px-3 font-medium">Customer</th>
                <th className="text-left py-2.5 px-3 font-medium hidden sm:table-cell">Phone</th>
                <th className="text-left py-2.5 px-3 font-medium hidden md:table-cell">Product</th>
                <th className="text-left py-2.5 px-3 font-medium hidden md:table-cell">Store</th>
                <th className="text-center py-2.5 px-3 font-medium">AI Score</th>
                <th className="text-center py-2.5 px-3 font-medium">Status</th>
                <th className="text-center py-2.5 px-3 font-medium hidden lg:table-cell">Follow-up</th>
                <th className="text-center py-2.5 px-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {leads.map((lead) => (
                <tr key={lead.id} className="hover:bg-muted/30 transition-colors" data-testid={`lead-row-${lead.id}`}>
                  <td className="py-2.5 px-3">
                    <div className="flex items-center gap-2">
                      {lead.isEscalated && <AlertTriangle className="w-3.5 h-3.5 text-orange-500 flex-shrink-0" />}
                      <div>
                        <div className="font-medium">{lead.customerName}</div>
                        <div className="text-xs text-muted-foreground">{lead.city}</div>
                      </div>
                    </div>
                  </td>
                  <td className="py-2.5 px-3 hidden sm:table-cell">
                    <a href={`tel:${lead.mobileNumber}`} className="text-blue-600 hover:underline flex items-center gap-1">
                      <Phone className="w-3 h-3" />{lead.mobileNumber}
                    </a>
                  </td>
                  <td className="py-2.5 px-3 hidden md:table-cell text-muted-foreground">{lead.productInterested}</td>
                  <td className="py-2.5 px-3 hidden md:table-cell text-muted-foreground text-xs">{lead.storeName || lead.assignedStoreId}</td>
                  <td className="py-2.5 px-3 text-center">
                    <div className="flex flex-col items-center gap-0.5">
                      <Badge className={`text-[10px] px-1.5 py-0 ${PRIORITY_COLORS[lead.aiScore?.temperature || lead.priority] || 'bg-gray-300'}`}>
                        {lead.aiScore?.temperature || lead.priority}
                      </Badge>
                      <span className="text-[10px] text-muted-foreground">{lead.aiScore?.closureProbability || 0}%</span>
                    </div>
                  </td>
                  <td className="py-2.5 px-3 text-center">
                    <Badge variant="outline" className={`text-[10px] ${STATUS_COLORS[lead.status] || ''}`}>
                      {lead.status}
                    </Badge>
                  </td>
                  <td className="py-2.5 px-3 text-center hidden lg:table-cell text-xs text-muted-foreground">
                    {lead.nextFollowUpDate || '—'}
                  </td>
                  <td className="py-2.5 px-3">
                    <div className="flex items-center justify-center gap-1">
                      <a href={`tel:${lead.mobileNumber}`}>
                        <Button variant="ghost" size="sm" className="h-7 w-7 p-0 text-green-600" data-testid={`call-${lead.id}`}>
                          <Phone className="w-3.5 h-3.5" />
                        </Button>
                      </a>
                      <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={() => setSelectedLead(lead)} data-testid={`view-${lead.id}`}>
                        <Eye className="w-3.5 h-3.5" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {total > 50 && (
        <div className="flex justify-center gap-2 pt-2">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
          <span className="text-sm py-2">Page {page}</span>
          <Button variant="outline" size="sm" disabled={leads.length < 50} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      )}

      {/* Detail Drawer */}
      {selectedLead && (
        <LeadDetailDrawer
          lead={selectedLead}
          onClose={() => setSelectedLead(null)}
          onRefresh={() => { setSelectedLead(null); fetchLeads(); }}
        />
      )}
    </div>
  );
};

export default CrmLeadList;
