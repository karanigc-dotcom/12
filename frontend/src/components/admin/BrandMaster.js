import { useState } from 'react';
import axios from 'axios';
import { useFetch } from '@/hooks/useFetch';
import { useConfirm } from '@/hooks/useConfirm';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogTrigger } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Plus, Trash2, Edit, Tag, Download, Upload } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const CATEGORIES = ['Retail', 'Mobile', 'Finance'];

const BrandMaster = () => {
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [current, setCurrent] = useState(null);
  const [form, setForm] = useState({ name: '', category: 'Retail' });

  const { data: brands = [], refetch: refetchBrands } = useFetch(['admin', 'brands'], '/admin/brands', { staleTime: 60_000 });
  const { confirm, ConfirmDialog } = useConfirm();

  const handleSave = async () => {
    if (!form.name) { toast.error('Brand name required'); return; }
    try {
      if (editMode) { await axios.put(`${API}/admin/brands/${current.id}`, form); toast.success('Updated'); }
      else { await axios.post(`${API}/admin/brands`, form); toast.success('Brand created'); }
      setOpen(false); resetForm(); refetchBrands();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  const handleEdit = (b) => { setCurrent(b); setForm({ name: b.name, category: b.category }); setEditMode(true); setOpen(true); };
  const handleDelete = async (id) => {
    const ok = await confirm('Delete this brand?', 'Active promoters using this brand will not be affected.');
    if (!ok) return;
    await axios.delete(`${API}/admin/brands/${id}`); toast.success('Deleted'); refetchBrands();
  };
  const resetForm = () => { setForm({ name: '', category: 'Retail' }); setEditMode(false); setCurrent(null); };

  return (
  <>
    <div>
      <div className="flex justify-between items-center mb-4">
        <div><h2 className="text-2xl font-semibold">Brand Master</h2>
          <p className="text-sm text-muted-foreground">{brands.length} brands</p></div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={async () => {
            const r = await axios.get(`${API}/admin/export-brands`, {responseType:'blob'});
            const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([r.data]));
            a.download = 'brand_master.xlsx'; a.click(); toast.success('Downloaded');
          }}><Download className="w-3 h-3 mr-1" />Export</Button>
          <Button variant="outline" size="sm" onClick={async () => {
            const r = await axios.get(`${API}/admin/download-template/brands`, {responseType:'blob'});
            const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([r.data]));
            a.download = 'brands_template.xlsx'; a.click(); toast.success('Template downloaded');
          }}><Download className="w-3 h-3 mr-1" />Template</Button>
          <label className="cursor-pointer">
            <input type="file" accept=".xlsx,.xls" className="hidden" onChange={async (e) => {
              const file = e.target.files?.[0]; if (!file) return;
              const fd = new FormData(); fd.append('file', file);
              try { const r = await axios.post(`${API}/admin/bulk-upload-brands`, fd, {headers:{'Content-Type':'multipart/form-data'}});
                toast.success(`${r.data.created} created, ${r.data.updated} updated, ${r.data.errors?.length || 0} errors`); refetchBrands();
              } catch (err) { toast.error(err.response?.data?.detail || 'Upload failed'); }
            }} />
            <Button variant="outline" size="sm" asChild><span><Upload className="w-3 h-3 mr-1" />Bulk Upload</span></Button>
          </label>
          <Dialog open={open} onOpenChange={o => { setOpen(o); if (!o) resetForm(); }}>
            <DialogTrigger asChild><Button className="btn-primary"><Plus className="w-4 h-4 mr-2" />Add Brand</Button></DialogTrigger>
          <DialogContent>
            <DialogHeader><DialogTitle>{editMode ? 'Edit Brand' : 'Add Brand'}</DialogTitle>
              <DialogDescription>Brand with business category</DialogDescription></DialogHeader>
            <div className="space-y-3">
              <div><Label>Brand Name</Label><Input value={form.name} onChange={e => setForm({...form, name: e.target.value})} placeholder="e.g., Samsung" /></div>
              <div><Label>Category</Label>
                <Select value={form.category} onValueChange={v => setForm({...form, category: v})}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{CATEGORIES.map(c => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
                </Select></div>
              <Button onClick={handleSave} className="w-full btn-primary">{editMode ? 'Update' : 'Create'}</Button>
            </div>
          </DialogContent>
        </Dialog>
        </div>
      </div>
      <Card>
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead><tr className="border-b bg-muted/50">
              <th className="text-left py-2 px-4">Brand</th><th className="text-left py-2 px-4">Category</th><th className="text-center py-2 px-4">Actions</th>
            </tr></thead>
            <tbody>
              {brands.map(b => (
                <tr key={b.id} className="border-b hover:bg-muted/30">
                  <td className="py-2 px-4 font-medium flex items-center gap-2"><Tag className="w-3 h-3 text-primary" />{b.name}</td>
                  <td className="py-2 px-4"><span className={`px-2 py-0.5 text-xs rounded-full ${b.category === 'Mobile' ? 'bg-blue-100 text-blue-700' : b.category === 'Finance' ? 'bg-purple-100 text-purple-700' : 'bg-green-100 text-green-700'}`}>{b.category}</span></td>
                  <td className="py-2 px-4 text-center">
                    <Button variant="ghost" size="sm" onClick={() => handleEdit(b)}><Edit className="w-3 h-3" /></Button>
                    <Button variant="ghost" size="sm" onClick={() => handleDelete(b.id)}><Trash2 className="w-3 h-3 text-red-500" /></Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {brands.length === 0 && <div className="text-center py-8 text-muted-foreground"><Tag className="w-10 h-10 mx-auto mb-2 opacity-50" /><p>No brands defined</p></div>}
        </CardContent>
      </Card>
    </div>
    <ConfirmDialog />
  </>
  );
};

export default BrandMaster;
