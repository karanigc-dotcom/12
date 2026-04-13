import { useState, useEffect } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogTrigger } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Plus, Trash2, Edit, UserCheck, Search, Upload, Download, Key, Copy } from 'lucide-react';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const CATEGORIES = ['Retail', 'Mobile', 'Finance'];
const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

const PromoterMaster = () => {
  const [promoters, setPromoters] = useState([]);
  const [totalPromoters, setTotalPromoters] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);
  const [stores, setStores] = useState([]);
  const [brands, setBrands] = useState([]);
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [current, setCurrent] = useState(null);
  const [filterCat, setFilterCat] = useState('all');
  const [filterStore, setFilterStore] = useState('all');
  const [search, setSearch] = useState('');
  const [createdCreds, setCreatedCreds] = useState(null);
  const [resetTarget, setResetTarget] = useState(null);
  const [newPassword, setNewPassword] = useState('');
  const [credTarget, setCredTarget] = useState(null);
  const [credForm, setCredForm] = useState({ email: '', password: '' });
  const [form, setForm] = useState({
    name: '', mobile: '', email: '', password: '', brand: '', storeId: '', category: 'Retail',
    weeklyOffDay: 'Sunday', joiningDate: '', status: 'Active',
  });

  useEffect(() => { fetchPromoters(); fetchStores(); fetchBrands(); }, [filterCat, filterStore, currentPage, search]);

  const fetchPromoters = async () => {
    const p = new URLSearchParams();
    if (filterCat !== 'all') p.append('category', filterCat);
    if (filterStore !== 'all') p.append('store_id', filterStore);
    if (search) p.append('search', search);
    p.append('page', currentPage);
    p.append('page_size', '50');
    try {
      const r = await axios.get(`${API}/admin/promoters?${p}`);
      const data = r.data;
      if (Array.isArray(data)) { setPromoters(data); setTotalPromoters(data.length); }
      else { setPromoters(data.promoters || []); setTotalPromoters(data.total || 0); }
    } catch (err) { devLog('Failed to load promoters:', err.message); }
  };

  const fetchStores = async () => {
    try { const r = await axios.get(`${API}/admin/stores`); setStores(r.data); } catch (err) { devLog('Failed to load stores:', err.message); }
  };

  const fetchBrands = async () => {
    try { const r = await axios.get(`${API}/admin/brands`); setBrands(r.data); } catch (err) { devLog('Failed to load brands:', err.message); }
  };

  const handleSave = async () => {
    if (!form.name || !form.storeId || !form.brand) { toast.error('Name, Brand, and Store are required'); return; }
    if (!editMode && (!form.email || !form.password)) { toast.error('Email and Password required for new promoter'); return; }
    try {
      if (editMode) { await axios.put(`${API}/admin/promoters/${current.id}`, form); toast.success('Updated'); }
      else {
        const res = await axios.post(`${API}/admin/promoters`, form);
        setCreatedCreds({ loginId: form.email, password: form.password, name: res.data.name });
      }
      setOpen(false); resetForm(); fetchPromoters();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  const handleEdit = (p) => {
    setCurrent(p);
    setForm({ name: p.name, mobile: p.mobile || '', email: p.email || '', password: '', brand: p.brand, storeId: p.storeId,
      category: p.category, weeklyOffDay: p.weeklyOffDay || 'Sunday', joiningDate: p.joiningDate || '', status: p.status });
    setEditMode(true); setOpen(true);
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this promoter?')) return;
    try { await axios.delete(`${API}/admin/promoters/${id}`); toast.success('Deleted'); fetchPromoters(); }
    catch (err) { toast.error('Failed'); }
  };

  const handleResetPassword = async () => {
    if (!resetTarget || !newPassword) { toast.error('Enter new password'); return; }
    try {
      await axios.post(`${API}/admin/promoters/${resetTarget.id}/reset-password?new_password=${encodeURIComponent(newPassword)}`);
      toast.success(`Password reset for ${resetTarget.name}`);
      setResetTarget(null); setNewPassword('');
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  const handleSetCredentials = async () => {
    if (!credTarget || !credForm.email || !credForm.password) { toast.error('Login ID and Password required'); return; }
    try {
      await axios.post(`${API}/admin/promoters/${credTarget.id}/set-credentials`, credForm);
      toast.success(`Credentials set for ${credTarget.name}`);
      setCredTarget(null); setCredForm({ email: '', password: '' }); fetchPromoters();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  const resetForm = () => {
    setForm({ name: '', mobile: '', email: '', password: '', brand: '', storeId: '', category: 'Retail', weeklyOffDay: 'Sunday', joiningDate: '', status: 'Active' });
    setEditMode(false); setCurrent(null);
  };

  const filtered = promoters;

  return (
    <div>
      <div className="flex justify-between items-center mb-4">
        <div><h2 className="text-2xl font-semibold">Promoter Master</h2>
          <p className="text-sm text-muted-foreground">{totalPromoters} promoters (page {currentPage})</p></div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={async () => {
            const r = await axios.get(`${API}/admin/export-promoters`, {responseType:'blob'});
            const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([r.data]));
            a.download = 'promoter_master.xlsx'; a.click(); toast.success('Downloaded');
          }}><Download className="w-3 h-3 mr-1" />Export</Button>
          <Button variant="outline" size="sm" onClick={async () => {
            try { const r = await axios.get(`${API}/admin/download-template/promoters`, {responseType:'blob'});
              const url = window.URL.createObjectURL(new Blob([r.data])); const a = document.createElement('a');
              a.href = url; a.download = 'promoters_template.xlsx'; a.click(); toast.success('Template downloaded');
            } catch (err) { toast.error('Failed'); }
          }}><Download className="w-3 h-3 mr-1" />Template</Button>
          <label className="cursor-pointer">
            <input type="file" accept=".xlsx,.xls" className="hidden" onChange={async (e) => {
              const file = e.target.files?.[0]; if (!file) return;
              const fd = new FormData(); fd.append('file', file);
              try { const r = await axios.post(`${API}/admin/bulk-add-promoters`, fd, {headers:{'Content-Type':'multipart/form-data'}});
                const msg = `${r.data.created} added, ${r.data.skipped} skipped (existing), ${r.data.errors?.length || 0} errors`;
                if (r.data.errors?.length > 0) {
                  toast.error(msg);
                  const errList = r.data.errors.slice(0, 10).map(e => `Row ${e.row}: ${e.name || ''} — ${e.error}`).join('\n');
                  alert(`Errors:\n${errList}`);
                } else { toast.success(msg); }
                fetchPromoters();
              } catch (err) { toast.error(err.response?.data?.detail || 'Upload failed'); }
            }} />
            <Button variant="outline" size="sm" asChild><span><Upload className="w-3 h-3 mr-1" />Add New</span></Button>
          </label>
          <label className="cursor-pointer">
            <input type="file" accept=".xlsx,.xls" className="hidden" onChange={async (e) => {
              const file = e.target.files?.[0]; if (!file) return;
              const fd = new FormData(); fd.append('file', file);
              try { const r = await axios.post(`${API}/admin/bulk-update-promoters`, fd, {headers:{'Content-Type':'multipart/form-data'}});
                const msg = `${r.data.updated} updated, ${r.data.notFound} not found, ${r.data.credentialsCreated || 0} logins created`;
                toast.success(msg); fetchPromoters();
              } catch (err) { toast.error(err.response?.data?.detail || 'Upload failed'); }
            }} />
            <Button variant="outline" size="sm" asChild><span><Upload className="w-3 h-3 mr-1" />Update Existing</span></Button>
          </label>
          <label className="cursor-pointer">
            <input type="file" accept=".xlsx,.xls" className="hidden" onChange={async (e) => {
              const file = e.target.files?.[0]; if (!file) return;
              if (!window.confirm('WARNING: This will DELETE all promoters NOT in this file.\n\nAre you sure you want to overwrite?')) return;
              const fd = new FormData(); fd.append('file', file);
              try { const r = await axios.post(`${API}/admin/bulk-overwrite-promoters`, fd, {headers:{'Content-Type':'multipart/form-data'}});
                const msg = `${r.data.created || 0} created, ${r.data.updated || 0} updated, ${r.data.deleted || 0} deleted, ${r.data.errors?.length || 0} errors`;
                if (r.data.deleted > 0) toast.warning(`${r.data.deleted} promoters removed`);
                if (r.data.errors?.length > 0) {
                  const errList = r.data.errors.slice(0, 10).map(e => `Row ${e.row}: ${e.name || ''} — ${e.error}`).join('\n');
                  alert(`Errors:\n${errList}`);
                }
                toast.success(msg); fetchPromoters();
              } catch (err) { toast.error(err.response?.data?.detail || 'Upload failed'); }
            }} />
            <Button variant="outline" size="sm" className="border-red-300 text-red-700" asChild><span><Upload className="w-3 h-3 mr-1" />Overwrite All</span></Button>
          </label>
          <label className="cursor-pointer">
            <input type="file" accept=".xlsx,.xls" className="hidden" onChange={async (e) => {
              const file = e.target.files?.[0]; if (!file) return;
              if (!window.confirm('This will PERMANENTLY DELETE all promoters listed in this file and their login accounts.\n\nAre you sure?')) return;
              const fd = new FormData(); fd.append('file', file);
              try { const r = await axios.post(`${API}/admin/bulk-delete-promoters`, fd, {headers:{'Content-Type':'multipart/form-data'}});
                toast.success(`${r.data.deleted} deleted, ${r.data.notFound} not found, ${r.data.errors?.length || 0} errors`);
                fetchPromoters();
              } catch (err) { toast.error(err.response?.data?.detail || 'Failed'); }
            }} />
            <Button variant="destructive" size="sm" asChild><span><Trash2 className="w-3 h-3 mr-1" />Delete via Upload</span></Button>
          </label>
          <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (!o) resetForm(); }}>
            <DialogTrigger asChild><Button className="btn-primary"><Plus className="w-4 h-4 mr-2" />Add Promoter</Button></DialogTrigger>
          <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
            <DialogHeader><DialogTitle>{editMode ? 'Edit Promoter' : 'Add Promoter'}</DialogTitle>
              <DialogDescription>Brand promoter linked to store</DialogDescription></DialogHeader>
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div><Label>Name *</Label><Input value={form.name} onChange={e => setForm({...form, name: e.target.value})} /></div>
                <div><Label>Mobile</Label><Input value={form.mobile} onChange={e => setForm({...form, mobile: e.target.value})} /></div>
              </div>
              {!editMode && (
                <div className="grid grid-cols-2 gap-3">
                  <div><Label>Login ID *</Label><Input value={form.email} onChange={e => setForm({...form, email: e.target.value})} placeholder="email or username" /></div>
                  <div><Label>Password *</Label><Input type="password" value={form.password} onChange={e => setForm({...form, password: e.target.value})} /></div>
                </div>
              )}
              <div className="grid grid-cols-2 gap-3">
                <div><Label>Brand *</Label>
                  <Select value={form.brand} onValueChange={v => {
                    const b = brands.find(br => br.name === v);
                    setForm({...form, brand: v, category: b?.category || form.category});
                  }}>
                    <SelectTrigger><SelectValue placeholder="Select brand" /></SelectTrigger>
                    <SelectContent>{brands.map(b => <SelectItem key={b.id} value={b.name}>{b.name} ({b.category})</SelectItem>)}</SelectContent>
                  </Select></div>
                <div><Label>Category</Label>
                  <Select value={form.category} onValueChange={v => setForm({...form, category: v})}>
                    <SelectTrigger><SelectValue /></SelectTrigger>
                    <SelectContent>{CATEGORIES.map(c => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
                  </Select></div>
              </div>
              <div><Label>Store *</Label>
                <Select value={form.storeId} onValueChange={v => setForm({...form, storeId: v})}>
                  <SelectTrigger><SelectValue placeholder="Select store" /></SelectTrigger>
                  <SelectContent>{stores.map(s => <SelectItem key={s.id} value={s.storeId}>{s.name} ({s.storeId})</SelectItem>)}</SelectContent>
                </Select></div>
              <div className="grid grid-cols-2 gap-3">
                <div><Label>Weekly Off</Label>
                  <Select value={form.weeklyOffDay} onValueChange={v => setForm({...form, weeklyOffDay: v})}>
                    <SelectTrigger><SelectValue /></SelectTrigger>
                    <SelectContent>{WEEKDAYS.map(d => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
                  </Select></div>
                <div><Label>Joining Date</Label><Input type="date" value={form.joiningDate} onChange={e => setForm({...form, joiningDate: e.target.value})} /></div>
              </div>
              <div><Label>Status</Label>
                <Select value={form.status} onValueChange={v => setForm({...form, status: v})}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value="Active">Active</SelectItem><SelectItem value="Inactive">Inactive</SelectItem></SelectContent>
                </Select></div>
              <Button onClick={handleSave} className="w-full btn-primary">{editMode ? 'Update' : 'Create'}</Button>
            </div>
          </DialogContent>
        </Dialog>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3 mb-4">
        <div className="relative flex-1 max-w-xs">
          <Search className="absolute left-3 top-2.5 w-4 h-4 text-muted-foreground" />
          <Input placeholder="Search name or brand..." value={search} onChange={e => setSearch(e.target.value)} className="pl-9" />
        </div>
        <Select value={filterCat} onValueChange={v => { setFilterCat(v); setCurrentPage(1); }}>
          <SelectTrigger className="w-[140px]"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">All Categories</SelectItem>
            {CATEGORIES.map(c => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
        </Select>
        <Select value={filterStore} onValueChange={v => { setFilterStore(v); setCurrentPage(1); }}>
          <SelectTrigger className="w-[180px]"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">All Stores</SelectItem>
            {stores.map(s => <SelectItem key={s.id} value={s.storeId}>{s.name}</SelectItem>)}</SelectContent>
        </Select>
      </div>

      {/* Table */}
      <Card>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b bg-muted/50">
                <th className="text-left py-2 px-3">Name</th><th className="text-left py-2 px-3">Login ID</th><th className="text-left py-2 px-3">Brand</th>
                <th className="text-left py-2 px-3">Category</th><th className="text-left py-2 px-3">Store</th>
                <th className="text-left py-2 px-3">Off Day</th><th className="text-left py-2 px-3">Status</th>
                <th className="text-center py-2 px-3">Actions</th>
              </tr></thead>
              <tbody>
                {filtered.map(p => (
                  <tr key={p.id} className="border-b hover:bg-muted/30">
                    <td className="py-2 px-3"><div className="font-medium">{p.name}</div><div className="text-xs text-muted-foreground">{p.mobile}</div></td>
                    <td className="py-2 px-3 text-xs">{p.email || <span className="text-yellow-600">No login</span>}</td>
                    <td className="py-2 px-3">{p.brand}</td>
                    <td className="py-2 px-3"><span className={`px-2 py-0.5 text-xs rounded-full ${p.category === 'Mobile' ? 'bg-blue-100 text-blue-700' : p.category === 'Finance' ? 'bg-purple-100 text-purple-700' : 'bg-green-100 text-green-700'}`}>{p.category}</span></td>
                    <td className="py-2 px-3 text-xs">{p.storeName || p.storeId}</td>
                    <td className="py-2 px-3 text-xs">{p.weeklyOffDay}</td>
                    <td className="py-2 px-3"><span className={`px-2 py-0.5 text-xs rounded-full ${p.status?.toLowerCase() === 'active' ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>{p.status}</span></td>
                    <td className="py-2 px-3 text-center">
                      {(!p.email || !p.userId || p.pendingCredentials) && (
                        <Button variant="outline" size="sm" className="mr-1 border-yellow-300 text-yellow-700 h-6 text-xs"
                          onClick={() => { setCredTarget(p); setCredForm({ email: '', password: '' }); }}>Set Login</Button>
                      )}
                      <Button variant="ghost" size="sm" onClick={() => handleEdit(p)} title="Edit"><Edit className="w-3 h-3" /></Button>
                      <Button variant="ghost" size="sm" onClick={() => { setResetTarget(p); setNewPassword(''); }} title="Reset Password"><Key className="w-3 h-3 text-blue-500" /></Button>
                      <Button variant="ghost" size="sm" onClick={() => handleDelete(p.id)} title="Delete"><Trash2 className="w-3 h-3 text-red-500" /></Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {filtered.length === 0 && <div className="text-center py-8 text-muted-foreground"><UserCheck className="w-10 h-10 mx-auto mb-2 opacity-50" /><p>No promoters found</p></div>}
        </CardContent>
      </Card>

      {/* Pagination */}
      {totalPromoters > 50 && (
        <div className="flex items-center justify-between mt-4">
          <span className="text-sm text-muted-foreground">Showing {(currentPage-1)*50+1}-{Math.min(currentPage*50, totalPromoters)} of {totalPromoters}</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={currentPage <= 1} onClick={() => setCurrentPage(p => p - 1)}>Previous</Button>
            <span className="text-sm self-center">Page {currentPage} of {Math.ceil(totalPromoters/50)}</span>
            <Button variant="outline" size="sm" disabled={currentPage * 50 >= totalPromoters} onClick={() => setCurrentPage(p => p + 1)}>Next</Button>
          </div>
        </div>
      )}

      {/* Created Credentials Dialog */}
      <Dialog open={!!createdCreds} onOpenChange={() => setCreatedCreds(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Promoter Created!</DialogTitle>
            <DialogDescription>Share these credentials with {createdCreds?.name}</DialogDescription></DialogHeader>
          <div className="space-y-3 p-4 bg-green-50 rounded-lg border border-green-200">
            <div className="flex justify-between items-center">
              <div><Label className="text-xs text-muted-foreground">Login ID</Label>
                <p className="font-mono font-bold">{createdCreds?.loginId}</p></div>
              <Button variant="ghost" size="sm" onClick={() => { navigator.clipboard.writeText(createdCreds?.loginId || ''); toast.success('Copied'); }}>
                <Copy className="w-4 h-4" /></Button>
            </div>
            <div className="flex justify-between items-center">
              <div><Label className="text-xs text-muted-foreground">Password</Label>
                <p className="font-mono font-bold">{createdCreds?.password}</p></div>
              <Button variant="ghost" size="sm" onClick={() => { navigator.clipboard.writeText(createdCreds?.password || ''); toast.success('Copied'); }}>
                <Copy className="w-4 h-4" /></Button>
            </div>
          </div>
          <Button onClick={() => setCreatedCreds(null)} className="w-full">Done</Button>
        </DialogContent>
      </Dialog>

      {/* Reset Password Dialog */}
      <Dialog open={!!resetTarget} onOpenChange={() => setResetTarget(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Reset Password</DialogTitle>
            <DialogDescription>{resetTarget?.name} ({resetTarget?.email})</DialogDescription></DialogHeader>
          <div className="space-y-3">
            <div><Label>New Password</Label>
              <Input type="text" value={newPassword} onChange={e => setNewPassword(e.target.value)} placeholder="Enter new password" /></div>
            <Button onClick={handleResetPassword} className="w-full btn-primary">Reset Password</Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Set Credentials Dialog */}
      <Dialog open={!!credTarget} onOpenChange={() => setCredTarget(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Set Login Credentials</DialogTitle>
            <DialogDescription>{credTarget?.name} — {credTarget?.brand} ({credTarget?.storeName})</DialogDescription></DialogHeader>
          <div className="space-y-3">
            <div><Label>Login ID</Label>
              <Input value={credForm.email} onChange={e => setCredForm({...credForm, email: e.target.value})} placeholder="Email or username" /></div>
            <div><Label>Password</Label>
              <Input type="text" value={credForm.password} onChange={e => setCredForm({...credForm, password: e.target.value})} placeholder="Set password" /></div>
            <Button onClick={handleSetCredentials} className="w-full btn-primary">Set Credentials</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default PromoterMaster;
