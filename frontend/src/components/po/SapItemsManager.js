import { useState } from 'react';
import axios from 'axios';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { useConfirm } from '@/hooks/useConfirm';
import { toast } from 'sonner';
import { Download, Upload, Trash2, Search } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const SapItemsManager = () => {
  const qc = useQueryClient();
  const { confirm, ConfirmDialog } = useConfirm();
  const [search, setSearch] = useState('');
  const [uploading, setUploading] = useState(false);

  const { data, refetch } = useQuery({
    queryKey: ['po', 'sap-items', search],
    queryFn: async () => {
      const { data } = await axios.get(`${API}/po/sap-items?search=${encodeURIComponent(search)}&limit=200`);
      return data;
    },
    staleTime: 10_000,
  });

  const downloadTemplate = async () => {
    try {
      const r = await axios.get(`${API}/po/sap-items/template`, { responseType: 'blob' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([r.data]));
      a.download = 'sap_items_template.xlsx'; a.click();
    } catch { toast.error('Download failed'); }
  };

  const handleUpload = async (file, mode) => {
    setUploading(true);
    try {
      const fd = new FormData(); fd.append('file', file);
      const { data } = await axios.post(`${API}/po/sap-items/upload?mode=${mode}`, fd,
        { headers: { 'Content-Type': 'multipart/form-data' } });
      toast.success(`${data.created} created, ${data.updated} updated — total ${data.total}`);
      qc.invalidateQueries({ queryKey: ['po', 'sap-items'] });
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Upload failed');
    } finally { setUploading(false); }
  };

  const handleClear = async () => {
    const ok = await confirm('Delete all SAP items?', 'This clears the entire master catalogue. Re-upload required.');
    if (!ok) return;
    await axios.delete(`${API}/po/sap-items`);
    toast.success('Cleared'); refetch();
  };

  const items = data?.items || [];
  const total = data?.total || 0;

  return (
    <>
      <div className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>SAP Items Master</CardTitle>
            <CardDescription>Upload a single-column-match source of truth. Match field = Item Description.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={downloadTemplate} data-testid="sap-template-btn">
              <Download className="w-4 h-4 mr-1" />Template
            </Button>
            <label className="cursor-pointer">
              <input type="file" accept=".xlsx,.xls" className="hidden"
                onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0], 'append')} />
              <Button variant="outline" size="sm" disabled={uploading} asChild data-testid="sap-append-btn">
                <span><Upload className="w-4 h-4 mr-1" />Append / Update</span>
              </Button>
            </label>
            <label className="cursor-pointer">
              <input type="file" accept=".xlsx,.xls" className="hidden"
                onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0], 'overwrite')} />
              <Button variant="outline" size="sm" disabled={uploading} className="border-orange-300 text-orange-700" asChild data-testid="sap-overwrite-btn">
                <span><Upload className="w-4 h-4 mr-1" />Overwrite All</span>
              </Button>
            </label>
            <Button variant="destructive" size="sm" onClick={handleClear} data-testid="sap-clear-btn">
              <Trash2 className="w-4 h-4 mr-1" />Clear
            </Button>
            <div className="flex-1" />
            <div className="text-sm text-muted-foreground self-center">Total: <b data-testid="sap-total">{total}</b></div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
            <div className="relative mb-3 max-w-sm">
              <Search className="absolute left-3 top-2.5 w-4 h-4 text-muted-foreground" />
              <Input placeholder="Search description..." value={search}
                onChange={(e) => setSearch(e.target.value)} className="pl-9" data-testid="sap-search" />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b bg-muted/40">
                    <th className="text-left py-2 px-3 w-24 font-medium">Item No.</th>
                    <th className="text-left py-2 px-3 font-medium">Item Description</th>
                    <th className="text-left py-2 px-3 w-40 font-medium">Manufacturer</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {items.map((it) => (
                    <tr key={it.itemNo} className="hover:bg-muted/20">
                      <td className="py-2 px-3 font-mono text-xs">{it.itemNo}</td>
                      <td className="py-2 px-3">{it.itemDescription}</td>
                      <td className="py-2 px-3 text-muted-foreground">{it.manufacturerName || '—'}</td>
                    </tr>
                  ))}
                  {items.length === 0 && (
                    <tr><td colSpan={3} className="text-center py-8 text-muted-foreground">
                      {total === 0 ? 'No items yet. Upload a template to start.' : 'No matches for your search.'}
                    </td></tr>
                  )}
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

export default SapItemsManager;
