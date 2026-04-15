import { useState, useEffect, useCallback, useMemo } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { UserCheck, UserX, AlertTriangle, RefreshCw, ShieldCheck } from 'lucide-react';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Column definitions extracted to prevent re-renders
const BASE_COLUMNS = [
  {key:'name',label:'Name'}, {key:'brand',label:'Brand'}, {key:'storeName',label:'Store'},
  {key:'mobile',label:'Mobile'}, {key:'category',label:'Category'},
];
const PRESENT_COLUMNS = [...BASE_COLUMNS, {key:'timeIn',label:'Time In'}];
const NON_PRESENT_COLUMNS = [...BASE_COLUMNS, {key:'weeklyOffDay',label:'Off Day'}];
const FREQUENT_ABSENT_COLUMNS = [
  {key:'promoterName',label:'Name'}, {key:'brand',label:'Brand'}, {key:'storeName',label:'Store'},
  {key:'count',label:'Absent Days', render: r => <span className="font-bold text-red-600">{r.count}</span>}
];
const STORE_GAP_COLUMNS = [
  {key:'storeName',label:'Store'}, {key:'absentCount',label:'Absent Count'},
  {key:'absent',label:'Promoters', render: r => r.absent?.join(', ')}
];
const pctColor = (p) => p >= 80 ? 'text-green-600' : p >= 50 ? 'text-yellow-600' : 'text-red-600';
const BRAND_STATS_COLUMNS = [
  {key:'brand',label:'Brand'}, {key:'total',label:'Total'}, {key:'present',label:'Present'},
  {key:'percentage',label:'%', render: r => <span className={`font-bold ${pctColor(r.percentage)}`}>{r.percentage}%</span>}
];

const DetailTable = ({ data, columns, emptyMsg }) => {
  if (!data || data.length === 0) return <p className="text-sm text-muted-foreground text-center py-4">{emptyMsg || 'No data'}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="border-b bg-muted/50">
          {columns.map(c => <th key={c.key} className="text-left py-2 px-3 text-xs font-semibold">{c.label}</th>)}
        </tr></thead>
        <tbody>
          {data.map((row, i) => (
            <tr key={row.id || row.storeId || `row-${i}`} className="border-b hover:bg-muted/30">
              {columns.map(c => <td key={c.key} className="py-2 px-3 text-xs">{c.render ? c.render(row) : row[c.key] || '—'}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

const PromoterDashboard = ({ apiPrefix = '/api/admin' }) => {
  const base = `${process.env.REACT_APP_BACKEND_URL}${apiPrefix}`;
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [brandFilter, setBrandFilter] = useState('all');
  const [activeTab, setActiveTab] = useState(null);
  const [detailList, setDetailList] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const fetchDashboard = useCallback(async () => {
    setLoading(true);
    try {
      const params = brandFilter !== 'all' ? `?brand=${brandFilter}` : '';
      const r = await axios.get(`${base}/promoter-dashboard${params}`);
      setData(r.data);
    } catch (err) { devLog("Fetch error:", err.message); }
    finally { setLoading(false); }
  }, [base, brandFilter]);

  useEffect(() => { fetchDashboard(); }, [fetchDashboard]);

  const handleTabClick = async (key) => {
    if (activeTab === key) { setActiveTab(null); setDetailList(null); return; }
    setActiveTab(key);
    const typeMap = { total: 'total', present: 'present', absent: 'absent', weekoff: 'weekoff', pending: 'pending' };
    if (typeMap[key]) {
      setDetailLoading(true);
      try {
        const params = new URLSearchParams({ list_type: typeMap[key] });
        if (brandFilter !== 'all') params.append('brand', brandFilter);
        const r = await axios.get(`${base}/promoter-detail-list?${params}`);
        setDetailList(r.data);
      } catch (e) { setDetailList([]); }
      finally { setDetailLoading(false); }
    } else {
      setDetailList(null);
    }
  };

  if (loading) return <div className="text-center py-8 text-muted-foreground">Loading...</div>;
  if (!data) return null;

  const sortedBrandStats = data.brandStats ? [...data.brandStats].sort((a, b) => a.percentage - b.percentage) : [];
  const filteredBrands = (data?.brands || []).filter(Boolean);

  const tabs = [
    { key: 'total', label: 'Total', value: data.totalPromoters, color: '' },
    { key: 'present', label: 'Present', value: `${data.presentToday} (${data.presentPercent}%)`, color: 'border-green-200 bg-green-50/50' },
    { key: 'absent', label: 'Absent', value: `${data.absentToday} (${data.absentPercent}%)`, color: 'border-red-200 bg-red-50/50' },
    { key: 'weekoff', label: 'Week Off', value: data.weekOffToday, color: '' },
    { key: 'frequent', label: 'Absent 3+', value: data.frequentAbsent?.length || 0, color: data.frequentAbsent?.length ? 'border-yellow-200 bg-yellow-50/50' : '' },
    { key: 'pending', label: 'Verify Pending', value: data.pendingVerification, color: data.pendingVerification ? 'border-blue-200 bg-blue-50/50' : '' },
    { key: 'gaps', label: 'Store Gaps', value: data.storeGaps?.length || 0, color: '' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-semibold">Promoter Dashboard</h2>
        <div className="flex gap-2 items-center">
          <Select value={brandFilter} onValueChange={setBrandFilter}>
            <SelectTrigger className="w-[180px]"><SelectValue placeholder="All Brands" /></SelectTrigger>
            <SelectContent><SelectItem value="all">All Brands</SelectItem>
              {filteredBrands.map(b => <SelectItem key={b} value={b}>{b}</SelectItem>)}</SelectContent>
          </Select>
          <Button variant="outline" onClick={fetch}><RefreshCw className="w-4 h-4 mr-2" />Refresh</Button>
          <PdfDownloadButton
            endpoint={`${(apiPrefix || '/api/admin').replace('/api', '')}/export-attendance-pdf${brandFilter !== 'all' ? `?brand=${brandFilter}` : ''}`}
            filename={`ValuePlus_Attendance_${new Date().toISOString().split('T')[0]}.pdf`}
            label="Attendance PDF"
            testId="attendance-pdf-btn"
          />
        </div>
      </div>

      {/* Clickable Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
        {tabs.map(t => (
          <Card key={t.key}
            className={`cursor-pointer transition-all hover:ring-2 hover:ring-primary/30 ${t.color} ${activeTab === t.key ? 'ring-2 ring-primary shadow-md' : ''}`}
            onClick={() => handleTabClick(t.key)}>
            <CardContent className="pt-4">
              <p className="text-[10px] text-muted-foreground uppercase font-semibold">{t.label}</p>
              <p className="text-2xl font-bold">{t.value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Detail Panel */}
      {/* Detail Panel — loaded on demand */}
      {activeTab && ['total', 'present', 'absent', 'weekoff', 'pending'].includes(activeTab) && (
        <Card>
          <CardHeader><CardTitle className="text-base">{
            {total:'All Promoters',present:'Present Today',absent:'Absent Today',weekoff:'Week Off Today',pending:'Verification Pending'}[activeTab]
          }</CardTitle></CardHeader>
          <CardContent>
            {detailLoading ? <div className="text-center py-4 text-muted-foreground">Loading...</div> :
             !detailList?.length ? <div className="text-center py-4 text-muted-foreground">No data</div> : (
              <DetailTable data={detailList} columns={activeTab === 'present' ? PRESENT_COLUMNS : NON_PRESENT_COLUMNS} />
            )}
          </CardContent>
        </Card>
      )}

      {activeTab === 'frequent' && (
        <Card className="border-yellow-200"><CardHeader><CardTitle className="text-base text-yellow-700"><AlertTriangle className="w-4 h-4 inline mr-2" />Absent 3+ Times (Last 30 Days)</CardTitle></CardHeader>
          <CardContent><DetailTable data={data.frequentAbsent} columns={FREQUENT_ABSENT_COLUMNS} /></CardContent></Card>
      )}

      {activeTab === 'gaps' && (
        <Card className="border-red-200"><CardHeader><CardTitle className="text-base text-red-700"><AlertTriangle className="w-4 h-4 inline mr-2" />Store-wise Gaps</CardTitle></CardHeader>
          <CardContent><DetailTable data={data.storeGaps} columns={STORE_GAP_COLUMNS} /></CardContent></Card>
      )}

      {/* Brand stats always visible */}
      {data.brandStats?.length > 0 && (
        <Card><CardHeader><CardTitle className="text-base">Brand-wise Attendance</CardTitle></CardHeader>
          <CardContent><DetailTable data={sortedBrandStats} columns={BRAND_STATS_COLUMNS} /></CardContent></Card>
      )}
    </div>
  );
};

export default PromoterDashboard;
