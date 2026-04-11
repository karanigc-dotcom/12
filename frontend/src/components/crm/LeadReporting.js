import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { BarChart3, TrendingUp, Target, XCircle } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const LeadReporting = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchReport = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/leads/report/summary`);
      setData(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchReport(); }, [fetchReport]);

  if (loading) return <div className="text-center py-12 text-muted-foreground">Loading reports...</div>;
  if (!data) return <div className="text-center py-12 text-red-500">Failed to load reports</div>;

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-bold">Lead Reports</h2>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Card className="bg-blue-50 border-none">
          <CardContent className="p-4 text-center">
            <BarChart3 className="w-5 h-5 mx-auto mb-1 text-blue-600" />
            <div className="text-2xl font-bold text-blue-600">{data.totalLeads}</div>
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Total Leads</div>
          </CardContent>
        </Card>
        <Card className="bg-green-50 border-none">
          <CardContent className="p-4 text-center">
            <Target className="w-5 h-5 mx-auto mb-1 text-green-600" />
            <div className="text-2xl font-bold text-green-600">{data.closedWon}</div>
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Closed Won</div>
          </CardContent>
        </Card>
        <Card className="bg-red-50 border-none">
          <CardContent className="p-4 text-center">
            <XCircle className="w-5 h-5 mx-auto mb-1 text-red-500" />
            <div className="text-2xl font-bold text-red-500">{data.closedLost}</div>
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Closed Lost</div>
          </CardContent>
        </Card>
        <Card className="bg-indigo-50 border-none">
          <CardContent className="p-4 text-center">
            <TrendingUp className="w-5 h-5 mx-auto mb-1 text-indigo-600" />
            <div className="text-2xl font-bold text-indigo-600">{data.conversionRate}%</div>
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground">Conversion</div>
          </CardContent>
        </Card>
      </div>

      {/* Store-wise Conversion */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-medium">Store-wise Conversion</CardTitle>
        </CardHeader>
        <CardContent>
          {data.storeReport?.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left py-2 px-3 font-medium">Store</th>
                    <th className="text-center py-2 px-3 font-medium">Total</th>
                    <th className="text-center py-2 px-3 font-medium">Won</th>
                    <th className="text-center py-2 px-3 font-medium">Conversion %</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data.storeReport.map((s) => (
                    <tr key={s.storeId}>
                      <td className="py-2 px-3">{s.storeName}</td>
                      <td className="py-2 px-3 text-center">{s.totalLeads}</td>
                      <td className="py-2 px-3 text-center text-green-600 font-medium">{s.closedWon}</td>
                      <td className="py-2 px-3 text-center">
                        <div className="flex items-center justify-center gap-2">
                          <div className="w-16 bg-gray-200 rounded-full h-2">
                            <div className="bg-green-500 h-2 rounded-full" style={{ width: `${Math.min(s.conversionRate, 100)}%` }} />
                          </div>
                          <span className="text-xs font-medium">{s.conversionRate}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground text-center py-4">No store data yet</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default LeadReporting;
