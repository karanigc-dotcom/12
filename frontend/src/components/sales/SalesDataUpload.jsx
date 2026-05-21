import { useState, useRef, useCallback, useEffect } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
  Loader2, Upload, FileSpreadsheet, X, AlertTriangle, CheckCircle2,
  TrendingUp, Database, AlertCircle, RotateCw, Wand2, Copy,
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const formatINR = n => `₹${Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
const formatNum = n => Number(n || 0).toLocaleString('en-IN');

const formatDate = iso => {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleString('en-IN', {
      day: '2-digit', month: 'short', year: '2-digit',
      hour: '2-digit', minute: '2-digit',
    });
  } catch { return ''; }
};

export default function SalesDataUpload() {
  const fileRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [recentUploads, setRecentUploads] = useState([]);
  const [snapshot, setSnapshot] = useState(null);
  const [snapshotMonth, setSnapshotMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [snapshotLoading, setSnapshotLoading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [autoCreating, setAutoCreating] = useState(false);
  const [autoCreateResult, setAutoCreateResult] = useState(null);

  const role = (() => {
    try {
      const u = JSON.parse(localStorage.getItem('user') || '{}');
      return u.role || '';
    } catch { return ''; }
  })();
  const isAdmin = role === 'admin';

  const fetchRecent = useCallback(async () => {
    try {
      const r = await axios.get(`${API}/sales/recent-uploads?limit=10`);
      setRecentUploads(r.data.uploads || []);
    } catch {/* silent */}
  }, []);

  const fetchSnapshot = useCallback(async (month) => {
    setSnapshotLoading(true);
    try {
      const r = await axios.get(`${API}/sales/snapshot?month=${month}`);
      setSnapshot(r.data);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Snapshot fetch failed');
      setSnapshot(null);
    } finally {
      setSnapshotLoading(false);
    }
  }, []);

  useEffect(() => { fetchRecent(); fetchSnapshot(snapshotMonth); }, [fetchRecent, fetchSnapshot, snapshotMonth]);

  const doUpload = async (file) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      toast.error('Only .xlsx files are accepted');
      return;
    }
    setUploading(true);
    setResult(null);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const r = await axios.post(`${API}/sales/upload`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 600000,
      });
      setResult(r.data);
      toast.success(`Ingested ${formatNum(r.data.ingested)} rows from ${r.data.sheets.length} sheet(s)`);
      fetchRecent();
      if (r.data.months?.length) {
        const m = r.data.months[0];
        setSnapshotMonth(m);
        fetchSnapshot(m);
      }
    } catch (e) {
      toast.error(e.response?.data?.detail || e.message || 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  const onDrop = e => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) doUpload(file);
  };

  return (
    <div className="space-y-6" data-testid="sales-data-upload">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold flex items-center gap-2">
            <Database className="w-6 h-6" /> Sales Data Upload
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            Upload SAP-exported sales Excel daily — feeds live MIS dashboards + incentive calculation.
          </p>
        </div>
      </div>

      {/* Drag-drop zone */}
      <Card>
        <CardContent
          className={`p-8 border-2 border-dashed rounded-lg transition-colors ${
            dragOver ? 'border-primary bg-primary/5' : 'border-border'
          }`}
          onDragOver={e => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={onDrop}
        >
          <div className="flex flex-col items-center justify-center gap-3 py-6">
            <FileSpreadsheet className="w-12 h-12 text-muted-foreground" />
            <div className="text-center">
              <p className="font-medium">Drag & drop your sales Excel here</p>
              <p className="text-xs text-muted-foreground mt-1">
                Accepts multi-sheet .xlsx (MAR, APR, MAY, …). Auto-detects column drift.
              </p>
            </div>
            <input
              ref={fileRef}
              type="file"
              accept=".xlsx"
              className="hidden"
              onChange={e => doUpload(e.target.files?.[0])}
              data-testid="sales-upload-input"
            />
            <Button
              onClick={() => fileRef.current?.click()}
              disabled={uploading}
              data-testid="sales-upload-btn"
            >
              {uploading ? (
                <><Loader2 className="w-4 h-4 mr-2 animate-spin" /> Uploading (this may take 30–60s)…</>
              ) : (
                <><Upload className="w-4 h-4 mr-2" /> Choose file</>
              )}
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Upload result */}
      {result && (
        <Card data-testid="sales-upload-result">
          <CardContent className="p-6 space-y-4">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-5 h-5 text-emerald-600" />
              <h3 className="text-lg font-semibold">Upload complete</h3>
              <span className="text-xs text-muted-foreground">batch {result.uploadBatchId.slice(0, 8)}</span>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
              <Stat label="Total rows" value={formatNum(result.totalRows)} color="slate" />
              <Stat label="Ingested" value={formatNum(result.ingested)} color="emerald" />
              <Stat
                label="…with unknown promoter"
                value={formatNum(result.ingestedWithUnknownPromoter || 0)}
                color={result.ingestedWithUnknownPromoter ? 'amber' : 'gray'}
              />
              <Stat label="Returns" value={formatNum(result.skippedReturns)} color="blue" />
              <Stat label="Excluded" value={formatNum(result.skippedExcluded)} color="gray" />
              <Stat label="Errors" value={formatNum(result.errorRows)} color={result.errorRows ? 'amber' : 'gray'} />
            </div>

            {result.ingestedWithUnknownPromoter > 0 && (
              <div className="border border-amber-200 bg-amber-50/60 rounded-md px-3 py-2 text-xs text-amber-900" data-testid="ingested-unknown-promoter-hint">
                <span className="font-medium">{formatNum(result.ingestedWithUnknownPromoter)} sales saved with an unrecognised promoter login.</span>
                {' '}They're attributed to the store (so store MIS + manager incentive are accurate) — but per-promoter incentive is paused until you run <span className="font-medium">Auto-create masters</span> below. After that, all these rows are auto-linked to the new promoter user (no re-upload needed).
              </div>
            )}

            <div className="text-xs text-muted-foreground">
              Sheets processed: <span className="font-medium">{result.sheets.join(', ')}</span>{' '}
              · Months: <span className="font-medium">{result.months.join(', ') || '—'}</span>
            </div>

            {(result.unknownBranches?.length > 0 || result.unknownPromoters?.length > 0) && isAdmin && (
              <div className="border border-amber-200 bg-amber-50 rounded-md p-4 space-y-2" data-testid="auto-create-cta">
                <div className="flex items-start gap-2">
                  <Wand2 className="w-5 h-5 text-amber-700 mt-0.5" />
                  <div className="flex-1">
                    <p className="font-medium text-sm text-amber-900">Master data gap detected</p>
                    <p className="text-xs text-amber-800 mt-1">
                      {result.unknownBranches.length} store(s) and {result.unknownPromoters.length} promoter login(s) from this Excel aren't in your master.
                      Click below to auto-create them — passwords will be shown ONCE.
                    </p>
                  </div>
                  <Button
                    size="sm"
                    onClick={autoCreateMasters}
                    disabled={autoCreating}
                    className="bg-amber-600 hover:bg-amber-700 text-white shrink-0"
                    data-testid="auto-create-btn"
                  >
                    {autoCreating ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Wand2 className="w-4 h-4 mr-2" />}
                    Auto-create masters
                  </Button>
                </div>
              </div>
            )}

            {autoCreateResult && (
              <div className="border border-emerald-200 bg-emerald-50 rounded-md p-4 space-y-3" data-testid="auto-create-result">
                <div className="flex items-start gap-2">
                  <CheckCircle2 className="w-5 h-5 text-emerald-700 mt-0.5" />
                  <div className="flex-1">
                    <p className="font-medium text-sm text-emerald-900">
                      Created {autoCreateResult.totals.storesCreated} store(s) + {autoCreateResult.totals.promotersCreated} promoter(s)
                    </p>
                    {(autoCreateResult.totals.storesSkipped + autoCreateResult.totals.promotersSkipped > 0) && (
                      <p className="text-xs text-emerald-800 mt-0.5">
                        Skipped {autoCreateResult.totals.storesSkipped} existing store(s) and {autoCreateResult.totals.promotersSkipped} existing promoter(s).
                      </p>
                    )}
                    {autoCreateResult.totals.backfilledSalesRows > 0 && (
                      <p className="text-xs text-emerald-800 mt-0.5" data-testid="backfilled-sales-rows">
                        Auto-linked <span className="font-medium">{formatNum(autoCreateResult.totals.backfilledSalesRows)}</span> existing sales rows to the new promoter accounts — per-promoter incentive will now compute for these in the next recalculation.
                      </p>
                    )}
                    <p className="text-xs text-red-700 mt-2 font-medium">
                      ⚠️ {autoCreateResult.warning}
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={downloadCredentialsCsv}
                    className="shrink-0"
                    data-testid="download-credentials-csv"
                  >
                    <Copy className="w-4 h-4 mr-2" />
                    Download passwords CSV
                  </Button>
                </div>
                <details className="text-xs">
                  <summary className="cursor-pointer text-emerald-800 hover:underline">
                    Show first 10 credentials inline
                  </summary>
                  <table className="w-full mt-2 text-xs">
                    <thead className="bg-emerald-100 text-emerald-900">
                      <tr>
                        <th className="text-left py-1 px-2">Login</th>
                        <th className="text-left py-1 px-2">Email</th>
                        <th className="text-left py-1 px-2">Password</th>
                        <th className="text-left py-1 px-2">Name</th>
                        <th className="text-left py-1 px-2">Store</th>
                      </tr>
                    </thead>
                    <tbody>
                      {autoCreateResult.createdPromoters.slice(0, 10).map(p => (
                        <tr key={p.loginCode} className="border-t border-emerald-100">
                          <td className="py-1 px-2 font-mono">{p.loginCode}</td>
                          <td className="py-1 px-2 font-mono">{p.email}</td>
                          <td className="py-1 px-2 font-mono">{p.password}</td>
                          <td className="py-1 px-2">{p.name || '—'}</td>
                          <td className="py-1 px-2">{p.storeId || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </details>
              </div>
            )}

            {result.unknownBranches?.length > 0 && (
              <UnknownPanel
                icon={AlertTriangle}
                title="Unknown branch codes"
                description="These branches are NOT in your store master. Add them to Admin → Stores, then re-upload."
                items={result.unknownBranches}
                color="amber"
              />
            )}

            {result.unknownPromoters?.length > 0 && (
              <UnknownPanel
                icon={AlertTriangle}
                title="Unknown promoter login codes"
                description="These promoter codes are in the Excel but no matching user exists. Create their accounts first."
                items={result.unknownPromoters}
                color="orange"
              />
            )}

            {result.errors?.length > 0 && (
              <details className="border rounded-md">
                <summary className="px-3 py-2 cursor-pointer text-sm font-medium bg-muted/50 flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 text-amber-600" />
                  {result.errors.length} error rows — click to inspect
                </summary>
                <div className="max-h-80 overflow-y-auto">
                  <table className="w-full text-xs">
                    <thead className="bg-muted/30 sticky top-0">
                      <tr>
                        <th className="text-left py-1.5 px-3 w-16">Sheet</th>
                        <th className="text-left py-1.5 px-3 w-16">Row</th>
                        <th className="text-left py-1.5 px-3 w-32">InvNo</th>
                        <th className="text-left py-1.5 px-3">Error</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.errors.map((e, i) => (
                        <tr key={i} className="border-t hover:bg-muted/20">
                          <td className="py-1 px-3 text-muted-foreground">{e.sheet}</td>
                          <td className="py-1 px-3 text-muted-foreground">{e.row}</td>
                          <td className="py-1 px-3 font-mono">{e.invNo || '—'}</td>
                          <td className="py-1 px-3 text-amber-700">{e.error}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            )}
          </CardContent>
        </Card>
      )}

      {/* Snapshot for selected month */}
      <Card>
        <CardContent className="p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold flex items-center gap-2">
              <TrendingUp className="w-5 h-5" /> Ingest snapshot
            </h3>
            <div className="flex items-center gap-2">
              <input
                type="month"
                value={snapshotMonth}
                onChange={e => setSnapshotMonth(e.target.value)}
                className="text-sm border rounded px-2 py-1"
                data-testid="snapshot-month"
              />
              <Button
                size="sm"
                variant="outline"
                onClick={() => fetchSnapshot(snapshotMonth)}
                disabled={snapshotLoading}
              >
                <RotateCw className={`w-3.5 h-3.5 ${snapshotLoading ? 'animate-spin' : ''}`} />
              </Button>
            </div>
          </div>

          {snapshot ? (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <SnapshotPanel title="Top brands" items={snapshot.byBrand} labelKey="brand" />
              <SnapshotPanel title="Categories" items={snapshot.byCategory} labelKey="category" />
              <SnapshotPanel title="Stores" items={snapshot.byStore} labelKey="storeName" />
            </div>
          ) : (
            <p className="text-sm text-muted-foreground italic">No data for {snapshotMonth} yet.</p>
          )}
        </CardContent>
      </Card>

      {/* Recent uploads audit */}
      <Card>
        <CardContent className="p-6">
          <h3 className="text-lg font-semibold mb-3">Recent uploads</h3>
          {recentUploads.length === 0 ? (
            <p className="text-sm text-muted-foreground italic">No uploads yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-muted/30">
                  <tr>
                    <th className="text-left py-2 px-3">When</th>
                    <th className="text-left py-2 px-3">By</th>
                    <th className="text-left py-2 px-3">File</th>
                    <th className="text-left py-2 px-3">Months</th>
                    <th className="text-right py-2 px-3">Rows</th>
                    <th className="text-right py-2 px-3">Ingested</th>
                    <th className="text-right py-2 px-3">Errors</th>
                  </tr>
                </thead>
                <tbody>
                  {recentUploads.map(u => (
                    <tr key={u.uploadBatchId} className="border-t" data-testid="recent-upload-row">
                      <td className="py-1.5 px-3 text-xs">{formatDate(u.uploadedAt)}</td>
                      <td className="py-1.5 px-3 text-xs">{u.uploadedByEmail || '—'}</td>
                      <td className="py-1.5 px-3 text-xs font-mono">{u.filename || '—'}</td>
                      <td className="py-1.5 px-3 text-xs">{(u.months || []).join(', ') || '—'}</td>
                      <td className="py-1.5 px-3 text-right">{formatNum(u.totalRows)}</td>
                      <td className="py-1.5 px-3 text-right text-emerald-700">{formatNum(u.ingested)}</td>
                      <td className="py-1.5 px-3 text-right">
                        {u.errorRows ? <Badge variant="outline" className="border-amber-400 text-amber-700">{formatNum(u.errorRows)}</Badge> : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

// ─── Small helpers ─────────────────────────────────────────────────

const COLORS = {
  slate: 'bg-slate-50 border-slate-200',
  emerald: 'bg-emerald-50 border-emerald-200 text-emerald-700',
  blue: 'bg-blue-50 border-blue-200 text-blue-700',
  gray: 'bg-gray-50 border-gray-200',
  amber: 'bg-amber-50 border-amber-200 text-amber-700',
  orange: 'bg-orange-50 border-orange-200 text-orange-700',
};

function Stat({ label, value, color = 'slate' }) {
  return (
    <div className={`rounded-md border p-3 ${COLORS[color]}`}>
      <p className="text-xs uppercase font-medium tracking-wide opacity-70">{label}</p>
      <p className="text-2xl font-semibold mt-1">{value}</p>
    </div>
  );
}

function UnknownPanel({ icon: Icon, title, description, items, color }) {
  return (
    <div className={`border rounded-md p-3 ${COLORS[color] || COLORS.amber}`}>
      <div className="flex items-start gap-2">
        <Icon className="w-4 h-4 mt-0.5" />
        <div className="flex-1">
          <p className="font-medium text-sm">{title} ({items.length})</p>
          <p className="text-xs mt-1 opacity-80">{description}</p>
          <div className="flex flex-wrap gap-1 mt-2">
            {items.slice(0, 30).map(it => (
              <Badge key={it} variant="outline" className="text-xs">{it}</Badge>
            ))}
            {items.length > 30 && <Badge variant="outline" className="text-xs">+{items.length - 30} more</Badge>}
          </div>
        </div>
      </div>
    </div>
  );
}

function SnapshotPanel({ title, items, labelKey }) {
  if (!items?.length) return (
    <div className="border rounded-md p-4">
      <p className="font-medium text-sm mb-2">{title}</p>
      <p className="text-xs text-muted-foreground italic">No data</p>
    </div>
  );
  return (
    <div className="border rounded-md p-4">
      <p className="font-medium text-sm mb-3">{title}</p>
      <div className="space-y-1.5 max-h-64 overflow-y-auto">
        {items.slice(0, 10).map((it, i) => (
          <div key={i} className="flex justify-between items-center text-xs">
            <span className="truncate flex-1 mr-2" title={it[labelKey]}>{it[labelKey] || '—'}</span>
            <span className="font-mono">{formatINR(it.salesValue)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
