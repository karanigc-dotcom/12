import { useState, useMemo } from 'react';
import axios from 'axios';
import { useQuery } from '@tanstack/react-query';
import { useConfirm } from '@/hooks/useConfirm';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { toast } from 'sonner';
import { Trash2, RefreshCw, UserPlus, UserMinus, AlertTriangle, RotateCcw } from 'lucide-react';

const PromoterAuditLog = ({ apiPrefix = '/api/admin' }) => {
  const base = `${process.env.REACT_APP_BACKEND_URL}${apiPrefix}`;
  const isAdmin = apiPrefix === '/api/admin';
  const [resetting, setResetting] = useState(false);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [actionFilter, setActionFilter] = useState('all');
  const { confirm, ConfirmDialog } = useConfirm();

  const logParams = useMemo(() => {
    const p = new URLSearchParams();
    if (dateFrom) p.append('date_from', dateFrom);
    if (dateTo) p.append('date_to', dateTo);
    if (actionFilter !== 'all') p.append('action', actionFilter);
    return p.toString();
  }, [dateFrom, dateTo, actionFilter]);

  const { data, isLoading: loading, refetch: fetchLog } = useQuery({
    queryKey: ['promoter-audit-log', apiPrefix, logParams],
    queryFn: async () => { const { data } = await axios.get(`${base}/promoter-audit-log?${logParams}`); return data; },
    staleTime: 20_000,
  });

  const handleMasterReset = async () => {
    const ok1 = await confirm(
      'MASTER RESET — Delete ALL Promoters',
      'WARNING: This will permanently delete ALL promoters, their login accounts, attendance records, verifications, and requests. This CANNOT be undone.'
    );
    if (!ok1) return;
    const typed = window.prompt('Type "DELETE ALL PROMOTERS" to confirm:');
    if (typed !== 'DELETE ALL PROMOTERS') { toast.error('Reset cancelled'); return; }

    setResetting(true);
    try {
      const r = await axios.post(`${process.env.REACT_APP_BACKEND_URL}/api/admin/promoters/master-reset`);
      const d = r.data.deleted;
      toast.success(`Reset complete: ${d.promoters} promoters, ${d.userAccounts} accounts, ${d.attendance} attendance records deleted`);
      fetchLog();
    } catch (e) { toast.error(e.response?.data?.detail || 'Reset failed'); }
    finally { setResetting(false); }
  };

  const actionIcon = (action) => {
    if (action === 'added') return <UserPlus className="w-3 h-3 text-green-600" />;
    if (action === 'deleted') return <UserMinus className="w-3 h-3 text-red-500" />;
    return <RotateCcw className="w-3 h-3 text-yellow-600" />;
  };

  const actionColor = (action) => {
    if (action === 'added') return 'bg-green-50 border-green-200';
    if (action === 'deleted') return 'bg-red-50 border-red-200';
    return 'bg-yellow-50 border-yellow-200';
  };

  return (
  <>
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold">Promoter Activity Log</h2>
          <p className="text-sm text-muted-foreground">Track all promoter additions, deletions, and resets</p>
        </div>
        {isAdmin && (
          <Button variant="destructive" onClick={handleMasterReset} disabled={resetting} data-testid="master-reset-btn">
            <Trash2 className="w-4 h-4 mr-2" />{resetting ? 'Resetting...' : 'Master Reset'}
          </Button>
        )}
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3 items-end">
        <div><Label className="text-xs">From</Label><Input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)} className="w-40" /></div>
        <div><Label className="text-xs">To</Label><Input type="date" value={dateTo} onChange={e => setDateTo(e.target.value)} className="w-40" /></div>
        <Select value={actionFilter} onValueChange={setActionFilter}>
          <SelectTrigger className="w-[150px]"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Actions</SelectItem>
            <SelectItem value="added">Added</SelectItem>
            <SelectItem value="deleted">Deleted</SelectItem>
            <SelectItem value="master_reset">Master Reset</SelectItem>
          </SelectContent>
        </Select>
        <Button variant="outline" onClick={fetch}><RefreshCw className="w-4 h-4" /></Button>
      </div>

      {/* Stats */}
      {data?.stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Card><CardContent className="pt-4"><p className="text-xs text-muted-foreground">Total Events</p><p className="text-2xl font-bold">{data.stats.total}</p></CardContent></Card>
          <Card className="border-green-200 bg-green-50/50"><CardContent className="pt-4"><p className="text-xs text-green-600">Added</p><p className="text-2xl font-bold text-green-600">{data.stats.added}</p></CardContent></Card>
          <Card className="border-red-200 bg-red-50/50"><CardContent className="pt-4"><p className="text-xs text-red-600">Deleted</p><p className="text-2xl font-bold text-red-600">{data.stats.deleted}</p></CardContent></Card>
          <Card className="border-yellow-200 bg-yellow-50/50"><CardContent className="pt-4"><p className="text-xs text-yellow-600">Master Resets</p><p className="text-2xl font-bold text-yellow-600">{data.stats.masterReset}</p></CardContent></Card>
        </div>
      )}

      {/* Log Table */}
      <Card>
        <CardContent className="p-0">
          {loading ? <div className="text-center py-8 text-muted-foreground">Loading...</div> :
          !data?.logs?.length ? <div className="text-center py-8 text-muted-foreground">No activity found for this period</div> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b bg-muted/50">
                  <th className="text-left py-2 px-3">Action</th>
                  <th className="text-left py-2 px-3">Promoter</th>
                  <th className="text-left py-2 px-3">Brand</th>
                  <th className="text-left py-2 px-3">Store</th>
                  <th className="text-left py-2 px-3">Login ID</th>
                  <th className="text-left py-2 px-3">By</th>
                  <th className="text-left py-2 px-3">Date</th>
                </tr></thead>
                <tbody>
                  {data.logs.map((l) => (
                    <tr key={l.id || l.timestamp} className={`border-b ${actionColor(l.action)}`}>
                      <td className="py-2 px-3 flex items-center gap-1">
                        {actionIcon(l.action)}
                        <span className="text-xs font-semibold uppercase">{l.action}</span>
                      </td>
                      <td className="py-2 px-3 font-medium">{l.promoterName}</td>
                      <td className="py-2 px-3 text-xs">{l.brand}</td>
                      <td className="py-2 px-3 text-xs">{l.storeName || l.storeId}</td>
                      <td className="py-2 px-3 text-xs">{l.promoterEmail || '—'}</td>
                      <td className="py-2 px-3 text-xs">{l.performedBy}</td>
                      <td className="py-2 px-3 text-xs">{l.timestamp ? new Date(l.timestamp).toLocaleString() : ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
    <ConfirmDialog />
  </>
  );
};

export default PromoterAuditLog;
