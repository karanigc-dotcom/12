import axios from 'axios';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { FileDown, FileSpreadsheet } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const POHistory = () => {
  const { data } = useQuery({
    queryKey: ['po', 'list'],
    queryFn: async () => (await axios.get(`${API}/po/list`)).data,
    staleTime: 15_000,
  });

  const download = async (id, fmt, name) => {
    try {
      const r = await axios.get(`${API}/po/${id}/${fmt}`, { responseType: 'blob' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([r.data]));
      a.download = `${name}.${fmt === 'pdf' ? 'pdf' : 'xlsx'}`;
      a.click();
    } catch { toast.error('Download failed'); }
  };

  const items = data?.items || [];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Saved Purchase Orders</CardTitle>
        <CardDescription>Last 200 confirmed POs</CardDescription>
      </CardHeader>
      <CardContent className="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/40">
                <th className="text-left py-2 px-3 font-medium">PO Number</th>
                <th className="text-left py-2 px-3 font-medium">Created By</th>
                <th className="text-left py-2 px-3 font-medium">Created At</th>
                <th className="text-center py-2 px-3 font-medium">Items</th>
                <th className="text-center py-2 px-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {items.map((p) => (
                <tr key={p.id} className="hover:bg-muted/20" data-testid={`po-row-${p.id}`}>
                  <td className="py-2 px-3 font-mono font-medium">{p.poNumber}</td>
                  <td className="py-2 px-3 text-xs">{p.createdBy}</td>
                  <td className="py-2 px-3 text-xs">{(p.createdAt || '').slice(0, 19)}</td>
                  <td className="py-2 px-3 text-center">{(p.items || []).length}</td>
                  <td className="py-2 px-3 text-center">
                    <Button variant="ghost" size="sm" onClick={() => download(p.id, 'pdf', p.poNumber)} title="PDF">
                      <FileDown className="w-4 h-4" />
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => download(p.id, 'excel', p.poNumber)} title="Excel">
                      <FileSpreadsheet className="w-4 h-4" />
                    </Button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr><td colSpan={5} className="text-center py-10 text-muted-foreground">No POs yet. Scan one to get started.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
};

export default POHistory;
