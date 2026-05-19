import { useState, useRef, useCallback, useEffect, useMemo } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Loader2, Upload, Download, FileSpreadsheet, X, Search, AlertTriangle, Send, BadgeCheck, Clock, Mail, IndianRupee } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUS_FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'awaiting_promoter', label: 'Awaiting Promoter' },
  { key: 'awaiting_manager', label: 'With Manager' },
  { key: 'manager_confirmed', label: 'Confirmed' },
  { key: 'cancelled', label: 'Cancelled' },
];

const STATUS_META = {
  awaiting_promoter: { className: 'bg-amber-100 text-amber-700 border-amber-200', icon: Send, label: 'Awaiting Promoter' },
  awaiting_manager: { className: 'bg-blue-100 text-blue-700 border-blue-200', icon: Clock, label: 'With Manager' },
  manager_confirmed: { className: 'bg-green-100 text-green-700 border-green-200', icon: BadgeCheck, label: 'Confirmed' },
  cancelled: { className: 'bg-gray-100 text-gray-600 border-gray-200', icon: X, label: 'Cancelled' },
};

const formatINR = n => `₹${Number(n || 0).toLocaleString('en-IN')}`;

const formatDate = iso => {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    return d.toLocaleString('en-IN', { day: '2-digit', month: 'short', year: '2-digit', hour: '2-digit', minute: '2-digit' });
  } catch { return ''; }
};

function StatusPill({ status }) {
  const cfg = STATUS_META[status] || { className: 'bg-gray-100 text-gray-700', icon: Clock, label: status };
  const Icon = cfg.icon;
  return (
    <span className={`inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full border ${cfg.className}`}>
      <Icon className="w-3 h-3" />{cfg.label}
    </span>
  );
}

export default function InchargePayouts() {
  const fileRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const [list, setList] = useState({ payouts: [], counts: {} });
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [cancelTarget, setCancelTarget] = useState(null);
  const [cancelReason, setCancelReason] = useState('');
  const [cancelling, setCancelling] = useState(false);
  const [exporting, setExporting] = useState(false);

  const fetchList = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (statusFilter !== 'all') params.status = statusFilter;
      if (search.trim()) params.search = search.trim();
      const r = await axios.get(`${API}/incharge/payouts`, { params });
      setList(r.data);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to load payouts');
    } finally { setLoading(false); }
  }, [statusFilter, search]);

  useEffect(() => { fetchList(); }, [fetchList]);

  const downloadTemplate = async () => {
    try {
      const r = await axios.get(`${API}/incharge/payouts/template`, { responseType: 'blob' });
      const url = URL.createObjectURL(r.data);
      const a = document.createElement('a');
      a.href = url; a.download = 'incentive_payout_template.xlsx';
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      toast.error('Failed to download template');
    }
  };

  const handleUpload = async (file) => {
    if (!file) return;
    setUploading(true);
    setUploadResult(null);
    try {
      const form = new FormData();
      form.append('file', file);
      const r = await axios.post(`${API}/incharge/payouts/upload`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setUploadResult(r.data);
      toast.success(`Uploaded ${r.data.inserted} incentive(s)`);
      fetchList();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Upload failed');
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const handleCancel = async () => {
    if (!cancelTarget) return;
    setCancelling(true);
    try {
      await axios.post(`${API}/incharge/payouts/${cancelTarget.id}/cancel`, { reason: cancelReason });
      toast.success('Payout cancelled');
      setCancelTarget(null);
      setCancelReason('');
      fetchList();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Cancel failed');
    } finally { setCancelling(false); }
  };

  const handleAccountsExport = async () => {
    setExporting(true);
    try {
      const r = await axios.post(
        `${API}/incharge/payouts/accounts-export`,
        { markEmailed: true },
        { responseType: 'blob' },
      );
      const missingCount = r.headers['x-missing-bank-count'];
      const url = URL.createObjectURL(r.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `accounts_payout_${new Date().toISOString().slice(0, 10)}.xlsx`;
      a.click();
      URL.revokeObjectURL(url);
      if (missingCount && Number(missingCount) > 0) {
        toast.warning(
          `Exported. ${missingCount} promoter(s) had no bank details — fix them before forwarding to Accounts. Sample: ${r.headers['x-missing-bank-sample'] || ''}`,
          { duration: 8000 },
        );
      } else {
        toast.success('Accounts Excel downloaded — forward it to your Accounts team');
      }
      fetchList();
    } catch (e) {
      // Blob response may not parse — read it manually
      let detail = 'Export failed';
      try {
        const text = await e.response?.data?.text?.();
        if (text) {
          const j = JSON.parse(text);
          detail = j.detail || detail;
        }
      } catch { /* keep default */ }
      toast.error(detail);
    } finally { setExporting(false); }
  };

  const counts = list.counts || {};
  const confirmedCount = counts.manager_confirmed || 0;

  const visiblePayouts = useMemo(() => list.payouts || [], [list.payouts]);

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Incentive Payouts</h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            Upload incentives → promoter clicks PayMe → manager confirms → you generate the Accounts Excel.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={downloadTemplate} data-testid="download-template-btn">
            <FileSpreadsheet className="w-4 h-4 mr-1.5" />Template
          </Button>
          <input
            ref={fileRef}
            type="file"
            accept=".xlsx,.xls"
            className="hidden"
            onChange={e => handleUpload(e.target.files?.[0])}
            data-testid="upload-incentives-input"
          />
          <Button size="sm" onClick={() => fileRef.current?.click()} disabled={uploading} className="btn-primary" data-testid="upload-incentives-btn">
            {uploading
              ? <><Loader2 className="w-4 h-4 mr-1.5 animate-spin" />Uploading…</>
              : <><Upload className="w-4 h-4 mr-1.5" />Upload Excel</>}
          </Button>
          <Button
            size="sm"
            variant="default"
            className="bg-green-600 hover:bg-green-700 text-white"
            disabled={exporting || confirmedCount === 0}
            onClick={handleAccountsExport}
            data-testid="accounts-export-btn"
            title={confirmedCount === 0 ? 'No confirmed payouts to export' : `Export ${confirmedCount} confirmed payout(s) for Accounts`}
          >
            {exporting
              ? <><Loader2 className="w-4 h-4 mr-1.5 animate-spin" />Generating…</>
              : <><Mail className="w-4 h-4 mr-1.5" />Accounts Excel ({confirmedCount})</>}
          </Button>
        </div>
      </div>

      {/* Upload report */}
      {uploadResult && (
        <Card className="border-blue-200 bg-blue-50/30" data-testid="upload-result-card">
          <CardContent className="py-3">
            <div className="flex items-start justify-between gap-3">
              <div className="text-sm">
                <div className="font-medium">Upload result</div>
                <div className="text-xs text-muted-foreground mt-0.5">
                  {uploadResult.inserted} inserted · {uploadResult.errors?.length || 0} error(s) · {uploadResult.totalRowsParsed} total parsed
                </div>
                {uploadResult.errors?.length > 0 && (
                  <ul className="mt-2 text-xs space-y-0.5 max-h-32 overflow-auto bg-white rounded border border-red-200 p-2">
                    {uploadResult.errors.slice(0, 30).map((e, i) => (
                      <li key={i} className="text-red-700">
                        <span className="font-mono mr-1">Row {e.row}</span>
                        {e.loginId ? <span className="font-mono text-red-500 mr-1">[{e.loginId}]</span> : null}
                        — {e.error}
                      </li>
                    ))}
                    {uploadResult.errors.length > 30 && (
                      <li className="text-muted-foreground">…and {uploadResult.errors.length - 30} more</li>
                    )}
                  </ul>
                )}
              </div>
              <Button size="sm" variant="ghost" onClick={() => setUploadResult(null)}><X className="w-4 h-4" /></Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Counts pills */}
      <div className="flex flex-wrap gap-2">
        {STATUS_FILTERS.map(f => {
          const n = f.key === 'all'
            ? Object.values(counts).reduce((a, b) => a + b, 0)
            : counts[f.key] || 0;
          return (
            <button
              key={f.key}
              onClick={() => setStatusFilter(f.key)}
              data-testid={`filter-${f.key}`}
              className={`text-xs px-3 py-1 rounded-full border transition-colors ${
                statusFilter === f.key
                  ? 'bg-primary text-primary-foreground border-primary'
                  : 'bg-white border-border hover:bg-muted'
              }`}
            >
              {f.label} <span className="ml-1 opacity-70">({n})</span>
            </button>
          );
        })}
      </div>

      {/* Search */}
      <div className="relative max-w-md">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
        <Input
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Search by promoter, login id, store, or narration"
          className="pl-9"
          data-testid="incharge-payouts-search"
        />
      </div>

      {/* List */}
      {loading ? (
        <Card><CardContent className="py-8 text-center text-muted-foreground">
          <Loader2 className="w-5 h-5 mx-auto animate-spin" />
        </CardContent></Card>
      ) : visiblePayouts.length === 0 ? (
        <Card><CardContent className="py-10 text-center text-muted-foreground">
          <IndianRupee className="w-10 h-10 mx-auto opacity-30 mb-2" />
          <p className="text-sm">No payouts to show</p>
        </CardContent></Card>
      ) : (
        <div className="bg-white rounded-lg border border-border overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-muted text-muted-foreground">
              <tr>
                <th className="text-left px-3 py-2 font-medium">Promoter</th>
                <th className="text-left px-3 py-2 font-medium">Store</th>
                <th className="text-left px-3 py-2 font-medium">Narration</th>
                <th className="text-right px-3 py-2 font-medium">Amount</th>
                <th className="text-left px-3 py-2 font-medium">Status</th>
                <th className="text-left px-3 py-2 font-medium">Updated</th>
                <th className="text-right px-3 py-2 font-medium">Action</th>
              </tr>
            </thead>
            <tbody>
              {visiblePayouts.map(p => {
                const latest = p.managerConfirmedAt || p.promoterClickedAt || p.uploadedAt;
                return (
                  <tr key={p.id} className="border-t border-border" data-testid={`incharge-payout-${p.id}`}>
                    <td className="px-3 py-2">
                      <div className="font-medium">{p.promoterName || '—'}</div>
                      <div className="text-[10px] text-muted-foreground">@{p.promoterLoginId}</div>
                    </td>
                    <td className="px-3 py-2 text-xs">
                      <div>{p.storeName || '—'}</div>
                      <div className="text-[10px] text-muted-foreground">{p.storeId}</div>
                    </td>
                    <td className="px-3 py-2 text-xs max-w-xs">{p.narration}</td>
                    <td className="px-3 py-2 text-right font-medium">{formatINR(p.amount)}</td>
                    <td className="px-3 py-2"><StatusPill status={p.status} /></td>
                    <td className="px-3 py-2 text-xs text-muted-foreground whitespace-nowrap">{formatDate(latest)}</td>
                    <td className="px-3 py-2 text-right">
                      {p.status === 'awaiting_promoter' && (
                        <Button size="sm" variant="outline" className="text-red-700 border-red-200 hover:bg-red-50" onClick={() => setCancelTarget(p)} data-testid={`cancel-payout-${p.id}`}>
                          <X className="w-3 h-3 mr-1" />Cancel
                        </Button>
                      )}
                      {p.emailedToAccountsAt && (
                        <Badge className="bg-emerald-100 text-emerald-700 border-emerald-200 text-[10px]">
                          Sent to Accounts
                        </Badge>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Cancel dialog */}
      <Dialog open={Boolean(cancelTarget)} onOpenChange={(o) => !o && setCancelTarget(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-red-700">
              <AlertTriangle className="w-5 h-5" />Cancel Payout
            </DialogTitle>
            <DialogDescription>
              You can only cancel a payout before the promoter clicks PayMe. This action cannot be undone.
            </DialogDescription>
          </DialogHeader>
          {cancelTarget && (
            <div className="text-sm space-y-1 bg-muted/50 rounded p-3">
              <div><span className="text-muted-foreground">Promoter:</span> {cancelTarget.promoterName}</div>
              <div><span className="text-muted-foreground">Amount:</span> {formatINR(cancelTarget.amount)}</div>
              <div><span className="text-muted-foreground">Narration:</span> {cancelTarget.narration}</div>
            </div>
          )}
          <div>
            <label className="text-xs text-muted-foreground">Reason (optional)</label>
            <Input
              value={cancelReason}
              onChange={e => setCancelReason(e.target.value)}
              placeholder="e.g. Wrong amount — re-uploading"
              data-testid="cancel-reason-input"
            />
          </div>
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setCancelTarget(null)} disabled={cancelling}>Keep</Button>
            <Button variant="destructive" onClick={handleCancel} disabled={cancelling} data-testid="cancel-confirm-btn">
              {cancelling
                ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Cancelling…</>
                : <><X className="w-4 h-4 mr-2" />Cancel Payout</>}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
