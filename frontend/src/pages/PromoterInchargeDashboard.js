import { useState, useEffect, useCallback } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { toast } from 'sonner';
import {
  LogOut, UserCheck, BarChart3, ClipboardList, Key, Search, CheckCircle, XCircle, UserPlus, UserMinus, Loader2, FileText
} from 'lucide-react';
import PromoterDashboard from '@/components/admin/PromoterDashboard';
import PromoterAuditLog from '@/components/admin/PromoterAuditLog';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const getCategoryBadge = (category) => {
  if (category === 'Mobile') return 'bg-blue-100 text-blue-700';
  if (category === 'Finance') return 'bg-purple-100 text-purple-700';
  return 'bg-green-100 text-green-700';
};


// ─── Promoter Master (paginated, read + set credentials) ───
const InchargePromoterMaster = () => {
  const [data, setData] = useState({ promoters: [], total: 0 });
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [storeFilter, setStoreFilter] = useState('all');
  const [stores, setStores] = useState([]);
  const [credTarget, setCredTarget] = useState(null);
  const [credEmail, setCredEmail] = useState('');
  const [credPwd, setCredPwd] = useState('123');

  const fetchStores = useCallback(async () => {
    try { const r = await axios.get(`${API}/incharge/stores`); setStores(r.data); } catch (err) { toast.error('Failed to load stores'); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fetchPromoters = useCallback(async () => {
    const p = new URLSearchParams({ page, page_size: 50 });
    if (search) p.append('search', search);
    if (storeFilter !== 'all') p.append('store_id', storeFilter);
    try { const r = await axios.get(`${API}/incharge/promoters?${p}`); setData(r.data); } catch (err) { toast.error('Failed to load promoters'); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, search, storeFilter]);

  useEffect(() => { fetchPromoters(); }, [fetchPromoters]);
  useEffect(() => { fetchStores(); }, [fetchStores]);

  const handleSetCred = async () => {
    if (!credEmail) { toast.error('Login ID required'); return; }
    try {
      await axios.post(`${API}/incharge/set-credentials/${credTarget.id}?email=${encodeURIComponent(credEmail)}&password=${encodeURIComponent(credPwd)}`);
      toast.success(`Login set: ${credEmail}`); setCredTarget(null); setCredEmail(''); fetchPromoters();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-semibold">Promoter Master</h2>
        <span className="text-sm text-muted-foreground">{data.total} promoters</span>
      </div>
      <div className="flex gap-3">
        <div className="relative flex-1 max-w-xs"><Search className="absolute left-3 top-2.5 w-4 h-4 text-muted-foreground" />
          <Input placeholder="Search..." value={search} onChange={e => { setSearch(e.target.value); setPage(1); }} className="pl-9" /></div>
        <Select value={storeFilter} onValueChange={v => { setStoreFilter(v); setPage(1); }}>
          <SelectTrigger className="w-[180px]"><SelectValue placeholder="All Stores" /></SelectTrigger>
          <SelectContent><SelectItem value="all">All Stores</SelectItem>
            {stores.map(s => <SelectItem key={s.storeId} value={s.storeId}>{s.name}</SelectItem>)}</SelectContent>
        </Select>
      </div>
      <Card><CardContent className="p-0"><div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="border-b bg-muted/50">
            <th className="text-left py-2 px-3">Name</th><th className="text-left py-2 px-3">Login ID</th><th className="text-left py-2 px-3">Brand</th>
            <th className="text-left py-2 px-3">Category</th><th className="text-left py-2 px-3">Store</th><th className="text-left py-2 px-3">Mobile</th>
            <th className="text-left py-2 px-3">Off Day</th><th className="text-center py-2 px-3">Action</th>
          </tr></thead>
          <tbody>{data.promoters.map(p => (
            <tr key={p.id} className="border-b hover:bg-muted/30">
              <td className="py-2 px-3 font-medium">{p.name}</td>
              <td className="py-2 px-3 text-xs">{p.email || <span className="text-yellow-600">No login</span>}</td>
              <td className="py-2 px-3 text-xs">{p.brand}</td>
              <td className="py-2 px-3"><span className={`px-1.5 py-0.5 text-[10px] rounded-full ${getCategoryBadge(p.category)}`}>{p.category}</span></td>
              <td className="py-2 px-3 text-xs">{p.storeName || p.storeId}</td>
              <td className="py-2 px-3 text-xs">{p.mobile || '—'}</td>
              <td className="py-2 px-3 text-xs">{p.weeklyOffDay}</td>
              <td className="py-2 px-3 text-center">
                {(!p.email || !p.userId) && <Button size="sm" variant="outline" className="h-6 text-xs border-yellow-300 text-yellow-700"
                  onClick={() => { setCredTarget(p); setCredEmail(''); setCredPwd('123'); }}><Key className="w-3 h-3 mr-1" />Set Login</Button>}
              </td>
            </tr>
          ))}</tbody>
        </table></div>
        {data.total === 0 && <div className="text-center py-8 text-muted-foreground">No promoters found</div>}
      </CardContent></Card>
      {data.total > 50 && <div className="flex items-center justify-between">
        <span className="text-sm text-muted-foreground">{(page-1)*50+1}-{Math.min(page*50, data.total)} of {data.total}</span>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(p => p-1)}>Prev</Button>
          <Button variant="outline" size="sm" disabled={page*50 >= data.total} onClick={() => setPage(p => p+1)}>Next</Button>
        </div>
      </div>}
      <Dialog open={!!credTarget} onOpenChange={() => setCredTarget(null)}>
        <DialogContent><DialogHeader><DialogTitle>Set Login — {credTarget?.name}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div><Label>Login ID</Label><Input value={credEmail} onChange={e => setCredEmail(e.target.value)} placeholder="Enter login ID" /></div>
            <div><Label>Password</Label><Input value={credPwd} onChange={e => setCredPwd(e.target.value)} /></div>
            <Button onClick={handleSetCred} className="w-full btn-primary">Set Credentials</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
};

// ─── Pending Credentials View ───
const PendingCredentials = () => {
  const [data, setData] = useState({ promoters: [], total: 0 });
  const [processing, setProcessing] = useState(null);
  const [loginId, setLoginId] = useState('');

  const fetchPending = useCallback(async () => {
    try { const r = await axios.get(`${API}/incharge/pending-credentials`); setData(r.data); } catch (err) { toast.error('Failed to load pending credentials'); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { fetchPending(); }, [fetchPending]);

  const handleSet = async (p) => {
    if (!loginId) { toast.error('Enter login ID'); return; }
    setProcessing(p.id);
    try {
      await axios.post(`${API}/incharge/set-credentials/${p.id}?email=${encodeURIComponent(loginId)}&password=123`);
      toast.success(`${p.name} → ${loginId}`); setLoginId(''); fetchPending();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setProcessing(null); }
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-semibold">Pending Login Setup</h2>
        <span className="px-3 py-1 rounded-full bg-yellow-100 text-yellow-700 text-sm font-bold">{data.total} pending</span>
      </div>
      {data.promoters.length === 0 ? (
        <Card><CardContent className="py-12 text-center"><CheckCircle className="w-12 h-12 text-green-500 mx-auto mb-3" /><p className="text-green-700 font-medium">All promoters have login IDs!</p></CardContent></Card>
      ) : (
        <div className="space-y-2">
          {data.promoters.map(p => (
            <Card key={p.id} className="border-yellow-200 bg-yellow-50/30">
              <CardContent className="py-3">
                <div className="flex items-center gap-3">
                  <div className="flex-1">
                    <span className="font-semibold">{p.name}</span>
                    <span className="text-xs text-muted-foreground ml-2">{p.brand} — {p.storeName || p.storeId}</span>
                    <span className={`ml-2 px-1.5 py-0.5 text-[10px] rounded-full ${p.category === 'Mobile' ? 'bg-blue-100 text-blue-700' : 'bg-green-100 text-green-700'}`}>{p.category}</span>
                    {p.createdVia === 'store_request' && <span className="ml-2 text-[10px] text-orange-600">From store</span>}
                  </div>
                  <Input value={processing === p.id ? loginId : ''} onChange={e => { setLoginId(e.target.value); setProcessing(p.id); }}
                    onFocus={() => setProcessing(p.id)} placeholder="Login ID" className="w-36 h-8 text-xs" />
                  <Button size="sm" onClick={() => handleSet(p)} disabled={processing === p.id && !loginId}
                    className="h-8"><Key className="w-3 h-3 mr-1" />Set</Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};

// ─── Promoter Requests Review ───
const InchargeRequests = () => {
  const [requests, setRequests] = useState([]);
  const [processing, setProcessing] = useState(null);

  const fetchRequests = useCallback(async () => {
    try { const r = await axios.get(`${API}/incharge/promoter-requests`); setRequests(r.data); } catch (err) { toast.error('Failed to load requests'); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { fetchRequests(); }, [fetchRequests]);

  const handleReview = async (id, action) => {
    setProcessing(id);
    try {
      await axios.post(`${API}/incharge/promoter-request-review?request_id=${id}&action=${action}`);
      toast.success(action === 'approve' ? 'Approved' : 'Rejected'); fetchRequests();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setProcessing(null); }
  };

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-semibold">Add/Remove Requests</h2>
      {requests.length === 0 ? (
        <Card><CardContent className="py-8 text-center text-muted-foreground">No pending requests</CardContent></Card>
      ) : (
        <div className="space-y-3">{requests.map(r => (
          <Card key={r.id} className={r.action === 'add' ? 'border-green-200 bg-green-50/30' : 'border-red-200 bg-red-50/30'}>
            <CardContent className="py-3">
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    {r.action === 'add' ? <UserPlus className="w-4 h-4 text-green-600" /> : <UserMinus className="w-4 h-4 text-red-500" />}
                    <span className="font-semibold">{r.action === 'add' ? 'Add' : 'Remove'}: {r.name}</span>
                  </div>
                  <p className="text-xs text-muted-foreground mt-1">Store: {r.storeName} ({r.storeId}) | Brand: {r.brand} | By: {r.requestedBy}</p>
                  {r.reason && <p className="text-xs mt-1">Reason: {r.reason}</p>}
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" className="border-red-300 text-red-700" onClick={() => handleReview(r.id, 'reject')} disabled={processing === r.id}>
                    <XCircle className="w-3 h-3 mr-1" />Reject</Button>
                  <Button size="sm" className="bg-green-600 hover:bg-green-700" onClick={() => handleReview(r.id, 'approve')} disabled={processing === r.id}>
                    {processing === r.id ? <Loader2 className="w-3 h-3 animate-spin" /> : <CheckCircle className="w-3 h-3 mr-1" />}Approve</Button>
                </div>
              </div>
            </CardContent>
          </Card>
        ))}</div>
      )}
    </div>
  );
};

// ─── Main Dashboard ───
const PromoterInchargeDashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();

  const navItems = [
    { path: '/incharge', label: 'Dashboard', icon: BarChart3 },
    { path: '/incharge/promoters', label: 'Promoter Master', icon: UserCheck },
    { path: '/incharge/pending', label: 'Set Login IDs', icon: Key },
    { path: '/incharge/requests', label: 'Requests', icon: ClipboardList },
    { path: '/incharge/activity-log', label: 'Activity Log', icon: FileText },
  ];

  return (
    <div className="min-h-screen bg-surface">
      <nav className="bg-white border-b border-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <div className="flex items-center space-x-4 min-w-0 flex-1">
              <h1 className="text-xl font-bold text-primary whitespace-nowrap">VALUE PLUS</h1>
              <div className="hidden md:flex space-x-1 overflow-x-auto flex-1">
                {navItems.map(item => {
                  const Icon = item.icon;
                  const isActive = location.pathname === item.path;
                  return (
                    <Link key={item.path} to={item.path}>
                      <Button variant={isActive ? 'secondary' : 'ghost'} size="sm" className="whitespace-nowrap gap-1 px-2.5">
                        <Icon className="w-3.5 h-3.5" /><span className="text-xs">{item.label}</span>
                      </Button>
                    </Link>
                  );
                })}
              </div>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-sm text-muted-foreground">{user?.email}</span>
              <Button variant="outline" size="sm" onClick={() => { logout(); toast.success('Logged out'); }}><LogOut className="w-4 h-4" /></Button>
            </div>
          </div>
        </div>
      </nav>
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <Routes>
          <Route path="/" element={<PromoterDashboard apiPrefix="/api/incharge" />} />
          <Route path="/promoters" element={<InchargePromoterMaster />} />
          <Route path="/pending" element={<PendingCredentials />} />
          <Route path="/requests" element={<InchargeRequests />} />
          <Route path="/activity-log" element={<PromoterAuditLog apiPrefix="/api/incharge" />} />
        </Routes>
      </main>
    </div>
  );
};

export default PromoterInchargeDashboard;
