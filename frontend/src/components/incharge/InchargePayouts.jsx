import { useState, useRef, useCallback, useEffect, useMemo } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Loader2, Upload, Download, FileSpreadsheet, X, Search, AlertTriangle, Send, BadgeCheck, Clock, Mail, IndianRupee, MessageSquare, CheckCircle2, IndianRupee as Rupee } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUS_FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'awaiting_promoter', label: 'Awaiting Promoter' },
  { key: 'awaiting_manager', label: 'With Manager' },
  { key: 'manager_confirmed', label: 'Confirmed' },
  { key: 'sent_to_accounts', label: 'Sent to Accounts' },
  { key: 'paid', label: 'Paid' },
  { key: 'cancelled', label: 'Cancelled' },
];

const STATUS_META = {
  awaiting_promoter: { className: 'bg-amber-100 text-amber-700 border-amber-200', icon: Send, label: 'Awaiting Promoter' },
  awaiting_manager: { className: 'bg-blue-100 text-blue-700 border-blue-200', icon: Clock, label: 'With Manager' },
  manager_confirmed: { className: 'bg-green-100 text-green-700 border-green-200', icon: BadgeCheck, label: 'Confirmed' },
  paid: { className: 'bg-emerald-100 text-emerald-700 border-emerald-200', icon: CheckCircle2, label: 'Paid' },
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

  // Weekly digest state
  const [digestOpen, setDigestOpen] = useState(false);
  const [digestPreview, setDigestPreview] = useState(null);
  const [digestLoading, setDigestLoading] = useState(false);
  const [digestSending, setDigestSending] = useState(false);
  const [digestLastRun, setDigestLastRun] = useState(null);

  // Bulk Mark-as-Paid (only available in the Confirmed filter view)
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [markPaidOpen, setMarkPaidOpen] = useState(false);
  const [markingPaid, setMarkingPaid] = useState(false);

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

  // Clear selections whenever the filter changes (selected IDs from one
  // filter wouldn't make sense in another — e.g. selected confirmed rows
  // disappear when switching to the cancelled tab).
  useEffect(() => { setSelectedIds(new Set()); }, [statusFilter, search]);

  const toggleSelect = (id) => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  };

  const toggleSelectAll = (visiblePayouts) => {
    // Only payouts that are BOTH manager_confirmed AND already-sent-to-
    // Accounts qualify for Mark-as-Paid. Confirmed-but-not-yet-sent must
    // not be selectable — otherwise the next bulk action would
    // accidentally mark them Paid even though they were never on the
    // bank's worklist.
    const eligibleIds = visiblePayouts
      .filter(p => p.status === 'manager_confirmed' && p.emailedToAccountsAt)
      .map(p => p.id);
    setSelectedIds(prev => {
      const allSelected = eligibleIds.length > 0 && eligibleIds.every(id => prev.has(id));
      if (allSelected) return new Set();
      return new Set(eligibleIds);
    });
  };

  const handleMarkPaid = async () => {
    if (selectedIds.size === 0) return;
    setMarkingPaid(true);
    try {
      const r = await axios.post(`${API}/incharge/payouts/mark-paid`, {
        ids: Array.from(selectedIds),
      });
      const { marked, skipped, telegramSent, telegramFailures } = r.data;
      toast.success(
        `Marked ${marked} payout(s) as Paid${skipped ? ` · ${skipped} skipped (not in Confirmed status)` : ''} · Telegram ${telegramSent}/${marked} sent${telegramFailures ? ` · ${telegramFailures} failed` : ''}`,
        { duration: 7000 },
      );
      setSelectedIds(new Set());
      setMarkPaidOpen(false);
      fetchList();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to mark payouts as paid');
    } finally { setMarkingPaid(false); }
  };

  // Fetch last digest-run summary so we can show a small badge below.
  const fetchDigestLastRun = useCallback(async () => {
    try {
      const r = await axios.get(`${API}/incharge/payouts/digest-last-run`);
      setDigestLastRun(r.data || null);
    } catch { /* harmless */ }
  }, []);
  useEffect(() => { fetchDigestLastRun(); }, [fetchDigestLastRun]);

  const openDigestPreview = async () => {
    setDigestOpen(true);
    setDigestLoading(true);
    setDigestPreview(null);
    try {
      const r = await axios.get(`${API}/incharge/payouts/digest-preview`);
      setDigestPreview(r.data);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to load preview');
      setDigestOpen(false);
    } finally { setDigestLoading(false); }
  };

  const handleSendDigest = async () => {
    if (!window.confirm('Send the weekly payout digest now to every promoter with a linked Telegram? This also fires automatically every Monday 9:30 AM IST.')) return;
    setDigestSending(true);
    try {
      const r = await axios.post(`${API}/incharge/payouts/send-weekly-digest`);
      const { sent, totalPromoters, skipped_no_content, failures } = r.data;
      toast.success(`Digest dispatched · sent=${sent}/${totalPromoters} · skipped (quiet week)=${skipped_no_content}`);
      if (failures?.length > 0) {
        toast.warning(`${failures.length} delivery failure(s) — check digest log`, { duration: 6000 });
      }
      fetchDigestLastRun();
      setDigestOpen(false);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to send digest');
    } finally { setDigestSending(false); }
  };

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
          <Button
            size="sm"
            variant="outline"
            className="border-sky-300 text-sky-700 hover:bg-sky-50"
            onClick={openDigestPreview}
            data-testid="weekly-digest-btn"
            title="Preview & send the weekly Telegram digest"
          >
            <MessageSquare className="w-4 h-4 mr-1.5" />Weekly Digest
          </Button>
        </div>
      </div>

      {/* Last digest run badge */}
      {digestLastRun?.ranAt && (
        <div className="text-[11px] text-muted-foreground -mt-2 flex items-center gap-2" data-testid="digest-last-run">
          <MessageSquare className="w-3 h-3" />
          Last digest: {digestLastRun.isoWeek}
          {' · '}sent {digestLastRun.sent}/{digestLastRun.totalPromoters}
          {digestLastRun.skipped_no_content > 0 && (
            <span> · {digestLastRun.skipped_no_content} skipped (quiet week)</span>
          )}
          {digestLastRun.failures?.length > 0 && (
            <span className="text-red-700"> · {digestLastRun.failures.length} failed</span>
          )}
          <span>· {formatDate(digestLastRun.ranAt)}</span>
        </div>
      )}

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
        <>
          {/* Bulk Mark-as-Paid toolbar — only shows when 1+ confirmed rows
              are selected. Sticky to the top of the viewport so it stays
              visible while the user scrolls through a long list. */}
          {selectedIds.size > 0 && (
            <div className="sticky top-0 z-10 -mx-2 px-2 py-2 bg-emerald-50 border border-emerald-200 rounded-md flex items-center justify-between shadow-sm" data-testid="bulk-paid-toolbar">
              <div className="text-sm">
                <span className="font-medium text-emerald-800">{selectedIds.size}</span>
                <span className="text-emerald-700"> payout(s) selected</span>
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="ghost" onClick={() => setSelectedIds(new Set())} data-testid="bulk-paid-clear">
                  Clear
                </Button>
                <Button
                  size="sm"
                  className="bg-emerald-600 hover:bg-emerald-700 text-white"
                  onClick={() => setMarkPaidOpen(true)}
                  data-testid="bulk-mark-paid-btn"
                >
                  <CheckCircle2 className="w-4 h-4 mr-1.5" />Mark as Paid
                </Button>
              </div>
            </div>
          )}

          <div className="bg-white rounded-lg border border-border overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-muted text-muted-foreground">
                <tr>
                  {/* Checkbox column — only meaningful when the row is
                      both Confirmed AND already sent to Accounts. Header
                      check toggles select-all of those eligible rows. */}
                  <th className="text-center px-3 py-2 font-medium w-10">
                    {visiblePayouts.some(p => p.status === 'manager_confirmed' && p.emailedToAccountsAt) && (
                      <input
                        type="checkbox"
                        className="cursor-pointer"
                        checked={
                          visiblePayouts
                            .filter(p => p.status === 'manager_confirmed' && p.emailedToAccountsAt)
                            .every(p => selectedIds.has(p.id))
                          && visiblePayouts.some(p => p.status === 'manager_confirmed' && p.emailedToAccountsAt)
                        }
                        onChange={() => toggleSelectAll(visiblePayouts)}
                        data-testid="select-all-confirmed"
                        title="Select all Sent-to-Accounts payouts on this page"
                      />
                    )}
                  </th>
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
                  const latest = p.paidAt || p.managerConfirmedAt || p.promoterClickedAt || p.uploadedAt;
                  // Eligibility for bulk Mark-as-Paid:
                  // Must be `manager_confirmed` AND already sent in an
                  // Accounts Excel export (the bank has the file).
                  const isSelectable = p.status === 'manager_confirmed' && p.emailedToAccountsAt;
                  const isSelected = selectedIds.has(p.id);
                  return (
                    <tr
                      key={p.id}
                      className={`border-t border-border ${isSelected ? 'bg-emerald-50/40' : ''}`}
                      data-testid={`incharge-payout-${p.id}`}
                    >
                      <td className="text-center px-3 py-2">
                        {isSelectable && (
                          <input
                            type="checkbox"
                            className="cursor-pointer"
                            checked={isSelected}
                            onChange={() => toggleSelect(p.id)}
                            data-testid={`select-payout-${p.id}`}
                          />
                        )}
                      </td>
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
                        {p.status === 'paid' && p.paidAt && (
                          <Badge className="bg-emerald-100 text-emerald-700 border-emerald-200 text-[10px]">
                            Paid {formatDate(p.paidAt)}
                          </Badge>
                        )}
                        {p.status === 'manager_confirmed' && p.emailedToAccountsAt && (
                          <Badge className="bg-sky-100 text-sky-700 border-sky-200 text-[10px]">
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
        </>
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

      {/* Weekly Digest preview + send dialog */}
      <Dialog open={digestOpen} onOpenChange={setDigestOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-sky-700">
              <MessageSquare className="w-5 h-5" />Weekly Payout Digest
            </DialogTitle>
            <DialogDescription>
              Sent every Monday 9:30 AM IST via Telegram to every promoter who has linked their account. Below is a preview using the most recent eligible promoter.
            </DialogDescription>
          </DialogHeader>
          {digestLoading ? (
            <div className="py-8 text-center"><Loader2 className="w-5 h-5 mx-auto animate-spin" /></div>
          ) : digestPreview ? (
            <div className="space-y-2">
              <div className="text-xs text-muted-foreground">
                Preview for: <span className="font-medium text-foreground">{digestPreview.promoter?.name}</span>
                {digestPreview.promoter?.storeName && <span> · {digestPreview.promoter.storeName}</span>}
                {!digestPreview.wouldSend && (
                  <span className="ml-2 text-amber-700">(Quiet week — would be skipped)</span>
                )}
              </div>
              <pre className="text-xs bg-muted/50 rounded p-3 max-h-96 overflow-auto whitespace-pre-wrap font-sans" data-testid="digest-preview-text">
                {digestPreview.text}
              </pre>
              {digestPreview.inlineKeyboard ? (
                <div className="text-[11px] text-sky-700 bg-sky-50 border border-sky-200 rounded px-2.5 py-1.5 flex items-center gap-1.5" data-testid="digest-deep-link-badge">
                  <Send className="w-3 h-3" />
                  Inline button attached: <span className="font-mono">🚀 Open Payouts</span> → <span className="truncate">{digestPreview.inlineKeyboard.inline_keyboard[0][0].url}</span>
                </div>
              ) : (
                <div className="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 rounded px-2.5 py-1.5">
                  Inline "Open Payouts" button NOT attached yet — app base URL unknown. Sending now will capture it automatically; the next digest will include the button.
                </div>
              )}
            </div>
          ) : null}
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setDigestOpen(false)} disabled={digestSending}>Close</Button>
            <Button
              onClick={handleSendDigest}
              disabled={digestSending || digestLoading}
              className="bg-sky-600 hover:bg-sky-700 text-white"
              data-testid="digest-send-now-btn"
            >
              {digestSending
                ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Sending…</>
                : <><Send className="w-4 h-4 mr-2" />Send Now to All</>}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Mark-as-Paid confirmation dialog */}
      <Dialog open={markPaidOpen} onOpenChange={setMarkPaidOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-emerald-700">
              <CheckCircle2 className="w-5 h-5" />Mark {selectedIds.size} payout(s) as Paid
            </DialogTitle>
            <DialogDescription>
              This will flip the selected payouts from Sent-to-Accounts → <span className="font-medium">Paid</span> and
              send a Telegram congrats message to each promoter (if they've linked Telegram).
              Only payouts already exported in an Accounts Excel are eligible — newly-confirmed
              payouts that haven't been sent to Accounts yet are silently skipped.
            </DialogDescription>
          </DialogHeader>
          <div className="bg-emerald-50 border border-emerald-200 rounded p-3 text-xs text-emerald-800 space-y-1">
            <div><span className="font-medium">Total selected:</span> {selectedIds.size}</div>
            <div>
              <span className="font-medium">Total amount:</span>{' '}
              {formatINR(visiblePayouts.filter(p => selectedIds.has(p.id)).reduce((s, p) => s + (p.amount || 0), 0))}
            </div>
          </div>
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setMarkPaidOpen(false)} disabled={markingPaid}>
              Cancel
            </Button>
            <Button
              onClick={handleMarkPaid}
              disabled={markingPaid}
              className="bg-emerald-600 hover:bg-emerald-700 text-white"
              data-testid="bulk-mark-paid-confirm-btn"
            >
              {markingPaid
                ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Marking…</>
                : <><CheckCircle2 className="w-4 h-4 mr-2" />Confirm — Mark as Paid</>}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
