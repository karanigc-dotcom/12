import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { UserCheck, Search } from 'lucide-react';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const CATEGORIES = ['Retail', 'Mobile', 'Finance'];

const HeadPromoterMaster = () => {
  const [promoters, setPromoters] = useState([]);
  const [stores, setStores] = useState([]);
  const [filterCat, setFilterCat] = useState('all');
  const [filterStore, setFilterStore] = useState('all');
  const [search, setSearch] = useState('');

  const fetchPromoters = useCallback(async () => {
    const p = new URLSearchParams();
    if (filterCat !== 'all') p.append('category', filterCat);
    if (filterStore !== 'all') p.append('store_id', filterStore);
    try { const r = await axios.get(`${API}/head/promoters?${p}`); setPromoters(r.data); } catch (err) { devLog('Failed to load promoters:', err.message); }
  }, [filterCat, filterStore]);

  const fetchStores = useCallback(async () => {
    try { const r = await axios.get(`${API}/head/visit-stores`); setStores(r.data); } catch (err) { devLog('Failed to load stores:', err.message); }
  }, []);

  useEffect(() => { fetchPromoters(); fetchStores(); }, [fetchPromoters, fetchStores]);

  const filtered = promoters.filter(p =>
    p.name.toLowerCase().includes(search.toLowerCase()) || p.brand.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div>
      <div className="mb-4">
        <h2 className="text-2xl font-semibold">Promoter Master</h2>
        <p className="text-sm text-muted-foreground">{filtered.length} promoters in your area</p>
      </div>

      <div className="flex flex-wrap gap-3 mb-4">
        <div className="relative flex-1 max-w-xs">
          <Search className="absolute left-3 top-2.5 w-4 h-4 text-muted-foreground" />
          <Input placeholder="Search name or brand..." value={search} onChange={e => setSearch(e.target.value)} className="pl-9" />
        </div>
        <Select value={filterCat} onValueChange={setFilterCat}>
          <SelectTrigger className="w-[140px]"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">All Categories</SelectItem>
            {CATEGORIES.map(c => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
        </Select>
        <Select value={filterStore} onValueChange={setFilterStore}>
          <SelectTrigger className="w-[180px]"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">All Stores</SelectItem>
            {stores.map(s => <SelectItem key={s.storeId} value={s.storeId}>{s.name}</SelectItem>)}</SelectContent>
        </Select>
      </div>

      <Card>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b bg-muted/50">
                <th className="text-left py-2 px-3">Name</th>
                <th className="text-left py-2 px-3">Brand</th>
                <th className="text-left py-2 px-3">Category</th>
                <th className="text-left py-2 px-3">Store</th>
                <th className="text-left py-2 px-3">Off Day</th>
                <th className="text-left py-2 px-3">Mobile</th>
              </tr></thead>
              <tbody>
                {filtered.map(p => (
                  <tr key={p.id} className="border-b hover:bg-muted/30">
                    <td className="py-2 px-3 font-medium">{p.name}</td>
                    <td className="py-2 px-3">{p.brand}</td>
                    <td className="py-2 px-3"><span className={`px-2 py-0.5 text-xs rounded-full ${p.category === 'Mobile' ? 'bg-blue-100 text-blue-700' : p.category === 'Finance' ? 'bg-purple-100 text-purple-700' : 'bg-green-100 text-green-700'}`}>{p.category}</span></td>
                    <td className="py-2 px-3 text-xs">{p.storeName || p.storeId}</td>
                    <td className="py-2 px-3 text-xs">{p.weeklyOffDay}</td>
                    <td className="py-2 px-3 text-xs">{p.mobile || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {filtered.length === 0 && <div className="text-center py-8 text-muted-foreground"><UserCheck className="w-10 h-10 mx-auto mb-2 opacity-50" /><p>No promoters found</p></div>}
        </CardContent>
      </Card>
    </div>
  );
};

export default HeadPromoterMaster;
