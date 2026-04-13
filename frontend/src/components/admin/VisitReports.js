import { useState, useEffect, useCallback, useMemo } from 'react';
import axios from 'axios';
import { format, subDays, startOfDay } from 'date-fns';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Calendar } from '@/components/ui/calendar';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { MapPin, Calendar as CalendarIcon, RefreshCw, Star, Eye, Store, Clock, AlertTriangle } from 'lucide-react';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const HEAD_LABELS = { head: 'Retail Head', head_mobile: 'RH Mobile', head_marketing: 'Marketing Head', head_accounts: 'Accounts Head' };

const VisitReports = ({ apiPrefix = '/api/admin' }) => {
  const base = `${BACKEND_URL}${apiPrefix}`;
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [dateFrom, setDateFrom] = useState(subDays(new Date(), 30));
  const [dateTo, setDateTo] = useState(new Date());
  const [headFilter, setHeadFilter] = useState('all');
  const [headTypeFilter, setHeadTypeFilter] = useState('all');
  const [heads, setHeads] = useState([]);
  const [selectedVisit, setSelectedVisit] = useState(null);
  const [visitDetail, setVisitDetail] = useState(null);

  useEffect(() => { fetchHeads(); }, []);
  useEffect(() => { fetchReport(); }, [dateFrom, dateTo, headFilter, headTypeFilter]);

  const fetchHeads = async () => {
    try {
      const res = await axios.get(`${base}/users`);
      setHeads(Array.isArray(res.data) ? res.data.filter(u => ['head', 'head_mobile', 'head_marketing', 'head_accounts'].includes(u.role)) : res.data);
    } catch (err) { devLog('Failed to load heads:', err.message); }
  };

  const fetchReport = useCallback(async () => {
    setLoading(true);
    try {
      const p = new URLSearchParams();
      p.append('date_from', format(dateFrom, 'yyyy-MM-dd'));
      p.append('date_to', format(dateTo, 'yyyy-MM-dd'));
      if (headFilter !== 'all') p.append('retail_head_id', headFilter);
      if (headTypeFilter !== 'all') p.append('head_type', headTypeFilter);
      const res = await axios.get(`${base}/visit-reports?${p}`);
      setReport(res.data);
    } catch (err) { devLog('Failed to load report:', err.message); }
    finally { setLoading(false); }
  }, [base, dateFrom, dateTo, headFilter, headTypeFilter]);

  const openDetail = async (visit) => {
    setSelectedVisit(visit);
    try { const res = await axios.get(`${base}/visit-detail/${visit.id}`); setVisitDetail(res.data); }
    catch (err) { devLog('Failed to load visit detail:', err.message); }
  };

  const today = startOfDay(new Date());
  const stats = report?.stats || {};

  const monthColumns = useMemo(() => {
    if (!report?.frequency?.length) return [];
    return [...new Set(report.frequency.flatMap(f => Object.keys(f.months)))].sort();
  }, [report]);

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div><h2 className="text-2xl font-semibold">Store Visit Reports</h2>
          <p className="text-sm text-muted-foreground">Visit analytics, frequency, and time tracking</p></div>
        <Button variant="outline" onClick={fetchReport}><RefreshCw className="w-4 h-4 mr-2" />Refresh</Button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <Popover>
          <PopoverTrigger asChild><Button variant="outline" size="sm" className="w-[140px] justify-start">
            <CalendarIcon className="mr-2 h-4 w-4" />{format(dateFrom, 'MMM dd')}</Button></PopoverTrigger>
          <PopoverContent className="w-auto p-0" align="start">
            <Calendar mode="single" selected={dateFrom} onSelect={d => d && setDateFrom(d)} disabled={d => d > dateTo || d > today} /></PopoverContent>
        </Popover>
        <span className="text-sm text-muted-foreground">to</span>
        <Popover>
          <PopoverTrigger asChild><Button variant="outline" size="sm" className="w-[140px] justify-start">
            <CalendarIcon className="mr-2 h-4 w-4" />{format(dateTo, 'MMM dd')}</Button></PopoverTrigger>
          <PopoverContent className="w-auto p-0" align="start">
            <Calendar mode="single" selected={dateTo} onSelect={d => d && setDateTo(d)} disabled={d => d < dateFrom || d > today} /></PopoverContent>
        </Popover>
        <Select value={headTypeFilter} onValueChange={(v) => { setHeadTypeFilter(v); setHeadFilter('all'); }}>
          <SelectTrigger className="w-[160px]"><SelectValue placeholder="All Head Types" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Head Types</SelectItem>
            {Object.entries(HEAD_LABELS).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={headFilter} onValueChange={setHeadFilter}>
          <SelectTrigger className="w-[200px]"><SelectValue placeholder="All Heads" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Heads</SelectItem>
            {heads.filter(h => headTypeFilter === 'all' || h.role === headTypeFilter).map(h => (
              <SelectItem key={h.id} value={h.id}>{h.name || h.email} <span className="text-muted-foreground">({HEAD_LABELS[h.role] || h.role})</span></SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
        <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Total Visits</p>
          <p className="text-2xl font-bold">{stats.totalVisits || 0}</p></CardContent></Card>
        <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Stores Visited</p>
          <p className="text-2xl font-bold text-green-600">{stats.uniqueStoresVisited || 0}<span className="text-sm text-muted-foreground">/{stats.totalStores || 0}</span></p></CardContent></Card>
        <Card className={stats.notVisitedCount > 0 ? 'border-red-200 bg-red-50/50' : ''}>
          <CardContent className="pt-4"><p className="text-xs text-red-600">Not Visited</p>
            <p className="text-2xl font-bold text-red-600">{stats.notVisitedCount || 0}</p></CardContent></Card>
        <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Avg Rating</p>
          <p className="text-2xl font-bold text-primary">{stats.avgRating || '-'}/10</p></CardContent></Card>
        <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Avg Time</p>
          <p className="text-2xl font-bold">{stats.avgTimeSpentMinutes || 0}<span className="text-sm"> min</span></p></CardContent></Card>
        <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Total Time</p>
          <p className="text-2xl font-bold">{Math.round((stats.totalTimeMinutes || 0) / 60)}<span className="text-sm"> hrs</span></p></CardContent></Card>
        <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Visit Coverage</p>
          <p className="text-2xl font-bold">{stats.totalStores ? Math.round((stats.uniqueStoresVisited / stats.totalStores) * 100) : 0}%</p></CardContent></Card>
      </div>

      {/* Not Visited Stores */}
      {report?.notVisited?.length > 0 && (
        <Card className="border-red-200">
          <CardHeader><CardTitle className="text-base flex items-center gap-2 text-red-700"><AlertTriangle className="w-4 h-4" />
            Stores Not Visited ({report.notVisited.length})</CardTitle></CardHeader>
          <CardContent>
            <div className="flex flex-wrap gap-2">
              {report.notVisited.map(s => (
                <span key={s.storeId} className="px-3 py-1 text-xs rounded-full bg-red-100 text-red-700">{s.storeName || s.storeId}</span>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Store-wise Analytics */}
      {report?.storeAnalytics?.length > 0 && (
        <Card>
          <CardHeader><CardTitle className="text-base">Store-wise Analytics</CardTitle></CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b bg-muted/50">
                  <th className="text-left py-2 px-3">Store</th><th className="text-center py-2 px-3">Visits</th>
                  <th className="text-center py-2 px-3">Avg Rating</th><th className="text-center py-2 px-3">Avg Time</th>
                  <th className="text-center py-2 px-3">Total Time</th><th className="text-left py-2 px-3">Last Visited</th>
                </tr></thead>
                <tbody>
                  {report.storeAnalytics.map(s => (
                    <tr key={s.storeId} className="border-b hover:bg-muted/30">
                      <td className="py-2 px-3 font-medium">{s.storeName}</td>
                      <td className="text-center py-2 px-3 font-bold">{s.totalVisits}</td>
                      <td className="text-center py-2 px-3"><span className={`font-bold ${s.avgRating >= 7 ? 'text-green-600' : s.avgRating >= 4 ? 'text-yellow-600' : 'text-red-600'}`}>{s.avgRating}/10</span></td>
                      <td className="text-center py-2 px-3">{s.avgTimeMinutes} min</td>
                      <td className="text-center py-2 px-3">{Math.round(s.totalTimeMinutes)} min</td>
                      <td className="py-2 px-3 text-xs">{s.lastVisited}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Monthly Frequency */}
      {report?.frequency?.length > 0 && (
        <Card>
          <CardHeader><CardTitle className="text-base">Monthly Visit Frequency</CardTitle></CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b bg-muted/50">
                  <th className="text-left py-2 px-3">Head</th><th className="text-left py-2 px-3">Type</th><th className="text-left py-2 px-3">Store</th>
                  {monthColumns.map(m => (
                    <th key={m} className="text-center py-2 px-3">{m}</th>
                  ))}
                </tr></thead>
                <tbody>
                  {report.frequency.map((f, i) => (
                    <tr key={`${f.retailHeadEmail}-${f.storeName}-${i}`} className="border-b">
                      <td className="py-2 px-3 text-xs">{f.retailHeadEmail}</td>
                      <td className="py-2 px-3 text-xs">{HEAD_LABELS[f.retailHeadRole] || f.retailHeadRole}</td>
                      <td className="py-2 px-3 text-xs font-medium">{f.storeName}</td>
                      {monthColumns.map(m => (
                        <td key={m} className="text-center py-2 px-3 font-bold">{f.months[m] || '-'}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Recent Visits */}
      <Card>
        <CardHeader><CardTitle className="text-base">Recent Visits</CardTitle></CardHeader>
        <CardContent>
          {loading ? <div className="text-center py-8 text-muted-foreground">Loading...</div> :
          !report?.visits?.length ? <div className="text-center py-8 text-muted-foreground"><MapPin className="w-12 h-12 mx-auto mb-3 opacity-50" /><p>No visits found</p></div> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b bg-muted/50">
                  <th className="text-left py-2 px-3">Date</th><th className="text-left py-2 px-3">Head</th>
                  <th className="text-left py-2 px-3">Store</th><th className="text-center py-2 px-3">Rating</th>
                  <th className="text-center py-2 px-3">Time Spent</th><th className="text-center py-2 px-3">Action</th>
                </tr></thead>
                <tbody>
                  {report.visits.map(v => (
                    <tr key={v.id} className="border-b hover:bg-muted/30 cursor-pointer" onClick={() => openDetail(v)}>
                      <td className="py-2 px-3">{v.date}</td>
                      <td className="py-2 px-3 text-xs">{v.retailHeadEmail}<br/><span className="text-muted-foreground">{HEAD_LABELS[v.retailHeadRole] || ''}</span></td>
                      <td className="py-2 px-3 font-medium">{v.storeName}</td>
                      <td className="text-center py-2 px-3"><span className={`font-bold ${v.averageRating >= 7 ? 'text-green-600' : v.averageRating >= 4 ? 'text-yellow-600' : 'text-red-600'}`}>{v.averageRating || '-'}/10</span></td>
                      <td className="text-center py-2 px-3">{v.timeSpentMinutes ? `${Math.round(v.timeSpentMinutes)} min` : '-'}</td>
                      <td className="text-center py-2 px-3"><Button size="sm" variant="outline"><Eye className="w-3 h-3 mr-1" />View</Button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Visit Detail Dialog */}
      <Dialog open={!!selectedVisit} onOpenChange={() => { setSelectedVisit(null); setVisitDetail(null); }}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{visitDetail?.storeName} — Visit Report</DialogTitle>
            <DialogDescription>{visitDetail?.date} by {visitDetail?.retailHeadEmail} ({HEAD_LABELS[visitDetail?.retailHeadRole] || ''})</DialogDescription>
          </DialogHeader>
          {visitDetail && (
            <div className="space-y-4">
              {visitDetail.storefrontPhoto && (
                <div><Label className="text-xs text-muted-foreground">Storefront Photo</Label>
                  <img src={visitDetail.storefrontPhoto} alt="Storefront" className="w-full max-h-48 object-contain rounded-lg border mt-1" /></div>
              )}
              <div className="grid grid-cols-3 gap-3 text-center">
                <div className="p-2 bg-muted rounded"><p className="text-xs text-muted-foreground">Rating</p>
                  <p className="text-lg font-bold text-primary">{visitDetail.averageRating}/10</p></div>
                <div className="p-2 bg-muted rounded"><p className="text-xs text-muted-foreground">Time Spent</p>
                  <p className="text-lg font-bold">{visitDetail.timeSpentMinutes ? `${Math.round(visitDetail.timeSpentMinutes)} min` : '-'}</p></div>
                <div className="p-2 bg-muted rounded"><p className="text-xs text-muted-foreground">Status</p>
                  <p className="text-lg font-bold text-green-600">{visitDetail.status}</p></div>
              </div>
              <div className="space-y-3">
                {visitDetail.ratings?.map((r, i) => (
                  <Card key={r.checklistTitle || `rating-${i}`}><CardContent className="py-3">
                    <div className="flex justify-between items-start">
                      <div className="flex-1"><span className="font-medium">{r.checklistTitle}</span>
                        {r.comment && <p className="text-xs text-muted-foreground mt-1">{r.comment}</p>}
                        {r.photo && <img src={r.photo} alt="" className="h-16 mt-2 rounded border object-contain" />}</div>
                      <span className={`text-xl font-bold ${r.rating >= 7 ? 'text-green-600' : r.rating >= 4 ? 'text-yellow-600' : 'text-red-600'}`}>{r.rating}/10</span>
                    </div>
                  </CardContent></Card>
                ))}
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default VisitReports;
