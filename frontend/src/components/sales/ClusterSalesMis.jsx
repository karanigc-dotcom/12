import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Loader2, MapPin, TrendingUp, Calendar, Building2 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const formatINR = n => `₹${Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
const formatNum = n => Number(n || 0).toLocaleString('en-IN');

// Reusable component — `apiPath` lets the same UI back both `/head/cluster-sales`
// (head dashboard) and `/admin/all-sales` (admin dashboard).
export default function ClusterSalesMis({
  apiPath = '/head/cluster-sales',
  title = 'Cluster Performance',
  subtitle = 'All your assigned stores · refreshed daily',
  showAdminFilters = false,
}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [filterStore, setFilterStore] = useState('');
  const [filterBrand, setFilterBrand] = useState('');

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ month });
      if (showAdminFilters && filterStore) params.set('storeId', filterStore);
      if (showAdminFilters && filterBrand) params.set('brand', filterBrand);
      const r = await axios.get(`${API}${apiPath}?${params}`);
      setData(r.data);
    } catch {
      setData(null);
    } finally { setLoading(false); }
  }, [apiPath, month, filterStore, filterBrand, showAdminFilters]);

  useEffect(() => { fetchData(); }, [fetchData]);

  if (loading) {
    return <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin" /></div>;
  }

  const totals = data?.totals || {};
  const categories = data?.byCategory || [];
  const stores = data?.byStore || [];

  return (
    <div className="space-y-6" data-testid="cluster-sales-mis">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h2 className="text-2xl font-semibold flex items-center gap-2">
            <MapPin className="w-6 h-6" /> {title}
          </h2>
          <p className="text-sm text-muted-foreground mt-1">{subtitle}</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {showAdminFilters && (
            <>
              <input
                type="text"
                value={filterStore}
                onChange={e => setFilterStore(e.target.value)}
                placeholder="Store ID"
                className="text-sm border rounded px-2 py-1 w-24"
                data-testid="cluster-filter-store"
              />
              <input
                type="text"
                value={filterBrand}
                onChange={e => setFilterBrand(e.target.value)}
                placeholder="Brand"
                className="text-sm border rounded px-2 py-1 w-28"
                data-testid="cluster-filter-brand"
              />
            </>
          )}
          <input
            type="month"
            value={month}
            onChange={e => setMonth(e.target.value)}
            className="text-sm border rounded px-2 py-1"
            data-testid="cluster-month"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <BigStat label="Today" value={formatINR(totals.daySalesValue)}
                 subtext={`${formatNum(totals.dayQty)} units`} icon={Calendar}
                 color="bg-emerald-50 border-emerald-200 text-emerald-800" />
        <BigStat label="MTD" value={formatINR(totals.mtdSalesValue)}
                 subtext={`${formatNum(totals.mtdQty)} units`} icon={TrendingUp}
                 color="bg-blue-50 border-blue-200 text-blue-800" />
        <BigStat label="MTD Bills" value={formatNum(totals.mtdBillCount)}
                 subtext="distinct invoices" icon={Calendar}
                 color="bg-purple-50 border-purple-200 text-purple-800" />
        <BigStat label="Stores" value={formatNum(stores.length)}
                 subtext="active this month" icon={Building2}
                 color="bg-amber-50 border-amber-200 text-amber-800" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardContent className="p-6">
            <h3 className="text-lg font-semibold mb-3">Category breakdown</h3>
            {categories.length === 0 ? (
              <p className="text-sm text-muted-foreground italic">No data.</p>
            ) : (
              <div className="space-y-2" data-testid="cluster-categories">
                {categories.map(c => (
                  <div key={c.category} className="border rounded-md p-3 hover:bg-muted/30">
                    <div className="flex justify-between items-baseline">
                      <p className="font-medium text-sm">{c.category}</p>
                      <p className="text-base font-semibold">{formatINR(c.mtdSalesValue)}</p>
                    </div>
                    <p className="text-xs text-muted-foreground mt-1">
                      {formatNum(c.mtdQty)} units · {formatNum(c.mtdBillCount)} bills
                    </p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6">
            <h3 className="text-lg font-semibold mb-3">Store ranking</h3>
            {stores.length === 0 ? (
              <p className="text-sm text-muted-foreground italic">No store sales this month.</p>
            ) : (
              <div className="overflow-x-auto" data-testid="cluster-stores">
                <table className="w-full text-sm">
                  <thead className="bg-muted/30 text-xs">
                    <tr>
                      <th className="text-left py-2 px-3">Store</th>
                      <th className="text-right py-2 px-3">Today</th>
                      <th className="text-right py-2 px-3">MTD</th>
                      <th className="text-right py-2 px-3">Units</th>
                    </tr>
                  </thead>
                  <tbody>
                    {stores.map(s => (
                      <tr key={s.storeId} className="border-t hover:bg-muted/20">
                        <td className="py-1.5 px-3">
                          <span className="font-medium text-xs">{s.storeId}</span>
                          <span className="text-xs text-muted-foreground ml-2">{s.storeName}</span>
                        </td>
                        <td className="py-1.5 px-3 text-right text-xs">{formatINR(s.daySalesValue)}</td>
                        <td className="py-1.5 px-3 text-right font-medium">{formatINR(s.mtdSalesValue)}</td>
                        <td className="py-1.5 px-3 text-right">{formatNum(s.mtdQty)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function BigStat({ label, value, subtext, icon: Icon, color }) {
  return (
    <div className={`border rounded-md p-4 ${color}`}>
      <div className="flex items-center justify-between mb-2">
        <p className="text-xs font-medium uppercase tracking-wide opacity-80">{label}</p>
        {Icon && <Icon className="w-4 h-4 opacity-70" />}
      </div>
      <p className="text-2xl font-semibold">{value}</p>
      {subtext && <p className="text-xs opacity-70 mt-1">{subtext}</p>}
    </div>
  );
}
