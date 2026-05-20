import { useState, useEffect, useRef, useCallback } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Loader2, Upload, Download, Target, Trash2 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const formatINR = n => `₹${Number(n || 0).toLocaleString('en-IN')}`;
const formatNum = n => Number(n || 0).toLocaleString('en-IN');

export default function TargetsManagement() {
  const fileRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [targets, setTargets] = useState([]);
  const [form, setForm] = useState({ storeId: '', category: '', targetQty: '', targetValue: '' });

  const refresh = useCallback(async () => {
    try {
      const r = await axios.get(`${API}/admin/targets?month=${month}`);
      setTargets(r.data.targets || []);
    } catch (e) {
      toast.error('Failed to load targets');
    }
  }, [month]);

  useEffect(() => { refresh(); }, [refresh]);

  const downloadTemplate = async () => {
    try {
      const r = await axios.get(`${API}/admin/targets/template`, { responseType: 'blob' });
      const url = URL.createObjectURL(new Blob([r.data]));
      const a = document.createElement('a');
      a.href = url; a.download = 'targets_template.xlsx'; a.click();
      URL.revokeObjectURL(url);
    } catch (e) { toast.error('Template download failed'); }
  };

  const upload = async (file) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      toast.error('Only .xlsx files'); return;
    }
    setBusy(true);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const r = await axios.post(`${API}/admin/targets/upload`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      const { ingested, errorRows } = r.data;
      toast.success(`Ingested ${ingested}` + (errorRows ? ` · ${errorRows} errors` : ''));
      refresh();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Upload failed');
    } finally { setBusy(false); }
  };

  const upsert = async () => {
    if (!form.storeId || !form.category || !form.targetQty) {
      toast.error('Fill StoreId, Category, and TargetQty');
      return;
    }
    try {
      await axios.post(`${API}/admin/targets`, {
        storeId: form.storeId.trim().toUpperCase(),
        category: form.category.trim().toUpperCase(),
        month,
        targetQty: parseFloat(form.targetQty),
        targetValue: parseFloat(form.targetValue || 0),
      });
      setForm({ storeId: '', category: '', targetQty: '', targetValue: '' });
      toast.success('Target saved');
      refresh();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Save failed');
    }
  };

  const remove = async (t) => {
    if (!window.confirm(`Delete target for ${t.storeId} / ${t.category} / ${t.month}?`)) return;
    try {
      await axios.delete(`${API}/admin/targets/${t.storeId}/${encodeURIComponent(t.category)}/${t.month}`);
      toast.success('Deleted');
      refresh();
    } catch (e) {
      toast.error('Delete failed');
    }
  };

  return (
    <div className="space-y-6" data-testid="targets-management">
      <div className="flex justify-between items-center flex-wrap gap-3">
        <div>
          <h2 className="text-2xl font-semibold flex items-center gap-2">
            <Target className="w-6 h-6" /> Store Targets
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            Per-store, per-category monthly targets · drives the Manager/Head TGT vs ACH dashboards and the incentive target-gate rule pattern
          </p>
        </div>
        <Input type="month" value={month} onChange={e => setMonth(e.target.value)} className="w-44" data-testid="targets-month" />
      </div>

      {/* Bulk + Manual */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardContent className="p-6 space-y-3">
            <h3 className="font-medium text-sm">Bulk upload</h3>
            <p className="text-xs text-muted-foreground">5 columns: StoreId · Category · Month · TargetQty · TargetValue</p>
            <input ref={fileRef} type="file" accept=".xlsx" className="hidden"
                   onChange={e => upload(e.target.files?.[0])} data-testid="targets-file-input" />
            <div className="flex gap-2">
              <Button variant="outline" onClick={downloadTemplate} data-testid="targets-template-btn">
                <Download className="w-4 h-4 mr-2" />Template
              </Button>
              <Button onClick={() => fileRef.current?.click()} disabled={busy} data-testid="targets-upload-btn">
                {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Upload className="w-4 h-4 mr-2" />}
                Upload .xlsx
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6 space-y-3">
            <h3 className="font-medium text-sm">Manual add — single row</h3>
            <div className="grid grid-cols-2 gap-2">
              <Input value={form.storeId} onChange={e => setForm({ ...form, storeId: e.target.value })} placeholder="StoreId (e.g. STR001)" data-testid="targets-input-storeId" />
              <Input value={form.category} onChange={e => setForm({ ...form, category: e.target.value })} placeholder="Category" data-testid="targets-input-category" />
              <Input type="number" value={form.targetQty} onChange={e => setForm({ ...form, targetQty: e.target.value })} placeholder="Target Qty" data-testid="targets-input-qty" />
              <Input type="number" value={form.targetValue} onChange={e => setForm({ ...form, targetValue: e.target.value })} placeholder="Target Value (₹)" data-testid="targets-input-value" />
            </div>
            <Button onClick={upsert} className="w-full" data-testid="targets-save-btn">Save / Update</Button>
          </CardContent>
        </Card>
      </div>

      {/* Existing targets */}
      <Card>
        <CardContent className="p-6">
          <h3 className="font-medium text-sm mb-3">Targets for {month} ({targets.length})</h3>
          {targets.length === 0 ? (
            <p className="text-sm text-muted-foreground italic">No targets for this month.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/30 text-xs">
                  <tr>
                    <th className="text-left py-2 px-3">Store</th>
                    <th className="text-left py-2 px-3">Category</th>
                    <th className="text-right py-2 px-3">Target Qty</th>
                    <th className="text-right py-2 px-3">Target Value</th>
                    <th className="text-left py-2 px-3">Source</th>
                    <th className="text-right py-2 px-3">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {targets.map(t => (
                    <tr key={`${t.storeId}-${t.category}-${t.month}`} className="border-t hover:bg-muted/20" data-testid="target-row">
                      <td className="py-1.5 px-3 font-mono text-xs">{t.storeId}</td>
                      <td className="py-1.5 px-3">{t.category}</td>
                      <td className="py-1.5 px-3 text-right">{formatNum(t.targetQty)}</td>
                      <td className="py-1.5 px-3 text-right font-medium">{formatINR(t.targetValue)}</td>
                      <td className="py-1.5 px-3 text-xs text-muted-foreground">{t.source}</td>
                      <td className="py-1.5 px-3 text-right">
                        <Button size="sm" variant="ghost" onClick={() => remove(t)} className="text-red-600">
                          <Trash2 className="w-3.5 h-3.5" />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
