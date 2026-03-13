import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { UserCheck, UserX, AlertTriangle, RefreshCw, ShieldCheck, Filter } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const PromoterDashboard = ({ apiPrefix = '/api/admin' }) => {
  const base = `${process.env.REACT_APP_BACKEND_URL}${apiPrefix}`;
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [brandFilter, setBrandFilter] = useState('all');
  const [activeDetail, setActiveDetail] = useState(null); // which stat card is expanded

  useEffect(() => { fetch(); }, [brandFilter]);

  const fetch = async () => {
    setLoading(true);
    try {
      const params = brandFilter !== 'all' ? `?brand=${brandFilter}` : '';
      const r = await axios.get(`${base}/promoter-dashboard${params}`);
      setData(r.data);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  };

  if (loading) return <div className="text-center py-8 text-muted-foreground">Loading dashboard...</div>;
  if (!data) return null;

  const statCards = [
    { key: 'total', label: 'Total Promoters', value: data.totalPromoters, color: '', detail: null },
    { key: 'present', label: 'Present Today', value: `${data.presentToday} (${data.presentPercent}%)`, color: 'text-green-600 border-green-200 bg-green-50/50', detail: 'brand' },
    { key: 'absent', label: 'Absent Today', value: `${data.absentToday} (${data.absentPercent}%)`, color: 'text-red-600 border-red-200 bg-red-50/50', detail: 'gaps' },
    { key: 'weekoff', label: 'Week Off', value: data.weekOffToday, color: '', detail: null },
    { key: 'frequent', label: 'Absent 3+ (30d)', value: data.frequentAbsent?.length || 0, color: data.frequentAbsent?.length > 0 ? 'text-yellow-600 border-yellow-200 bg-yellow-50/50' : '', detail: 'frequent' },
    { key: 'pending', label: 'Verification Pending', value: data.pendingVerification, color: data.pendingVerification > 0 ? 'text-blue-600 border-blue-200 bg-blue-50/50' : '', detail: 'verification' },
    { key: 'gaps', label: 'Store Gaps', value: data.storeGaps?.length || 0, color: '', detail: 'gaps' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-semibold">Promoter Dashboard</h2>
        <div className="flex gap-2 items-center">
          <Select value={brandFilter} onValueChange={setBrandFilter}>
            <SelectTrigger className="w-[180px]"><SelectValue placeholder="All Brands" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Brands</SelectItem>
              {(data?.brands || []).map(b => <SelectItem key={b} value={b}>{b}</SelectItem>)}
            </SelectContent>
          </Select>
          <Button variant="outline" onClick={fetch}><RefreshCw className="w-4 h-4 mr-2" />Refresh</Button>
        </div>
      </div>

      {/* Clickable Stat Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
        {statCards.map(c => (
          <Card key={c.key}
            className={`${c.color} ${c.detail ? 'cursor-pointer hover:ring-2 hover:ring-primary/30 transition-all' : ''} ${activeDetail === c.key ? 'ring-2 ring-primary' : ''}`}
            onClick={() => c.detail && setActiveDetail(activeDetail === c.key ? null : c.key)}
            data-testid={`stat-${c.key}`}>
            <CardContent className="pt-4">
              <p className="text-xs text-muted-foreground">{c.label}</p>
              <p className={`text-2xl font-bold ${c.color.includes('text-') ? '' : ''}`}>{c.value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Detail Panels — shown based on which card is clicked */}

      {activeDetail === 'brand' && data.brandStats?.length > 0 && (
        <Card>
          <CardHeader><CardTitle className="text-base">Brand-wise Attendance Today</CardTitle></CardHeader>
          <CardContent>
            <table className="w-full text-sm">
              <thead><tr className="border-b bg-muted/50">
                <th className="text-left py-2 px-3">Brand</th><th className="text-center py-2 px-3">Total</th>
                <th className="text-center py-2 px-3">Present</th><th className="text-center py-2 px-3">%</th>
              </tr></thead>
              <tbody>
                {data.brandStats.sort((a, b) => a.percentage - b.percentage).map(b => (
                  <tr key={b.brand} className="border-b">
                    <td className="py-2 px-3 font-medium">{b.brand}</td>
                    <td className="text-center py-2 px-3">{b.total}</td>
                    <td className="text-center py-2 px-3 text-green-600 font-bold">{b.present}</td>
                    <td className="text-center py-2 px-3"><span className={`font-bold ${b.percentage >= 80 ? 'text-green-600' : b.percentage >= 50 ? 'text-yellow-600' : 'text-red-600'}`}>{b.percentage}%</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {activeDetail === 'gaps' && data.storeGaps?.length > 0 && (
        <Card className="border-red-200">
          <CardHeader><CardTitle className="text-base text-red-700 flex items-center gap-2"><AlertTriangle className="w-4 h-4" />Store-wise Promoter Gaps</CardTitle></CardHeader>
          <CardContent>
            <div className="space-y-2">
              {data.storeGaps.map(g => (
                <div key={g.storeId} className="flex items-center justify-between p-2 bg-red-50 rounded">
                  <div><span className="font-medium">{g.storeName}</span><span className="text-xs text-muted-foreground ml-2">({g.absentCount} absent)</span></div>
                  <div className="text-xs text-red-600">{g.absent.join(', ')}</div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {activeDetail === 'frequent' && data.frequentAbsent?.length > 0 && (
        <Card className="border-yellow-200">
          <CardHeader><CardTitle className="text-base text-yellow-700 flex items-center gap-2"><UserX className="w-4 h-4" />Promoters Absent 3+ Times (Last 30 Days)</CardTitle></CardHeader>
          <CardContent>
            <table className="w-full text-sm">
              <thead><tr className="border-b bg-muted/50">
                <th className="text-left py-2 px-3">Name</th><th className="text-left py-2 px-3">Brand</th>
                <th className="text-left py-2 px-3">Store</th><th className="text-center py-2 px-3">Absent Days</th>
              </tr></thead>
              <tbody>
                {data.frequentAbsent.map(p => (
                  <tr key={p.promoterId} className="border-b">
                    <td className="py-2 px-3 font-medium">{p.promoterName}</td>
                    <td className="py-2 px-3">{p.brand}</td>
                    <td className="py-2 px-3 text-xs">{p.storeName}</td>
                    <td className="text-center py-2 px-3 font-bold text-red-600">{p.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {activeDetail === 'verification' && (
        <Card className="border-blue-200">
          <CardHeader><CardTitle className="text-base text-blue-700 flex items-center gap-2"><ShieldCheck className="w-4 h-4" />Verification Pending</CardTitle></CardHeader>
          <CardContent>
            <p className="text-sm text-muted-foreground">{data.pendingVerification} promoters marked present today but not yet verified by a retail head during store visit.</p>
          </CardContent>
        </Card>
      )}

      {/* Always show brand stats if no detail is active */}
      {!activeDetail && data.brandStats?.length > 0 && (
        <Card>
          <CardHeader><CardTitle className="text-base">Brand-wise Attendance Today</CardTitle></CardHeader>
          <CardContent>
            <table className="w-full text-sm">
              <thead><tr className="border-b bg-muted/50">
                <th className="text-left py-2 px-3">Brand</th><th className="text-center py-2 px-3">Total</th>
                <th className="text-center py-2 px-3">Present</th><th className="text-center py-2 px-3">%</th>
              </tr></thead>
              <tbody>
                {data.brandStats.sort((a, b) => a.percentage - b.percentage).map(b => (
                  <tr key={b.brand} className="border-b">
                    <td className="py-2 px-3 font-medium">{b.brand}</td>
                    <td className="text-center py-2 px-3">{b.total}</td>
                    <td className="text-center py-2 px-3 text-green-600 font-bold">{b.present}</td>
                    <td className="text-center py-2 px-3"><span className={`font-bold ${b.percentage >= 80 ? 'text-green-600' : b.percentage >= 50 ? 'text-yellow-600' : 'text-red-600'}`}>{b.percentage}%</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
};

export default PromoterDashboard;
