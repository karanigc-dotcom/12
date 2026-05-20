import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Loader2, Building2, TrendingUp, Users, Calendar } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const formatINR = n => `₹${Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
const formatNum = n => Number(n || 0).toLocaleString('en-IN');

export default function StoreSalesMis() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));

  const fetchData = useCallback(async (m) => {
    setLoading(true);
    try {
      const r = await axios.get(`${API}/manager/store-sales?month=${m}`);
      setData(r.data);
    } catch {
      setData(null);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { fetchData(month); }, [fetchData, month]);

  if (loading) {
    return <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin" /></div>;
  }

  const totals = data?.totals || {};
  const categories = data?.byCategory || [];
  const promoters = data?.byPromoter || [];

  return (
    <div className="space-y-6" data-testid="store-sales-mis">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold flex items-center gap-2">
            <Building2 className="w-6 h-6" /> Store Performance
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            Live MIS for store {data?.storeId} · refreshed on every sales upload
          </p>
        </div>
        <input
          type="month"
          value={month}
          onChange={e => setMonth(e.target.value)}
          className="text-sm border rounded px-2 py-1"
          data-testid="store-sales-month"
        />
      </div>

      {/* Big-number cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <BigStat
          label="Today's Sale"
          value={formatINR(totals.daySalesValue)}
          subtext={`${formatNum(totals.dayQty || 0)} units`}
          icon={Calendar}
          color="bg-emerald-50 border-emerald-200 text-emerald-800"
        />
        <BigStat
          label="MTD Sale"
          value={formatINR(totals.mtdSalesValue)}
          subtext={`${formatNum(totals.mtdQty || 0)} units`}
          icon={TrendingUp}
          color="bg-blue-50 border-blue-200 text-blue-800"
        />
        <BigStat
          label="MTD Bills"
          value={formatNum(totals.mtdBillCount)}
          subtext="distinct invoices"
          icon={Calendar}
          color="bg-purple-50 border-purple-200 text-purple-800"
        />
        <BigStat
          label="Active Promoters"
          value={formatNum(promoters.length)}
          subtext="contributing this month"
          icon={Users}
          color="bg-amber-50 border-amber-200 text-amber-800"
        />
      </div>

      {/* Two-column: categories | promoters */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardContent className="p-6">
            <h3 className="text-lg font-semibold mb-3">Category breakdown</h3>
            {categories.length === 0 ? (
              <p className="text-sm text-muted-foreground italic">No data.</p>
            ) : (
              <div className="space-y-2" data-testid="store-categories">
                {categories.map(c => (
                  <div key={c.category} className="border rounded-md p-3 hover:bg-muted/30">
                    <div className="flex justify-between items-baseline">
                      <p className="font-medium text-sm">{c.category}</p>
                      <p className="text-base font-semibold">{formatINR(c.mtdSalesValue)}</p>
                    </div>
                    <div className="flex justify-between items-center text-xs text-muted-foreground mt-1">
                      <span>{formatNum(c.mtdQty)} units · {formatNum(c.mtdBillCount)} bills</span>
                      {c.daySalesValue > 0 && <span className="text-emerald-700 font-medium">Today: {formatINR(c.daySalesValue)}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6">
            <h3 className="text-lg font-semibold mb-3">Promoter contribution</h3>
            {promoters.length === 0 ? (
              <p className="text-sm text-muted-foreground italic">No promoter sales recorded this month.</p>
            ) : (
              <div className="overflow-x-auto" data-testid="store-promoters">
                <table className="w-full text-sm">
                  <thead className="bg-muted/30 text-xs">
                    <tr>
                      <th className="text-left py-2 px-3">Login</th>
                      <th className="text-left py-2 px-3">Name</th>
                      <th className="text-right py-2 px-3">Today</th>
                      <th className="text-right py-2 px-3">MTD</th>
                      <th className="text-right py-2 px-3">Units</th>
                    </tr>
                  </thead>
                  <tbody>
                    {promoters.map(p => (
                      <tr key={p.promoterLoginCode} className="border-t hover:bg-muted/20">
                        <td className="py-1.5 px-3 font-mono text-xs">{p.promoterLoginCode}</td>
                        <td className="py-1.5 px-3 text-xs">{p.salespersonName || '—'}</td>
                        <td className="py-1.5 px-3 text-right text-xs">{formatINR(p.daySalesValue)}</td>
                        <td className="py-1.5 px-3 text-right font-medium">{formatINR(p.mtdSalesValue)}</td>
                        <td className="py-1.5 px-3 text-right">{formatNum(p.mtdQty)}</td>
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
