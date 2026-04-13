import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Switch } from '@/components/ui/switch';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogTrigger } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Plus, Edit, Trash2, Megaphone, Eye, Download, AlertTriangle, Info, AlertCircle } from 'lucide-react';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const ROLES = [
  { value: 'manager', label: 'Store Manager' }, { value: 'manager_mobile', label: 'SM Mobile' },
  { value: 'manager_accounts', label: 'SM Accounts' }, { value: 'head', label: 'Retail Head' },
  { value: 'head_mobile', label: 'RH Mobile' }, { value: 'head_marketing', label: 'Marketing Head' },
  { value: 'head_accounts', label: 'Accounts Head' }, { value: 'promoter', label: 'Promoter' },
  { value: 'power_user', label: 'Power User' },
];

const SEVERITY_STYLES = {
  info: { bg: 'bg-blue-50 border-blue-200', text: 'text-blue-700', badge: 'bg-blue-100 text-blue-700', icon: Info },
  important: { bg: 'bg-yellow-50 border-yellow-200', text: 'text-yellow-700', badge: 'bg-yellow-100 text-yellow-700', icon: AlertTriangle },
  urgent: { bg: 'bg-red-50 border-red-200', text: 'text-red-700', badge: 'bg-red-100 text-red-700', icon: AlertCircle },
};

const NewsflashAdmin = () => {
  const [alerts, setAlerts] = useState([]);
  const [stores, setStores] = useState([]);
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [current, setCurrent] = useState(null);
  const [statusDialog, setStatusDialog] = useState(null);
  const [statusData, setStatusData] = useState(null);
  const [form, setForm] = useState({
    title: '', message: '', severity: 'info', targetRoles: [], targetStores: [],
    requiresAcknowledgement: false, expiryDate: '', active: true,
  });

  const fetchAlerts = useCallback(async () => {
    try { const r = await axios.get(`${API}/admin/newsflash`); setAlerts(r.data); } catch (err) { devLog('Failed to load alerts:', err.message); }
  }, []);
  const fetchStores = useCallback(async () => {
    try { const r = await axios.get(`${API}/admin/stores`); setStores(r.data); } catch (err) { devLog('Failed to load stores:', err.message); }
  }, []);

  useEffect(() => { fetchAlerts(); fetchStores(); }, [fetchAlerts, fetchStores]);

  const handleSave = async () => {
    if (!form.title || !form.message || form.targetRoles.length === 0) { toast.error('Title, message, and at least one role required'); return; }
    try {
      if (editMode) { await axios.put(`${API}/admin/newsflash/${current.id}`, form); toast.success('Updated'); }
      else { await axios.post(`${API}/admin/newsflash`, form); toast.success('Alert created' + (form.severity === 'urgent' ? ' — Push notifications sent!' : '')); }
      setOpen(false); resetForm(); fetchAlerts();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  const handleEdit = (a) => {
    setCurrent(a); setForm({ title: a.title, message: a.message, severity: a.severity,
      targetRoles: a.targetRoles || [], targetStores: a.targetStores || [],
      requiresAcknowledgement: a.requiresAcknowledgement, expiryDate: a.expiryDate || '', active: a.active });
    setEditMode(true); setOpen(true);
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this alert?')) return;
    await axios.delete(`${API}/admin/newsflash/${id}`); toast.success('Deleted'); fetchAlerts();
  };

  const handleViewStatus = async (a) => {
    setStatusDialog(a);
    try { const r = await axios.get(`${API}/admin/newsflash/${a.id}/status`); setStatusData(r.data); }
    catch (e) { toast.error('Failed to load status'); }
  };

  const handleExportUnread = async (id) => {
    const r = await axios.get(`${API}/admin/newsflash/${id}/export-unread`, { responseType: 'blob' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([r.data]));
    a.download = `unread_users.xlsx`; a.click(); toast.success('Exported');
  };

  const toggleRole = (role) => {
    setForm(prev => ({ ...prev, targetRoles: prev.targetRoles.includes(role)
      ? prev.targetRoles.filter(r => r !== role) : [...prev.targetRoles, role] }));
  };

  const resetForm = () => {
    setForm({ title: '', message: '', severity: 'info', targetRoles: [], targetStores: [],
      requiresAcknowledgement: false, expiryDate: '', active: true });
    setEditMode(false); setCurrent(null);
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div><h2 className="text-2xl font-semibold">Newsflash / Alert Center</h2>
          <p className="text-sm text-muted-foreground">{alerts.length} alerts</p></div>
        <Dialog open={open} onOpenChange={o => { setOpen(o); if (!o) resetForm(); }}>
          <DialogTrigger asChild><Button className="btn-primary"><Plus className="w-4 h-4 mr-2" />Create Alert</Button></DialogTrigger>
          <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
            <DialogHeader><DialogTitle>{editMode ? 'Edit Alert' : 'Create New Alert'}</DialogTitle></DialogHeader>
            <div className="space-y-3">
              <div><Label>Title *</Label><Input value={form.title} onChange={e => setForm({...form, title: e.target.value})} /></div>
              <div><Label>Message *</Label><Textarea value={form.message} onChange={e => setForm({...form, message: e.target.value})} rows={3} /></div>
              <div><Label>Severity</Label>
                <Select value={form.severity} onValueChange={v => setForm({...form, severity: v})}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="info">Info (Blue)</SelectItem>
                    <SelectItem value="important">Important (Yellow)</SelectItem>
                    <SelectItem value="urgent">Urgent (Red) — sends push notification</SelectItem>
                  </SelectContent>
                </Select></div>
              <div>
                <Label>Target Roles *</Label>
                <div className="grid grid-cols-3 gap-1 mt-1">
                  {ROLES.map(r => (
                    <label key={r.value} className={`flex items-center gap-1.5 p-1.5 rounded cursor-pointer text-xs ${form.targetRoles.includes(r.value) ? 'bg-primary/10 text-primary font-medium' : 'bg-muted'}`}>
                      <input type="checkbox" checked={form.targetRoles.includes(r.value)} onChange={() => toggleRole(r.value)} className="rounded" />
                      {r.label}
                    </label>
                  ))}
                </div>
                <Button variant="ghost" size="sm" className="mt-1 text-xs" onClick={() => setForm({...form, targetRoles: ROLES.map(r => r.value)})}>Select All</Button>
              </div>
              <div><Label>Expiry Date</Label><Input type="date" value={form.expiryDate} onChange={e => setForm({...form, expiryDate: e.target.value})} /></div>
              <div className="flex items-center justify-between"><div><Label>Requires Acknowledgement</Label>
                <p className="text-xs text-muted-foreground">Users must mark as read</p></div>
                <Switch checked={form.requiresAcknowledgement} onCheckedChange={v => setForm({...form, requiresAcknowledgement: v})} /></div>
              <div className="flex items-center justify-between"><Label>Active</Label>
                <Switch checked={form.active} onCheckedChange={v => setForm({...form, active: v})} /></div>
              <Button onClick={handleSave} className="w-full btn-primary">{editMode ? 'Update' : 'Create Alert'}</Button>
            </div>
          </DialogContent>
        </Dialog>
      </div>

      {/* Alert List */}
      <div className="space-y-3">
        {alerts.map(a => {
          const s = SEVERITY_STYLES[a.severity] || SEVERITY_STYLES.info;
          const Icon = s.icon;
          return (
            <Card key={a.id} className={`${s.bg} border ${!a.active ? 'opacity-50' : ''}`}>
              <CardContent className="py-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Icon className={`w-4 h-4 ${s.text}`} />
                      <span className={`px-2 py-0.5 text-xs rounded-full uppercase font-bold ${s.badge}`}>{a.severity}</span>
                      <span className="font-semibold">{a.title}</span>
                      {!a.active && <span className="text-xs text-muted-foreground">(Inactive)</span>}
                    </div>
                    <p className="text-sm mt-1 text-muted-foreground">{a.message.length > 150 ? a.message.slice(0, 150) + '...' : a.message}</p>
                    <div className="flex items-center gap-3 mt-2 text-xs text-muted-foreground">
                      <span>Roles: {a.targetRoles?.length || 0}</span>
                      {a.requiresAcknowledgement && <span className="text-primary font-medium">Ack required</span>}
                      {a.expiryDate && <span>Expires: {a.expiryDate}</span>}
                    </div>
                  </div>
                  <div className="flex gap-1">
                    <Button variant="ghost" size="sm" onClick={() => handleViewStatus(a)} title="View Status"><Eye className="w-4 h-4" /></Button>
                    <Button variant="ghost" size="sm" onClick={() => handleEdit(a)}><Edit className="w-4 h-4" /></Button>
                    <Button variant="ghost" size="sm" onClick={() => handleDelete(a.id)}><Trash2 className="w-4 h-4 text-red-500" /></Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          );
        })}
        {alerts.length === 0 && <Card><CardContent className="py-8 text-center text-muted-foreground"><Megaphone className="w-10 h-10 mx-auto mb-2 opacity-50" /><p>No alerts created yet</p></CardContent></Card>}
      </div>

      {/* Status Dialog */}
      <Dialog open={!!statusDialog} onOpenChange={() => { setStatusDialog(null); setStatusData(null); }}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader><DialogTitle>Alert Status: {statusDialog?.title}</DialogTitle></DialogHeader>
          {statusData && (
            <div className="space-y-4">
              <div className="grid grid-cols-3 gap-3">
                <Card><CardContent className="pt-3 text-center"><p className="text-xs text-muted-foreground">Targeted</p><p className="text-2xl font-bold">{statusData.totalTargeted}</p></CardContent></Card>
                <Card className="border-green-200 bg-green-50"><CardContent className="pt-3 text-center"><p className="text-xs text-green-600">Acknowledged</p><p className="text-2xl font-bold text-green-600">{statusData.totalAcknowledged}</p></CardContent></Card>
                <Card className="border-red-200 bg-red-50"><CardContent className="pt-3 text-center"><p className="text-xs text-red-600">Unread</p><p className="text-2xl font-bold text-red-600">{statusData.totalUnread}</p></CardContent></Card>
              </div>
              <div className="flex justify-end">
                <Button variant="outline" size="sm" onClick={() => handleExportUnread(statusDialog.id)}><Download className="w-3 h-3 mr-1" />Export Unread</Button>
              </div>
              <div className="overflow-x-auto max-h-60 overflow-y-auto">
                <table className="w-full text-xs">
                  <thead><tr className="border-b bg-muted/50"><th className="text-left py-1 px-2">User</th><th className="text-left py-1 px-2">Role</th><th className="text-left py-1 px-2">Store</th><th className="text-center py-1 px-2">Status</th></tr></thead>
                  <tbody>
                    {statusData.users?.map((u, i) => (
                      <tr key={u.email || `user-${i}`} className="border-b"><td className="py-1 px-2">{u.email}</td><td className="py-1 px-2">{u.role}</td>
                        <td className="py-1 px-2">{u.storeName || u.storeId || '—'}</td>
                        <td className="text-center py-1 px-2">{u.acknowledged ? <span className="text-green-600">Read</span> : <span className="text-red-500 font-medium">Unread</span>}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default NewsflashAdmin;
