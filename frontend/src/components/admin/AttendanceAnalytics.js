import { useState, useEffect, useCallback, useMemo } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Badge } from '@/components/ui/badge';
import {
  UserCheck, UserX, AlertTriangle, RefreshCw, Search,
  Download, Calendar, TrendingUp, Store, Users, ChevronLeft,
  ChevronRight, ArrowUpDown
} from 'lucide-react';
import {
  LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell
} from 'recharts';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const pctColor = (p) => p >= 80 ? 'text-green-600' : p >= 50 ? 'text-yellow-600' : 'text-red-600';
const pctBg = (p) => p >= 80 ? '#10B981' : p >= 50 ? '#F59E0B' : '#EF4444';
const BAR_RADIUS = [3, 3, 0, 0];
const CHART_MARGIN = { top: 5, right: 10, left: -20, bottom: 5 };
const CHART_MARGIN_STORE = { top: 5, right: 30, left: 10, bottom: 5 };
const TICK_SM = { fontSize: 10 };
const TICK_XS = { fontSize: 9 };
const TOOLTIP_STYLE = { fontSize: 12 };

const DATE_PRESETS = [
  { label: 'Today', getValue: () => { const d = new Date(); const s = d.toISOString().split('T')[0]; return [s, s]; } },
  { label: 'Yesterday', getValue: () => { const d = new Date(); d.setDate(d.getDate() - 1); const s = d.toISOString().split('T')[0]; return [s, s]; } },
  { label: 'Last 7 Days', getValue: () => { const e = new Date(); const s = new Date(); s.setDate(s.getDate() - 6); return [s.toISOString().split('T')[0], e.toISOString().split('T')[0]]; } },
  { label: 'Last 30 Days', getValue: () => { const e = new Date(); const s = new Date(); s.setDate(s.getDate() - 29); return [s.toISOString().split('T')[0], e.toISOString().split('T')[0]]; } },
];

/* ─── Date + Filter Bar ─── */
const FilterBar = ({ dateFrom, dateTo, setDateFrom, setDateTo, brand, setBrand, storeId, setStoreId, brands, stores, onRefresh, apiPrefix, brandFilter }) => (
  <div className="flex flex-wrap gap-2 items-end" data-testid="attendance-filters">
    <div className="flex gap-1">
      {DATE_PRESETS.map(p => (
        <Button key={p.label} variant="outline" size="sm" className="text-xs h-8 px-2"
          onClick={() => { const [f, t] = p.getValue(); setDateFrom(f); setDateTo(t); }}
          data-testid={`preset-${p.label.toLowerCase().replace(' ', '-')}`}>
          {p.label}
        </Button>
      ))}
    </div>
    <Input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)} className="w-[130px] h-8 text-xs" data-testid="filter-date-from" />
    <Input type="date" value={dateTo} onChange={e => setDateTo(e.target.value)} className="w-[130px] h-8 text-xs" data-testid="filter-date-to" />
    <Select value={brand} onValueChange={setBrand}>
      <SelectTrigger className="w-[150px] h-8 text-xs" data-testid="filter-brand"><SelectValue placeholder="All Brands" /></SelectTrigger>
      <SelectContent><SelectItem value="all">All Brands</SelectItem>
        {brands.map(b => <SelectItem key={b} value={b}>{b}</SelectItem>)}</SelectContent>
    </Select>
    <Select value={storeId} onValueChange={setStoreId}>
      <SelectTrigger className="w-[150px] h-8 text-xs" data-testid="filter-store"><SelectValue placeholder="All Stores" /></SelectTrigger>
      <SelectContent><SelectItem value="all">All Stores</SelectItem>
        {stores.map(s => <SelectItem key={s.storeId} value={s.storeId}>{s.storeId}</SelectItem>)}</SelectContent>
    </Select>
    <Button variant="outline" size="sm" className="h-8" onClick={onRefresh} data-testid="refresh-btn"><RefreshCw className="w-3.5 h-3.5 mr-1" />Refresh</Button>
    <PdfDownloadButton
      endpoint={`${(apiPrefix || '/api/admin').replace('/api', '')}/export-attendance-pdf${brandFilter !== 'all' ? `?brand=${brandFilter}` : ''}`}
      filename={`Attendance_${dateFrom}_to_${dateTo}.pdf`} label="PDF" testId="attendance-pdf-btn" />
    <a href={`${API}${(apiPrefix || '/api/admin').replace('/api', '')}/attendance-export-excel?date_from=${dateFrom}&date_to=${dateTo}${brand !== 'all' ? `&brand=${brand}` : ''}${storeId !== 'all' ? `&store_id=${storeId}` : ''}`}
       target="_blank" rel="noreferrer">
      <Button variant="outline" size="sm" className="h-8" data-testid="export-excel-btn"><Download className="w-3.5 h-3.5 mr-1" />Excel</Button>
    </a>
  </div>
);

/* ─── Summary Cards ─── */
const SummaryCards = ({ data, todayData, onCardClick, activeTab }) => {
  const cards = [
    { key: 'total', label: 'Total Promoters', value: todayData?.totalPromoters || data?.totalPromoters || 0, icon: Users, color: '' },
    { key: 'present', label: 'Present', value: todayData ? `${todayData.presentToday} (${todayData.presentPercent}%)` : `${data?.totalPresent || 0}`, icon: UserCheck, color: 'border-green-200 bg-green-50/50' },
    { key: 'absent', label: 'Absent', value: todayData ? `${todayData.absentToday} (${todayData.absentPercent}%)` : '-', icon: UserX, color: 'border-red-200 bg-red-50/50' },
    { key: 'weekoff', label: 'Week Off', value: todayData?.weekOffToday || 0, icon: Calendar, color: '' },
    { key: 'avgPct', label: 'Avg Attendance', value: `${todayData?.presentPercent ?? data?.avgAttendancePct ?? 0}%`, icon: TrendingUp, color: 'border-blue-200 bg-blue-50/50' },
    { key: 'pending', label: 'Verify Pending', value: todayData?.pendingVerification || 0, icon: AlertTriangle, color: todayData?.pendingVerification ? 'border-yellow-200 bg-yellow-50/50' : '' },
    { key: 'gaps', label: 'Store Gaps', value: todayData?.storeGaps?.length || 0, icon: Store, color: '' },
  ];
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3" data-testid="summary-cards">
      {cards.map(c => {
        const Icon = c.icon;
        return (
          <Card key={c.key}
            className={`cursor-pointer transition-all hover:ring-2 hover:ring-primary/30 ${c.color} ${activeTab === c.key ? 'ring-2 ring-primary shadow-md' : ''}`}
            onClick={() => onCardClick(c.key)} data-testid={`card-${c.key}`}>
            <CardContent className="pt-3 pb-3">
              <div className="flex items-center gap-1.5 mb-1"><Icon className="w-3.5 h-3.5 text-muted-foreground" />
                <p className="text-[10px] text-muted-foreground uppercase font-semibold tracking-wide">{c.label}</p></div>
              <p className="text-xl font-bold">{c.value}</p>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
};

/* ─── Trend Chart ─── */
const TrendChart = ({ trend }) => {
  if (!trend?.length) return <div className="text-center py-8 text-muted-foreground text-sm">No trend data for this range</div>;
  const chartData = trend.map(t => ({ ...t, date: t.date?.slice(5) }));
  return (
    <div data-testid="trend-chart">
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={chartData} margin={CHART_MARGIN}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="date" tick={TICK_SM} />
          <YAxis tick={TICK_SM} />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Line type="monotone" dataKey="present" stroke="#10B981" name="Present" strokeWidth={2} dot={chartData.length < 15} />
          <Line type="monotone" dataKey="absent" stroke="#EF4444" name="Absent" strokeWidth={2} dot={chartData.length < 15} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
};

/* ─── Store Bar Chart ─── */
const StoreChart = ({ storeStats }) => {
  const filtered = storeStats?.filter(s => s.storeId) || [];
  if (!filtered.length) return <div className="text-center py-8 text-muted-foreground text-sm">No store data</div>;
  return (
    <div data-testid="store-chart">
      <ResponsiveContainer width="100%" height={Math.max(200, filtered.length * 28)}>
        <BarChart data={filtered} layout="vertical" margin={CHART_MARGIN_STORE}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis type="number" domain={[0, 100]} tick={TICK_SM} />
          <YAxis dataKey="storeName" type="category" width={100} tick={TICK_XS} />
          <Tooltip formatter={(v) => `${v}%`} contentStyle={TOOLTIP_STYLE} />
          <Bar dataKey="pct" name="Attendance %" radius={BAR_RADIUS}>
            {filtered.map((s) => <Cell key={s.storeId} fill={pctBg(s.pct)} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

/* ─── Brand Bar Chart ─── */
const BrandChart = ({ brandStats }) => {
  const filtered = brandStats?.filter(b => b.brand) || [];
  if (!filtered.length) return <div className="text-center py-8 text-muted-foreground text-sm">No brand data</div>;
  return (
    <div data-testid="brand-chart">
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={filtered} margin={CHART_MARGIN}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="brand" tick={TICK_XS} angle={-30} textAnchor="end" height={60} />
          <YAxis domain={[0, 100]} tick={TICK_SM} />
          <Tooltip formatter={(v) => `${v}%`} contentStyle={TOOLTIP_STYLE} />
          <Bar dataKey="pct" name="Attendance %" radius={BAR_RADIUS}>
            {filtered.map((b) => <Cell key={b.brand} fill={pctBg(b.pct)} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

/* ─── Daily Log Table ─── */
const DailyLogTable = ({ log, page, setPage, loading }) => {
  if (loading) return <div className="text-center py-8 text-muted-foreground">Loading logs...</div>;
  if (!log?.records?.length) return <div className="text-center py-8 text-muted-foreground text-sm">No attendance records found for this range/filter</div>;
  return (
    <div data-testid="daily-log-table">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="border-b bg-muted/50">
            <th className="text-left py-2 px-3 text-xs font-semibold">Date</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Promoter</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Brand</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Store</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Category</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Status</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Time In</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Marked By</th>
          </tr></thead>
          <tbody>
            {log.records.map((r, i) => {
              const status = r.weekOff ? 'Week Off' : (r.present ? 'Present' : 'Absent');
              const statusColor = r.weekOff ? 'bg-gray-100 text-gray-700' : (r.present ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700');
              return (
                <tr key={r.id || `log-${i}`} className="border-b hover:bg-muted/30">
                  <td className="py-2 px-3 text-xs font-mono">{r.date}</td>
                  <td className="py-2 px-3 text-xs font-medium">{r.promoterName || '—'}</td>
                  <td className="py-2 px-3 text-xs">{r.brand || '—'}</td>
                  <td className="py-2 px-3 text-xs">{r.storeName || '—'}</td>
                  <td className="py-2 px-3 text-xs">{r.category || '—'}</td>
                  <td className="py-2 px-3"><Badge variant="secondary" className={`text-[10px] ${statusColor}`}>{status}</Badge></td>
                  <td className="py-2 px-3 text-xs font-mono">{r.timeIn || '—'}</td>
                  <td className="py-2 px-3 text-xs">{r.markedBy || '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {log.totalPages > 1 && (
        <div className="flex items-center justify-between pt-3 border-t mt-2">
          <span className="text-xs text-muted-foreground">{log.total} records, page {log.page}/{log.totalPages}</span>
          <div className="flex gap-1">
            <Button variant="outline" size="sm" className="h-7" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft className="w-3 h-3" /></Button>
            <Button variant="outline" size="sm" className="h-7" disabled={page >= log.totalPages} onClick={() => setPage(page + 1)}><ChevronRight className="w-3 h-3" /></Button>
          </div>
        </div>
      )}
    </div>
  );
};

/* ─── Promoter Drilldown ─── */
const PromoterDrilldown = ({ data, onBack }) => {
  if (!data) return null;
  const { promoter, calendar, presentDays, absentDays, weekOffDays, attendancePct, lastAttendance } = data;
  return (
    <div className="space-y-4" data-testid="promoter-drilldown">
      <Button variant="ghost" size="sm" onClick={onBack}><ChevronLeft className="w-4 h-4 mr-1" />Back</Button>
      <div className="flex flex-wrap gap-4 items-start">
        <div>
          <h3 className="text-lg font-semibold">{promoter.name}</h3>
          <p className="text-sm text-muted-foreground">{promoter.brand} | {promoter.storeName} | {promoter.category}</p>
        </div>
        <div className="flex gap-3 ml-auto">
          <Card className="bg-green-50 border-none"><CardContent className="p-3 text-center"><div className="text-xl font-bold text-green-600">{presentDays}</div><div className="text-[9px] uppercase">Present</div></CardContent></Card>
          <Card className="bg-red-50 border-none"><CardContent className="p-3 text-center"><div className="text-xl font-bold text-red-600">{absentDays}</div><div className="text-[9px] uppercase">Absent</div></CardContent></Card>
          <Card className="bg-blue-50 border-none"><CardContent className="p-3 text-center"><div className={`text-xl font-bold ${pctColor(attendancePct)}`}>{attendancePct}%</div><div className="text-[9px] uppercase">Rate</div></CardContent></Card>
        </div>
      </div>
      {lastAttendance && <p className="text-xs text-muted-foreground">Last attended: {lastAttendance}</p>}
      {/* Calendar Grid */}
      <Card><CardHeader><CardTitle className="text-sm">Attendance Calendar</CardTitle></CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-1">
            {calendar.map(d => {
              const bg = d.status === 'present' ? 'bg-green-500' : d.status === 'absent' ? 'bg-red-400' : 'bg-gray-300';
              return (
                <div key={d.date} className={`w-7 h-7 rounded text-[8px] flex items-center justify-center text-white font-mono ${bg}`}
                  title={`${d.date}: ${d.status}${d.timeIn ? ` @ ${d.timeIn}` : ''}`}>
                  {d.date.slice(8)}
                </div>
              );
            })}
          </div>
          <div className="flex gap-4 mt-3 text-xs text-muted-foreground">
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-green-500 inline-block" />Present</span>
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-red-400 inline-block" />Absent</span>
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-gray-300 inline-block" />Week Off</span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};

/* ─── Store View ─── */
const StoreView = ({ data, onBack }) => {
  if (!data) return null;
  return (
    <div className="space-y-4" data-testid="store-view">
      <Button variant="ghost" size="sm" onClick={onBack}><ChevronLeft className="w-4 h-4 mr-1" />Back</Button>
      <div className="flex justify-between items-center">
        <div>
          <h3 className="text-lg font-semibold">{data.store.name}</h3>
          <p className="text-sm text-muted-foreground">{data.totalPromoters} promoters | {data.dates?.length || 0} days</p>
        </div>
      </div>
      {/* Daily summary chart */}
      {data.dailySummary?.length > 0 && (
        <Card><CardHeader><CardTitle className="text-sm">Daily Attendance</CardTitle></CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={data.dailySummary.map(d => ({...d, date: d.date?.slice(5)}))} margin={CHART_MARGIN}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                <XAxis dataKey="date" tick={TICK_XS} />
                <YAxis tick={TICK_SM} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Bar dataKey="present" fill="#10B981" name="Present" radius={BAR_RADIUS} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}
      {/* Promoter grid */}
      <Card><CardHeader><CardTitle className="text-sm">Promoter Attendance Grid</CardTitle></CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead><tr className="border-b bg-muted/50">
                <th className="text-left py-2 px-2 font-semibold sticky left-0 bg-muted/50 z-10 min-w-[140px]">Promoter</th>
                <th className="text-center py-2 px-1 font-semibold w-12">%</th>
                {(data.dates || []).map(d => <th key={d} className="text-center py-2 px-1 font-mono min-w-[28px]">{d.slice(8)}</th>)}
              </tr></thead>
              <tbody>
                {(data.promoters || []).map(p => (
                  <tr key={p.promoterId} className="border-b hover:bg-muted/30">
                    <td className="py-1.5 px-2 sticky left-0 bg-white z-10">
                      <div className="font-medium">{p.name}</div>
                      <div className="text-[9px] text-muted-foreground">{p.brand}</div>
                    </td>
                    <td className={`text-center py-1.5 px-1 font-bold ${pctColor(p.pct)}`}>{p.pct}%</td>
                    {(data.dates || []).map(d => {
                      const s = p.daily?.[d];
                      const bg = s === 'present' ? 'bg-green-500' : s === 'absent' ? 'bg-red-400' : s === 'weekoff' ? 'bg-gray-300' : 'bg-gray-100';
                      return <td key={d} className="text-center py-1.5 px-1"><span className={`inline-block w-5 h-5 rounded ${bg}`} title={`${d}: ${s || 'no record'}`} /></td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};


/* ════════════════════════════════════════════════
   MAIN COMPONENT
   ════════════════════════════════════════════════ */

const AttendanceAnalytics = ({ apiPrefix = '/api/admin' }) => {
  const base = `${process.env.REACT_APP_BACKEND_URL}${apiPrefix}`;
  const today = new Date().toISOString().split('T')[0];

  // State
  const [tab, setTab] = useState('today');
  const [dateFrom, setDateFrom] = useState(today);
  const [dateTo, setDateTo] = useState(today);
  const [brand, setBrand] = useState('all');
  const [storeId, setStoreId] = useState('all');
  const [promoterSearch, setPromoterSearch] = useState('');
  const [promoterResults, setPromoterResults] = useState([]);

  // Data
  const [todayData, setTodayData] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [log, setLog] = useState(null);
  const [logPage, setLogPage] = useState(1);
  const [logStatus, setLogStatus] = useState('all');
  const [drilldown, setDrilldown] = useState(null);
  const [storeView, setStoreView] = useState(null);
  const [detailList, setDetailList] = useState(null);
  const [activeCard, setActiveCard] = useState(null);

  // Loading
  const [loading, setLoading] = useState(true);
  const [logLoading, setLogLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);

  // Fetch today snapshot (existing dashboard)
  const fetchToday = useCallback(async () => {
    try {
      const params = brand !== 'all' ? `?brand=${brand}` : '';
      const r = await axios.get(`${base}/promoter-dashboard${params}`);
      setTodayData(r.data);
    } catch (err) { devLog('fetchToday error:', err.message); }
  }, [base, brand]);

  // Fetch analytics
  const fetchAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ date_from: dateFrom, date_to: dateTo });
      if (brand !== 'all') params.append('brand', brand);
      if (storeId !== 'all') params.append('store_id', storeId);
      const r = await axios.get(`${base}/attendance-analytics?${params}`);
      setAnalytics(r.data);
    } catch (err) {
      devLog('fetchAnalytics error:', err.message);
      // Set empty analytics instead of null so UI doesn't crash
      setAnalytics({ totalPromoters: 0, avgAttendancePct: 0, totalDays: 0, totalPresent: 0, totalRecords: 0, brands: [], stores: [], trend: [], brandStats: [], storeStats: [] });
    }
    finally { setLoading(false); }
  }, [base, dateFrom, dateTo, brand, storeId]);

  // Fetch daily log
  const fetchLog = useCallback(async () => {
    setLogLoading(true);
    try {
      const params = new URLSearchParams({ date_from: dateFrom, date_to: dateTo, page: logPage, page_size: 50 });
      if (brand !== 'all') params.append('brand', brand);
      if (storeId !== 'all') params.append('store_id', storeId);
      if (logStatus !== 'all') params.append('status', logStatus);
      const r = await axios.get(`${base}/attendance-daily-log?${params}`);
      setLog(r.data);
    } catch (err) { devLog('fetchLog error:', err.message); }
    finally { setLogLoading(false); }
  }, [base, dateFrom, dateTo, logPage, brand, storeId, logStatus]);

  // Fetch promoter search
  const searchPromoters = useCallback(async (q) => {
    if (!q || q.length < 2) { setPromoterResults([]); return; }
    try {
      const r = await axios.get(`${base}/promoter-search?q=${encodeURIComponent(q)}`);
      setPromoterResults(r.data);
    } catch (err) { setPromoterResults([]); }
  }, [base]);

  // Fetch promoter drilldown
  const fetchDrilldown = useCallback(async (pid) => {
    setDetailLoading(true);
    try {
      const r = await axios.get(`${base}/attendance-promoter/${pid}?date_from=${dateFrom}&date_to=${dateTo}`);
      setDrilldown(r.data);
    } catch (err) { devLog('drilldown error:', err.message); }
    finally { setDetailLoading(false); }
  }, [base, dateFrom, dateTo]);

  // Fetch store view
  const fetchStoreView = useCallback(async (sid) => {
    setDetailLoading(true);
    try {
      const r = await axios.get(`${base}/attendance-store/${sid}?date_from=${dateFrom}&date_to=${dateTo}`);
      setStoreView(r.data);
    } catch (err) { devLog('storeView error:', err.message); }
    finally { setDetailLoading(false); }
  }, [base, dateFrom, dateTo]);

  // Handle card click (today tab)
  const handleCardClick = useCallback(async (key) => {
    if (activeCard === key) { setActiveCard(null); setDetailList(null); return; }
    setActiveCard(key);
    const typeMap = { total: 'total', present: 'present', absent: 'absent', weekoff: 'weekoff', pending: 'pending' };
    if (typeMap[key]) {
      setDetailLoading(true);
      try {
        const params = new URLSearchParams({ list_type: typeMap[key] });
        if (brand !== 'all') params.append('brand', brand);
        const r = await axios.get(`${base}/promoter-detail-list?${params}`);
        setDetailList(r.data);
      } catch (e) { setDetailList([]); }
      finally { setDetailLoading(false); }
    } else { setDetailList(null); }
  }, [activeCard, base, brand]);

  useEffect(() => { fetchToday(); }, [fetchToday]);
  useEffect(() => {
    if (tab === 'analytics' || tab === 'stores' || tab === 'promoters') fetchAnalytics();
  }, [tab, fetchAnalytics]);
  useEffect(() => { if (tab === 'log') { setLogPage(1); } }, [tab, dateFrom, dateTo, brand, storeId, logStatus]);

  const brands = useMemo(() => (todayData?.brands || analytics?.brands || []).filter(Boolean), [todayData, analytics]);
  const stores = useMemo(() => (analytics?.stores || []).filter(s => s && s.storeId), [analytics]);

  const BASE_COLUMNS = useMemo(() => [
    {key:'name',label:'Name'}, {key:'brand',label:'Brand'}, {key:'storeName',label:'Store'},
    {key:'mobile',label:'Mobile'}, {key:'category',label:'Category'},
  ], []);
  const PRESENT_COLUMNS = useMemo(() => [...BASE_COLUMNS, {key:'timeIn',label:'Time In'}], [BASE_COLUMNS]);

  // ─── Render ───
  return (
    <div className="space-y-4" data-testid="attendance-analytics">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <h2 className="text-2xl font-semibold">Attendance Analytics</h2>
      </div>

      <Tabs value={tab} onValueChange={(v) => {
        setTab(v);
        setDrilldown(null);
        setStoreView(null);
        // Auto-expand date range when going to analytics/stores/promoters with today-only range
        if ((v === 'analytics' || v === 'stores' || v === 'promoters') && dateFrom === dateTo) {
          const e = new Date(); const s = new Date(); s.setDate(s.getDate() - 6);
          setDateFrom(s.toISOString().split('T')[0]);
          setDateTo(e.toISOString().split('T')[0]);
        }
      }} className="w-full">
        <TabsList className="grid w-full grid-cols-4 max-w-lg" data-testid="attendance-tabs">
          <TabsTrigger value="today" data-testid="tab-today">Today</TabsTrigger>
          <TabsTrigger value="analytics" data-testid="tab-analytics">Analytics</TabsTrigger>
          <TabsTrigger value="promoters" data-testid="tab-promoters">Promoters</TabsTrigger>
          <TabsTrigger value="stores" data-testid="tab-stores">Stores</TabsTrigger>
        </TabsList>

        {/* ═══ TODAY TAB ═══ */}
        <TabsContent value="today" className="space-y-4 mt-4">
          <div className="flex gap-2 items-center">
            <Select value={brand} onValueChange={setBrand}>
              <SelectTrigger className="w-[180px] h-8 text-xs"><SelectValue placeholder="All Brands" /></SelectTrigger>
              <SelectContent><SelectItem value="all">All Brands</SelectItem>
                {brands.map(b => <SelectItem key={b} value={b}>{b}</SelectItem>)}</SelectContent>
            </Select>
            <Button variant="outline" size="sm" className="h-8" onClick={fetchToday}><RefreshCw className="w-3.5 h-3.5 mr-1" />Refresh</Button>
            <PdfDownloadButton
              endpoint={`${(apiPrefix || '/api/admin').replace('/api', '')}/export-attendance-pdf${brand !== 'all' ? `?brand=${brand}` : ''}`}
              filename={`Attendance_${today}.pdf`} label="PDF" testId="today-pdf-btn" />
          </div>
          <SummaryCards data={analytics} todayData={todayData} onCardClick={handleCardClick} activeTab={activeCard} />

          {/* Detail List (loaded on card click) */}
          {activeCard && ['total', 'present', 'absent', 'weekoff', 'pending'].includes(activeCard) && (
            <Card><CardHeader><CardTitle className="text-base">
              {{total:'All Promoters',present:'Present Today',absent:'Absent Today',weekoff:'Week Off Today',pending:'Verification Pending'}[activeCard]}
            </CardTitle></CardHeader>
              <CardContent>
                {detailLoading ? <div className="text-center py-4 text-muted-foreground">Loading...</div> :
                 !detailList?.length ? <div className="text-center py-4 text-muted-foreground">No data</div> : (
                  <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b bg-muted/50">
                    {(activeCard === 'present' ? PRESENT_COLUMNS : BASE_COLUMNS).map(c => <th key={c.key} className="text-left py-2 px-3 text-xs font-semibold">{c.label}</th>)}
                  </tr></thead><tbody>
                    {detailList.map((row, i) => (
                      <tr key={row.id || `r-${i}`} className="border-b hover:bg-muted/30">
                        {(activeCard === 'present' ? PRESENT_COLUMNS : BASE_COLUMNS).map(c => (
                          <td key={c.key} className="py-2 px-3 text-xs">{row[c.key] || '—'}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody></table></div>
                )}
              </CardContent>
            </Card>
          )}

          {activeCard === 'gaps' && todayData?.storeGaps?.length > 0 && (
            <Card className="border-red-200"><CardHeader><CardTitle className="text-base text-red-700"><AlertTriangle className="w-4 h-4 inline mr-2" />Store-wise Gaps</CardTitle></CardHeader>
              <CardContent><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b bg-muted/50">
                <th className="text-left py-2 px-3 text-xs font-semibold">Store</th><th className="text-left py-2 px-3 text-xs font-semibold">Absent Count</th><th className="text-left py-2 px-3 text-xs font-semibold">Promoters</th>
              </tr></thead><tbody>
                {todayData.storeGaps.map((g, i) => (
                  <tr key={g.storeId || i} className="border-b"><td className="py-2 px-3 text-xs">{g.storeName}</td><td className="py-2 px-3 text-xs font-bold text-red-600">{g.absentCount}</td><td className="py-2 px-3 text-xs">{g.absent?.join(', ')}</td></tr>
                ))}
              </tbody></table></div></CardContent>
            </Card>
          )}

          {/* Brand stats */}
          {todayData?.brandStats?.length > 0 && (
            <Card><CardHeader><CardTitle className="text-sm">Brand-wise Attendance</CardTitle></CardHeader>
              <CardContent><div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b bg-muted/50">
                <th className="text-left py-2 px-3 text-xs font-semibold">Brand</th><th className="text-left py-2 px-3 text-xs font-semibold">Total</th>
                <th className="text-left py-2 px-3 text-xs font-semibold">Present</th><th className="text-left py-2 px-3 text-xs font-semibold">%</th>
              </tr></thead><tbody>
                {[...todayData.brandStats].filter(r => r.brand).sort((a,b) => a.percentage - b.percentage).map((r) => (
                  <tr key={r.brand} className="border-b"><td className="py-2 px-3 text-xs">{r.brand}</td><td className="py-2 px-3 text-xs">{r.total}</td>
                    <td className="py-2 px-3 text-xs">{r.present}</td><td className={`py-2 px-3 text-xs font-bold ${pctColor(r.percentage)}`}>{r.percentage}%</td></tr>
                ))}
              </tbody></table></div></CardContent>
            </Card>
          )}
        </TabsContent>

        {/* ═══ ANALYTICS TAB ═══ */}
        <TabsContent value="analytics" className="space-y-4 mt-4">
          <FilterBar dateFrom={dateFrom} dateTo={dateTo} setDateFrom={setDateFrom} setDateTo={setDateTo}
            brand={brand} setBrand={setBrand} storeId={storeId} setStoreId={setStoreId}
            brands={brands} stores={stores} onRefresh={fetchAnalytics} apiPrefix={apiPrefix} brandFilter={brand} />

          {loading ? <div className="text-center py-8 text-muted-foreground">Loading analytics...</div> : analytics && (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <Card className="bg-blue-50 border-none"><CardContent className="p-3"><div className="text-[10px] uppercase text-muted-foreground font-semibold">Total Promoters</div><div className="text-2xl font-bold text-blue-600">{analytics.totalPromoters}</div></CardContent></Card>
                <Card className="bg-green-50 border-none"><CardContent className="p-3"><div className="text-[10px] uppercase text-muted-foreground font-semibold">Avg Attendance</div><div className={`text-2xl font-bold ${pctColor(analytics.avgAttendancePct)}`}>{analytics.avgAttendancePct}%</div></CardContent></Card>
                <Card className="bg-purple-50 border-none"><CardContent className="p-3"><div className="text-[10px] uppercase text-muted-foreground font-semibold">Total Days</div><div className="text-2xl font-bold text-purple-600">{analytics.totalDays}</div></CardContent></Card>
                <Card className="bg-yellow-50 border-none"><CardContent className="p-3"><div className="text-[10px] uppercase text-muted-foreground font-semibold">Total Present</div><div className="text-2xl font-bold text-yellow-600">{analytics.totalPresent}</div></CardContent></Card>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <Card><CardHeader><CardTitle className="text-sm">Attendance Trend</CardTitle></CardHeader>
                  <CardContent><TrendChart trend={analytics.trend} /></CardContent></Card>
                <Card><CardHeader><CardTitle className="text-sm">Brand-wise Attendance %</CardTitle></CardHeader>
                  <CardContent><BrandChart brandStats={analytics.brandStats} /></CardContent></Card>
              </div>

              <Card><CardHeader><CardTitle className="text-sm">Store-wise Attendance %</CardTitle></CardHeader>
                <CardContent><StoreChart storeStats={analytics.storeStats} /></CardContent></Card>
            </>
          )}
        </TabsContent>

        {/* ═══ PROMOTERS TAB ═══ */}
        <TabsContent value="promoters" className="space-y-4 mt-4">
          <FilterBar dateFrom={dateFrom} dateTo={dateTo} setDateFrom={setDateFrom} setDateTo={setDateTo}
            brand={brand} setBrand={setBrand} storeId={storeId} setStoreId={setStoreId}
            brands={brands} stores={stores} onRefresh={() => {}} apiPrefix={apiPrefix} brandFilter={brand} />

          {drilldown ? (
            <PromoterDrilldown data={drilldown} onBack={() => setDrilldown(null)} />
          ) : (
            <Card><CardHeader><CardTitle className="text-sm">Search Promoter</CardTitle>
              <CardDescription className="text-xs">Search by name to view attendance history</CardDescription></CardHeader>
              <CardContent className="space-y-3">
                <div className="relative">
                  <Search className="absolute left-2.5 top-2.5 w-4 h-4 text-muted-foreground" />
                  <Input placeholder="Type promoter name..." className="pl-9 h-9"
                    value={promoterSearch} onChange={e => { setPromoterSearch(e.target.value); searchPromoters(e.target.value); }}
                    data-testid="promoter-search-input" />
                </div>
                {promoterResults.length > 0 && (
                  <div className="border rounded-lg divide-y max-h-[400px] overflow-y-auto">
                    {promoterResults.map(p => (
                      <button key={p.id} className="w-full text-left px-3 py-2 hover:bg-muted/50 flex justify-between items-center"
                        onClick={() => { fetchDrilldown(p.id); setPromoterSearch(''); setPromoterResults([]); }}
                        data-testid={`promoter-result-${p.id}`}>
                        <div><div className="text-sm font-medium">{p.name}</div>
                          <div className="text-xs text-muted-foreground">{p.brand} | {p.storeName}</div></div>
                        <ChevronRight className="w-4 h-4 text-muted-foreground" />
                      </button>
                    ))}
                  </div>
                )}
                {detailLoading && <div className="text-center py-4 text-muted-foreground">Loading...</div>}
              </CardContent>
            </Card>
          )}
        </TabsContent>

        {/* ═══ STORES TAB ═══ */}
        <TabsContent value="stores" className="space-y-4 mt-4">
          <FilterBar dateFrom={dateFrom} dateTo={dateTo} setDateFrom={setDateFrom} setDateTo={setDateTo}
            brand={brand} setBrand={setBrand} storeId={storeId} setStoreId={setStoreId}
            brands={brands} stores={stores} onRefresh={() => {}} apiPrefix={apiPrefix} brandFilter={brand} />

          {storeView ? (
            <StoreView data={storeView} onBack={() => setStoreView(null)} />
          ) : (
            <Card><CardHeader><CardTitle className="text-sm">Select a Store</CardTitle>
              <CardDescription className="text-xs">Click a store to view daily attendance grid</CardDescription></CardHeader>
              <CardContent>
                {(analytics?.storeStats || []).length > 0 ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                    {analytics.storeStats.map(s => (
                      <button key={s.storeId} className="border rounded-lg p-3 text-left hover:bg-muted/50 transition-colors"
                        onClick={() => fetchStoreView(s.storeId)} data-testid={`store-btn-${s.storeId}`}>
                        <div className="flex justify-between items-center">
                          <div><div className="text-sm font-medium">{s.storeName}</div>
                            <div className="text-xs text-muted-foreground">{s.storeId}</div></div>
                          <div className={`text-lg font-bold ${pctColor(s.pct)}`}>{s.pct}%</div>
                        </div>
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="text-center py-8 text-muted-foreground text-sm">
                    Switch to the Analytics tab first to load store data, then come back here.
                  </div>
                )}
                {detailLoading && <div className="text-center py-4 text-muted-foreground">Loading store view...</div>}
              </CardContent>
            </Card>
          )}
        </TabsContent>
      </Tabs>

      {/* Daily Log — load on demand to avoid hanging on large datasets */}
      {tab === 'analytics' && analytics && (
        <Card><CardHeader>
          <div className="flex justify-between items-center">
            <CardTitle className="text-sm">Daily Attendance Log</CardTitle>
            <div className="flex gap-2">
              <Select value={logStatus} onValueChange={v => { setLogStatus(v); setLogPage(1); }}>
                <SelectTrigger className="w-[120px] h-7 text-xs"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Status</SelectItem>
                  <SelectItem value="present">Present</SelectItem>
                  <SelectItem value="absent">Absent</SelectItem>
                  <SelectItem value="weekoff">Week Off</SelectItem>
                </SelectContent>
              </Select>
              <Button variant="outline" size="sm" className="h-7 text-xs" onClick={fetchLog} data-testid="load-log-btn">
                {logLoading ? 'Loading...' : log ? 'Refresh' : 'Load Log'}
              </Button>
            </div>
          </div>
        </CardHeader>
          <CardContent>
            {log ? (
              <DailyLogTable log={log} page={logPage} setPage={setLogPage} loading={logLoading} />
            ) : (
              <div className="text-center py-6 text-muted-foreground text-sm">Click "Load Log" to view detailed attendance records</div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
};

export default AttendanceAnalytics;
