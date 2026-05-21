import { useState } from 'react';
import axios from 'axios';
import { useFetch } from '@/hooks/useFetch';
import { useConfirm } from '@/hooks/useConfirm';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Switch } from '@/components/ui/switch';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Plus, Edit, Trash2, DollarSign, Upload, Download, RefreshCw, Send } from 'lucide-react';
import RuleDiagnostics from './RuleDiagnostics';

const PRICE_LABELS = {
  at_mop1: 'Incentive only if unit price >= MOP1',
  at_mop3: 'Incentive only if unit price >= MOP3',
};
const getPriceLabel = (cond, pct) => PRICE_LABELS[cond] || `Incentive only if unit price >= ${cond.startsWith('mop1') ? 'MOP1' : 'MOP3'} - ${pct || 0}%`;

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const getRuleScopeLabel = (rule) => {
  if (rule.sku) return `SKU: ${rule.sku}`;
  if (rule.brand) return `Brand: ${rule.brand}`;
  return `Cat: ${rule.category}`;
};

const getRateLabel = (rule) => {
  if (rule.incentiveType === 'per_unit') {
    return rule.rateType === 'percent' ? `${rule.rate}% of sales` : `₹${rule.rate}/unit`;
  }
  const suffix = rule.rateType === 'percent' ? '(%)' : '(₹)';
  return `${rule.slabs?.length} slabs ${suffix}`;
};

const getPriceConditionLabel = (rule) => {
  if (rule.priceCondition === 'at_mop') return 'At MOP1';
  if (rule.priceCondition === 'mop_less_percent') return `MOP1 -${rule.priceThresholdPercent}%`;
  return '\u2014';
};

const IncentiveManagement = () => {
  const [month, setMonth] = useState(new Date().toISOString().slice(0, 7));
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [current, setCurrent] = useState(null);
  const [form, setForm] = useState({
    name: '', incentiveType: 'per_unit', rateType: 'flat', applicableTo: 'promoter',
    category: '', brand: '', sku: '', rate: '', slabs: [],
    priceCondition: 'none', priceThresholdPercent: '',
    validFrom: '2026-01-01', validTo: '2027-12-31', active: true,
  });
  const [newSlab, setNewSlab] = useState({ minQty: '', amount: '' });
  const [selectedIds, setSelectedIds] = useState(new Set());

  const { data: rules = [], refetch: refetchRules } = useFetch(['admin', 'incentive-rules'], '/admin/incentive-rules', { staleTime: 30_000 });
  const { data: overview } = useFetch(['admin', 'incentive-overview', month], `/admin/incentive-overview?month=${month}`, { staleTime: 30_000 });
  const { confirm, ConfirmDialog } = useConfirm();

  const handleSave = async () => {
    if (!form.name || !form.category) { toast.error('Name and Category required'); return; }
    const payload = { ...form, rate: form.rate ? parseFloat(form.rate) : null,
      priceThresholdPercent: form.priceThresholdPercent ? parseFloat(form.priceThresholdPercent) : null };
    try {
      if (editMode) { await axios.put(`${API}/admin/incentive-rules/${current.id}`, payload); }
      else { await axios.post(`${API}/admin/incentive-rules`, payload); }
      toast.success(editMode ? 'Updated' : 'Created'); setOpen(false); resetForm(); refetchRules();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  const handleEdit = (r) => {
    setCurrent(r); setForm({ name: r.name, incentiveType: r.incentiveType, rateType: r.rateType || 'flat',
      applicableTo: r.applicableTo || 'promoter', category: r.category || '', brand: r.brand || '', sku: r.sku || '',
      rate: r.rate || '', slabs: r.slabs || [], priceCondition: r.priceCondition || 'none',
      priceThresholdPercent: r.priceThresholdPercent || '', validFrom: r.validFrom, validTo: r.validTo, active: r.active });
    setEditMode(true); setOpen(true);
  };

  const handleDelete = async (id) => {
    const ok = await confirm('Delete this incentive rule?', 'This will permanently remove the rule.');
    if (!ok) return;
    await axios.delete(`${API}/admin/incentive-rules/${id}`); toast.success('Deleted'); refetchRules();
  };

  const toggleSelect = (id) => {
    const next = new Set(selectedIds);
    next.has(id) ? next.delete(id) : next.add(id);
    setSelectedIds(next);
  };

  const toggleSelectAll = () => {
    if (selectedIds.size === rules.length) setSelectedIds(new Set());
    else setSelectedIds(new Set(rules.map(r => r.id)));
  };

  const handleBulkDelete = async () => {
    if (selectedIds.size === 0) return;
    const ok = await confirm(
      `Delete ${selectedIds.size} incentive rule${selectedIds.size > 1 ? 's' : ''}?`,
      'This will permanently remove the selected rules. Existing promoter payouts that already used these rules are NOT affected.',
    );
    if (!ok) return;
    try {
      const r = await axios.post(`${API}/admin/incentive-rules/bulk-delete`, {
        ruleIds: Array.from(selectedIds),
      });
      toast.success(`Deleted ${r.data.deleted} rules`);
      setSelectedIds(new Set());
      refetchRules();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Bulk delete failed');
    }
  };

  const resetForm = () => {
    setForm({ name: '', incentiveType: 'per_unit', rateType: 'flat', applicableTo: 'promoter', category: '', brand: '', sku: '', rate: '', slabs: [], priceCondition: 'none', priceThresholdPercent: '', validFrom: '2026-01-01', validTo: '2027-12-31', active: true });
    setEditMode(false); setCurrent(null);
  };

  const addSlab = () => {
    if (!newSlab.minQty || !newSlab.amount) return;
    setForm({ ...form, slabs: [...form.slabs, { minQty: parseInt(newSlab.minQty), amount: parseInt(newSlab.amount) }].sort((a, b) => a.minQty - b.minQty) });
    setNewSlab({ minQty: '', amount: '' });
  };

  const handleRecalc = async () => {
    try { await axios.post(`${API}/admin/recalculate-incentives?month=${month}`); toast.success('Recalculated'); }
    catch (e) { toast.error('Failed'); }
  };

  const handlePublishToPayouts = async () => {
    if (!window.confirm(
      `Publish all Locked + Approved incentives for ${month} → Promoter Payouts pipeline?\n\nPayouts will be created in 'awaiting_promoter' state. Each promoter will see a PayMe button.`
    )) return;
    try {
      const r = await axios.post(`${API}/admin/incentives/publish-to-payouts?month=${month}`);
      const { published, updated, skipped, errorCount } = r.data;
      toast.success(`Published ${published} new · Updated ${updated} · Skipped ${skipped}` + (errorCount ? ` · ${errorCount} errors` : ''));
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Publish failed');
    }
  };

  return (
  <>
    <div className="space-y-6">
      {/* Overview */}
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-semibold">Incentive Management</h2>
        <div className="flex gap-2 items-center">
          <Input type="month" value={month} onChange={e => setMonth(e.target.value)} className="w-40" />
          <Button variant="outline" size="sm" onClick={handleRecalc} data-testid="recalc-incentives-btn"><RefreshCw className="w-3 h-3 mr-1" />Recalculate</Button>
          <Button size="sm" onClick={handlePublishToPayouts} data-testid="publish-to-payouts-btn"><Send className="w-3 h-3 mr-1" />Publish to Payouts</Button>
        </div>
      </div>

      {overview && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Total Payout</p>
            <p className="text-2xl font-bold text-primary">₹{Math.round(overview.totalPayout).toLocaleString()}</p></CardContent></Card>
          <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Promoters</p>
            <p className="text-2xl font-bold">{overview.totalPromoters}</p></CardContent></Card>
          <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Projected</p>
            <p className="text-2xl font-bold text-yellow-600">{overview.projected}</p></CardContent></Card>
          <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Approved</p>
            <p className="text-2xl font-bold text-green-600">{overview.approved}</p></CardContent></Card>
          <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Locked</p>
            <p className="text-2xl font-bold text-blue-600">{overview.locked}</p></CardContent></Card>
        </div>
      )}

      {/* Sales Upload */}
      <Card>
        <CardHeader><CardTitle className="text-base">Sales Data</CardTitle></CardHeader>
        <CardContent className="flex gap-2">
          <Button variant="outline" size="sm" onClick={async () => {
            const r = await axios.get(`${API}/admin/download-template/sales`, {responseType:'blob'});
            const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([r.data]));
            a.download = 'sales_template.xlsx'; a.click(); toast.success('Downloaded');
          }}><Download className="w-3 h-3 mr-1" />Template</Button>
          <label className="cursor-pointer"><input type="file" accept=".xlsx,.xls" className="hidden" onChange={async e => {
            const file = e.target.files?.[0]; if (!file) return;
            const fd = new FormData(); fd.append('file', file);
            try { const r = await axios.post(`${API}/admin/upload-sales`, fd, {headers:{'Content-Type':'multipart/form-data'}});
              toast.success(`${r.data.success} sales uploaded`);
            } catch (err) { toast.error(err.response?.data?.detail || 'Failed'); }
          }} /><Button variant="outline" size="sm" asChild><span><Upload className="w-3 h-3 mr-1" />Upload Sales</span></Button></label>
          <span className="text-xs text-muted-foreground self-center">{overview?.activeSales || 0} active transactions this month</span>
        </CardContent>
      </Card>

      {/* Rule Health Diagnostics — surfaces why rules aren't producing payouts and offers one-click fixes */}
      <RuleDiagnostics month={month} />


      {/* Rules */}
      <Card>
        <CardHeader>
          <div className="flex justify-between items-center">
            <CardTitle className="text-base">
              Incentive Rules
              {selectedIds.size > 0 && (
                <span className="ml-2 text-xs font-normal text-muted-foreground">
                  ({selectedIds.size} selected)
                </span>
              )}
            </CardTitle>
            <div className="flex gap-2">
              {selectedIds.size > 0 && (
                <Button variant="destructive" size="sm" onClick={handleBulkDelete} data-testid="bulk-delete-rules-btn">
                  <Trash2 className="w-3 h-3 mr-1" />Delete {selectedIds.size} selected
                </Button>
              )}
              <Button variant="outline" size="sm" onClick={async () => {
                const r = await axios.get(`${API}/admin/export-incentive-rules`, {responseType:'blob'});
                const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([r.data]));
                a.download = 'incentive_rules.xlsx'; a.click(); toast.success('Exported');
              }}><Download className="w-3 h-3 mr-1" />Export</Button>
              <Button variant="outline" size="sm" onClick={async () => {
                const r = await axios.get(`${API}/admin/download-template/incentive-rules`, {responseType:'blob'});
                const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([r.data]));
                a.download = 'incentive_rules_template.xlsx'; a.click(); toast.success('Template downloaded');
              }}><Download className="w-3 h-3 mr-1" />Template</Button>
              <label className="cursor-pointer"><input type="file" accept=".xlsx,.xls" className="hidden" onChange={async e => {
                const file = e.target.files?.[0]; if (!file) return;
                const fd = new FormData(); fd.append('file', file);
                try { const r = await axios.post(`${API}/admin/bulk-upload-incentive-rules`, fd, {headers:{'Content-Type':'multipart/form-data'}});
                  toast.success(`${r.data.success} rules created, ${r.data.errors.length} errors`); refetchRules();
                } catch (err) { toast.error(err.response?.data?.detail || 'Failed'); }
              }} /><Button variant="outline" size="sm" asChild><span><Upload className="w-3 h-3 mr-1" />Bulk Upload</span></Button></label>
              <Dialog open={open} onOpenChange={o => { setOpen(o); if (!o) resetForm(); }}>
                <DialogTrigger asChild><Button size="sm"><Plus className="w-3 h-3 mr-1" />Add Rule</Button></DialogTrigger>
              <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
                <DialogHeader><DialogTitle>{editMode ? 'Edit Rule' : 'Add Incentive Rule'}</DialogTitle></DialogHeader>
                <div className="space-y-3">
                  <div className="grid grid-cols-3 gap-3">
                    <div><Label>Name</Label><Input value={form.name} onChange={e => setForm({...form, name: e.target.value})} /></div>
                    <div><Label>Applicable To</Label>
                      <Select value={form.applicableTo} onValueChange={v => setForm({...form, applicableTo: v})}>
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent><SelectItem value="promoter">Promoter</SelectItem><SelectItem value="store_manager">Store Manager</SelectItem></SelectContent>
                      </Select></div>
                    <div><Label>Type</Label>
                      <Select value={form.incentiveType} onValueChange={v => setForm({...form, incentiveType: v})}>
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent><SelectItem value="per_unit">Per Unit</SelectItem><SelectItem value="slab">Slab Based</SelectItem></SelectContent>
                      </Select></div>
                  </div>
                  <div className="border rounded p-3 space-y-2">
                    <Label className="text-xs font-semibold">Match Criteria (most specific wins: SKU {'>'} Brand {'>'} Category)</Label>
                    <div className="grid grid-cols-3 gap-2">
                      <div><Label className="text-xs">Category</Label><Input value={form.category} onChange={e => setForm({...form, category: e.target.value})} placeholder="e.g., Battery" className="h-8 text-xs" /></div>
                      <div><Label className="text-xs">Brand</Label><Input value={form.brand} onChange={e => setForm({...form, brand: e.target.value})} placeholder="e.g., Exide" className="h-8 text-xs" /></div>
                      <div><Label className="text-xs">SKU</Label><Input value={form.sku} onChange={e => setForm({...form, sku: e.target.value})} placeholder="e.g., BAT-100AH" className="h-8 text-xs" /></div>
                    </div>
                    <p className="text-[10px] text-muted-foreground">Leave blank for broader matching. SKU-level rules override Brand-level, which override Category-level.</p>
                  </div>
                  <div className="grid grid-cols-3 gap-3">
                    <div><Label>Type</Label>
                      <Select value={form.incentiveType} onValueChange={v => setForm({...form, incentiveType: v})}>
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent><SelectItem value="per_unit">Per Unit</SelectItem><SelectItem value="slab">Slab Based</SelectItem></SelectContent>
                      </Select></div>
                    <div><Label>Rate Mode</Label>
                      <Select value={form.rateType} onValueChange={v => setForm({...form, rateType: v})}>
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent><SelectItem value="flat">Flat (₹)</SelectItem><SelectItem value="percent">% of Sales</SelectItem></SelectContent>
                      </Select></div>
                    {form.incentiveType === 'per_unit' && <div><Label>{form.rateType === 'percent' ? 'Rate (%)' : 'Rate (₹)'}</Label><Input type="number" value={form.rate} onChange={e => setForm({...form, rate: e.target.value})} placeholder={form.rateType === 'percent' ? 'e.g., 2.5' : 'e.g., 250'} /></div>}
                  </div>
                  {form.incentiveType === 'slab' && (
                    <div className="border rounded p-3 space-y-2">
                      <Label>Slabs</Label>
                      {form.slabs.map((s, i) => (
                        <div key={`slab-${s.minQty}-${s.amount}`} className="flex items-center gap-2 text-sm">
                          <span className="font-mono">{s.minQty}+ units → {form.rateType === 'percent' ? `${s.amount}%` : `₹${s.amount.toLocaleString()}`}</span>
                          <Button variant="ghost" size="sm" onClick={() => setForm({...form, slabs: form.slabs.filter((_, j) => j !== i)})}><Trash2 className="w-3 h-3 text-red-500" /></Button>
                        </div>
                      ))}
                      <div className="flex gap-2">
                        <Input placeholder="Min Qty" type="number" value={newSlab.minQty} onChange={e => setNewSlab({...newSlab, minQty: e.target.value})} className="w-24" />
                        <Input placeholder={form.rateType === 'percent' ? '% value' : '₹ Amount'} type="number" value={newSlab.amount} onChange={e => setNewSlab({...newSlab, amount: e.target.value})} className="w-28" />
                        <Button size="sm" variant="outline" onClick={addSlab}><Plus className="w-3 h-3" /></Button>
                      </div>
                    </div>
                  )}
                  <div className="grid grid-cols-2 gap-3">
                    <div><Label>Valid From</Label><Input type="date" value={form.validFrom} onChange={e => setForm({...form, validFrom: e.target.value})} /></div>
                    <div><Label>Valid To</Label><Input type="date" value={form.validTo} onChange={e => setForm({...form, validTo: e.target.value})} /></div>
                  </div>
                  <div className="border rounded p-3 space-y-2">
                    <Label>Price Condition (MOP1)</Label>
                    <Select value={form.priceCondition} onValueChange={v => setForm({...form, priceCondition: v})}>
                      <SelectTrigger><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="none">No price condition</SelectItem>
                        <SelectItem value="at_mop1">At MOP1 (sold at or above MOP1)</SelectItem>
                        <SelectItem value="mop1_less_pct">MOP1 less % (minimum price)</SelectItem>
                        <SelectItem value="at_mop3">At MOP3 (sold at or above MOP3)</SelectItem>
                        <SelectItem value="mop3_less_pct">MOP3 less % (minimum price)</SelectItem>
                      </SelectContent>
                    </Select>
                    {(form.priceCondition === 'mop1_less_pct' || form.priceCondition === 'mop3_less_pct') && (
                      <div><Label className="text-xs">Max discount % from {form.priceCondition.startsWith('mop1') ? 'MOP1' : 'MOP3'}</Label>
                        <Input type="number" placeholder="e.g., 5" value={form.priceThresholdPercent}
                          onChange={e => setForm({...form, priceThresholdPercent: e.target.value})} /></div>
                    )}
                    {form.priceCondition !== 'none' && (
                      <p className="text-xs text-muted-foreground">
                        {getPriceLabel(form.priceCondition, form.priceThresholdPercent)}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center justify-between"><Label>Active</Label>
                    <Switch checked={form.active} onCheckedChange={v => setForm({...form, active: v})} /></div>
                  <Button onClick={handleSave} className="w-full btn-primary">{editMode ? 'Update' : 'Create'}</Button>
                </div>
              </DialogContent>
            </Dialog>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b bg-muted/50">
                <th className="w-8 px-2"><input type="checkbox" checked={rules.length > 0 && selectedIds.size === rules.length} onChange={toggleSelectAll} data-testid="select-all-rules" /></th>
                <th className="text-left py-2 px-3">Name</th><th className="text-left py-2 px-3">For</th><th className="text-left py-2 px-3">Type</th>
                <th className="text-left py-2 px-3">Match</th><th className="text-left py-2 px-3">Rate/Slabs</th>
                <th className="text-left py-2 px-3">Price Rule</th>
                <th className="text-center py-2 px-3">Status</th><th className="text-center py-2 px-3">Actions</th>
              </tr></thead>
              <tbody>
                {rules.map(r => (
                  <tr key={r.id} className={`border-b hover:bg-muted/30 ${selectedIds.has(r.id) ? 'bg-blue-50' : ''}`}>
                    <td className="px-2"><input type="checkbox" checked={selectedIds.has(r.id)} onChange={() => toggleSelect(r.id)} data-testid={`select-rule-${r.id}`} /></td>
                    <td className="py-2 px-3 font-medium">{r.name}</td>
                    <td className="py-2 px-3"><span className={`px-2 py-0.5 text-xs rounded-full ${r.applicableTo === 'store_manager' ? 'bg-blue-100 text-blue-700' : 'bg-green-100 text-green-700'}`}>{r.applicableTo === 'store_manager' ? 'SM' : 'Promoter'}</span></td>
                    <td className="py-2 px-3"><span className={`px-2 py-0.5 text-xs rounded-full ${r.incentiveType === 'per_unit' ? 'bg-blue-100 text-blue-700' : 'bg-purple-100 text-purple-700'}`}>{r.incentiveType === 'per_unit' ? 'Per Unit' : 'Slab'}</span></td>
                    <td className="py-2 px-3 text-xs">{getRuleScopeLabel(r)}</td>
                    <td className="py-2 px-3 text-xs">{getRateLabel(r)}</td>
                    <td className="py-2 px-3 text-xs">{getPriceConditionLabel(r)}</td>
                    <td className="text-center py-2 px-3">{r.active ? <span className="text-green-600 text-xs">Active</span> : <span className="text-red-500 text-xs">Inactive</span>}</td>
                    <td className="text-center py-2 px-3">
                      <Button variant="ghost" size="sm" onClick={() => handleEdit(r)}><Edit className="w-3 h-3" /></Button>
                      <Button variant="ghost" size="sm" onClick={() => handleDelete(r.id)}><Trash2 className="w-3 h-3 text-red-500" /></Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
    <ConfirmDialog />
  </>
  );
};

export default IncentiveManagement;
