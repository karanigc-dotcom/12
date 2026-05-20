import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Loader2, TrendingUp, Calendar } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const formatINR = n => `₹${Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
const formatNum = n => Number(n || 0).toLocaleString('en-IN');

const CATEGORY_COLORS = {
  'COOLING PRODUCTS': 'bg-cyan-50 border-cyan-200 text-cyan-800',
  'HOME APPLIANCES': 'bg-orange-50 border-orange-200 text-orange-800',
  'KITCHEN HOME APPLIANCES': 'bg-rose-50 border-rose-200 text-rose-800',
  'EXTENDED WARRANTY': 'bg-purple-50 border-purple-200 text-purple-800',
  'AUDIO & VIDEO': 'bg-indigo-50 border-indigo-200 text-indigo-800',
  'MOBILE & IT PRODUCTS': 'bg-blue-50 border-blue-200 text-blue-800',
  'SOLAR': 'bg-yellow-50 border-yellow-200 text-yellow-800',
};

export default function MyDailySales() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));

  const fetchData = useCallback(async (m) => {
    setLoading(true);
    try {
      const r = await axios.get(`${API}/promoter/my-sales?month=${m}`);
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

  return (
    <div className="space-y-6" data-testid="my-daily-sales">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold flex items-center gap-2">
            <TrendingUp className="w-6 h-6" /> My Sales
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            Your sales today and month-to-date · refreshed daily from store data
          </p>
        </div>
        <input
          type="month"
          value={month}
          onChange={e => setMonth(e.target.value)}
          className="text-sm border rounded px-2 py-1"
          data-testid="my-sales-month"
        />
      </div>

      {/* Big-number cards: Today vs MTD */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <BigStat
          label="Today"
          value={formatINR(totals.daySalesValue)}
          subtext={`${formatNum(totals.dayQty || 0)} units`}
          icon={Calendar}
          color="bg-emerald-50 border-emerald-200 text-emerald-800"
        />
        <BigStat
          label="Month-to-Date"
          value={formatINR(totals.mtdSalesValue)}
          subtext={`${formatNum(totals.mtdQty || 0)} units`}
          icon={TrendingUp}
          color="bg-blue-50 border-blue-200 text-blue-800"
        />
        <BigStat
          label="Bills (MTD)"
          value={formatNum(totals.mtdBillCount)}
          subtext="distinct invoices"
          color="bg-purple-50 border-purple-200 text-purple-800"
        />
        <BigStat
          label="Categories"
          value={formatNum(categories.length)}
          subtext="active this month"
          color="bg-amber-50 border-amber-200 text-amber-800"
        />
      </div>

      {/* Category breakdown */}
      <Card>
        <CardContent className="p-6">
          <h3 className="text-lg font-semibold mb-3">Category breakdown ({month})</h3>
          {categories.length === 0 ? (
            <p className="text-sm text-muted-foreground italic" data-testid="my-sales-empty">
              No sales recorded for this month yet.
            </p>
          ) : (
            <div className="space-y-2" data-testid="my-sales-categories">
              {categories.map(c => (
                <div
                  key={c.category}
                  className={`border rounded-md p-3 ${CATEGORY_COLORS[c.category] || 'bg-gray-50 border-gray-200'}`}
                >
                  <div className="flex flex-wrap justify-between items-baseline gap-2">
                    <div>
                      <p className="font-medium text-sm">{c.category}</p>
                      <p className="text-xs opacity-80 mt-0.5">
                        {formatNum(c.mtdQty)} units · {formatNum(c.mtdBillCount)} bills
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-xl font-semibold">{formatINR(c.mtdSalesValue)}</p>
                      {c.daySalesValue > 0 && (
                        <p className="text-xs opacity-80 mt-0.5">Today: {formatINR(c.daySalesValue)}</p>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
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
