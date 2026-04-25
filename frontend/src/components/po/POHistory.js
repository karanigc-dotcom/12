import { useState } from 'react';
import axios from 'axios';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { toast } from 'sonner';
import { FileDown, FileSpreadsheet, X, CalendarDays, Search } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const POHistory = () => {
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [brand, setBrand] = useState('all');
  const [search, setSearch] = useState('');

  const { data } = useQuery({
    queryKey: ['po', 'list', dateFrom, dateTo, brand, search],
    queryFn: async () => {
      const params = new URLSearchParams();
      if (dateFrom) params.set('date_from', dateFrom);
      if (dateTo) params.set('date_to', dateTo);
      if (brand && brand !== 'all') params.set('brand', brand);
      if (search) params.set('search', search);
      return (await axios.get(`${API}/po/list?${params.toString()}`)).data;
    },
    staleTime: 10_000,
    keepPreviousData: true,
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

  const clearFilters = () => { setDateFrom(''); setDateTo(''); setBrand('all'); setSearch(''); };
  const hasFilters = !!(dateFrom || dateTo || (brand && brand !== 'all') || search);

  const items = data?.items || [];
  const brands = data?.brands || [];

  return (
    <Card>
      <CardHeader>
        <CardTitle>Saved Purchase Orders</CardTitle>
        <CardDescription>Last 500 confirmed POs. Use filters to narrow down.</CardDescription>
      </CardHeader>

      {/* Filter bar */}
      <CardContent className="py-3 border-y bg-muted/10 flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-1.5">
          <CalendarDays className="w-3.5 h-3.5 text-muted-foreground" />
          <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)}
            className="h-9 w-40" data-testid="po-date-from" />
          <span className="text-xs text-muted-foreground">to</span>
          <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)}
            className="h-9 w-40" data-testid="po-date-to" />
        </div>
        <div className="flex items-center gap-1.5">
          <span className="text-xs text-muted-foreground">Brand:</span>
          <Select value={brand} onValueChange={setBrand}>
            <SelectTrigger className="w-52 h-9" data-testid="po-brand-filter"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All brands</SelectItem>
              {brands.map((b) => <SelectItem key={b} value={b}>{b}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="relative">
          <Search className="w-3.5 h-3.5 absolute left-2.5 top-3 text-muted-foreground" />
          <Input placeholder="PO number..." value={search} onChange={(e) => setSearch(e.target.value)}
            className="h-9 w-48 pl-8" data-testid="po-search" />
        </div>
        {hasFilters && (
          <Button variant="ghost" size="sm" onClick={clearFilters} data-testid="po-clear-filters">
            <X className="w-3.5 h-3.5 mr-1" />Clear
          </Button>
        )}
        <div className="flex-1" />
        <div className="text-xs text-muted-foreground">
          <span className="font-medium">{items.length}</span> PO{items.length !== 1 ? 's' : ''}
        </div>
      </CardContent>

      <CardContent className="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/40">
                <th className="text-left py-2 px-3 font-medium">PO Number</th>
                <th className="text-left py-2 px-3 font-medium">Brand</th>
                <th className="text-left py-2 px-3 font-medium">Created By</th>
                <th className="text-left py-2 px-3 font-medium">Date</th>
                <th className="text-center py-2 px-3 font-medium">Items</th>
                <th className="text-center py-2 px-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {items.map((p) => (
                <tr key={p.id} className="hover:bg-muted/20" data-testid={`po-row-${p.id}`}>
                  <td className="py-2 px-3 font-mono font-medium">{p.poNumber}</td>
                  <td className="py-2 px-3">
                    {p.brand ? <Badge variant="outline" className="text-[10px]">{p.brand}</Badge> : <span className="text-muted-foreground text-xs">—</span>}
                    {(p.pendingSkuCount || 0) > 0 && (
                      <Badge variant="outline" className="ml-1 text-[10px] bg-yellow-50 text-yellow-700 border-yellow-300">
                        {p.pendingSkuCount} pending
                      </Badge>
                    )}
                  </td>
                  <td className="py-2 px-3 text-xs">{p.createdBy}</td>
                  <td className="py-2 px-3 text-xs">{(p.createdDate || (p.createdAt || '').slice(0, 10))}</td>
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
                <tr><td colSpan={6} className="text-center py-10 text-muted-foreground">
                  {hasFilters ? 'No POs match your filters.' : 'No POs yet. Scan one to get started.'}
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
};

export default POHistory;
