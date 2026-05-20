import { useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import {
  Database, Download, Upload, Send, Loader2, AlertTriangle, History,
  ShieldCheck, ArrowRightLeft,
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const formatNum = n => Number(n || 0).toLocaleString('en-IN');

export default function DbSnapshotManager() {
  const fileRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [audit, setAudit] = useState([]);
  const [importResult, setImportResult] = useState(null);
  const [pushTarget, setPushTarget] = useState('');
  const [pushToken, setPushToken] = useState('');

  const refreshAudit = useCallback(async () => {
    try {
      const r = await axios.get(`${API}/admin/db-snapshot/audit?limit=15`);
      setAudit(r.data.entries || []);
    } catch {/* silent */}
  }, []);

  useEffect(() => { refreshAudit(); }, [refreshAudit]);

  // ─── Export — download JSON ─────────────────────────────────────
  const exportSnapshot = async () => {
    setBusy(true);
    try {
      const r = await axios.get(`${API}/admin/db-snapshot/export`, { responseType: 'blob' });
      const url = URL.createObjectURL(new Blob([r.data], { type: 'application/json' }));
      const a = document.createElement('a');
      const fname = `db-snapshot-${new Date().toISOString().slice(0, 19).replace(/[T:]/g, '-')}.json`;
      a.href = url; a.download = fname; a.click();
      URL.revokeObjectURL(url);
      toast.success('Snapshot downloaded — verify counts then upload on the target environment.');
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Export failed');
    } finally { setBusy(false); }
  };

  // ─── Import file (manual upload path) ───────────────────────────
  const importFile = async (file, dryRun) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.json')) {
      toast.error('Upload must be a .json snapshot');
      return;
    }
    if (!dryRun && !window.confirm(
      'IMPORTANT — this will WIPE all preview operational data (sales, payouts, attendance, IG bot activity, sessions) AND replace ALL master records (stores, users, promoters, rules, targets) with the snapshot contents.\n\n' +
      'Your seed admin accounts WILL be removed if not in the snapshot. Continue?'
    )) return;

    setBusy(true);
    setImportResult(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const url = `${API}/admin/db-snapshot/import-file${dryRun ? '?dryRun=true' : ''}`;
      const r = await axios.post(url, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 180000,
      });
      setImportResult(r.data);
      if (dryRun) {
        toast.success('Dry-run complete — no changes made');
      } else {
        toast.success(`Applied: ${formatNum(r.data.totalInserted)} master rows inserted, ${formatNum(r.data.totalWiped)} rows wiped`);
        refreshAudit();
      }
    } catch (e) {
      const detail = e.response?.data?.detail;
      const msg = typeof detail === 'object' ? detail.message : detail || e.message;
      toast.error(msg, { duration: 12000 });
      console.error(e.response?.data || e);
    } finally { setBusy(false); }
  };

  // ─── Push to remote env ─────────────────────────────────────────
  const pushSnapshot = async (dryRun) => {
    if (!pushTarget.trim() || !pushToken.trim()) {
      toast.error('Provide both target URL and the target admin JWT');
      return;
    }
    if (!dryRun && !window.confirm(
      `Push THIS environment's master data to ${pushTarget}?\n\n` +
      'This will WIPE the target\'s operational + master data and replace it. Continue?'
    )) return;

    setBusy(true);
    setImportResult(null);
    try {
      const r = await axios.post(`${API}/admin/db-snapshot/push`, {
        targetUrl: pushTarget.trim(),
        targetToken: pushToken.trim(),
        dryRun,
      }, { timeout: 180000 });
      setImportResult(r.data.targetResult);
      toast.success(dryRun
        ? 'Dry-run push complete'
        : `Pushed ${Object.values(r.data.counts).reduce((a, b) => a + b, 0)} master rows to ${pushTarget}`);
      refreshAudit();
    } catch (e) {
      const detail = e.response?.data?.detail;
      const msg = typeof detail === 'object' ? (detail.message || JSON.stringify(detail).slice(0, 300)) : detail || e.message;
      toast.error(msg, { duration: 12000 });
      console.error(e.response?.data || e);
    } finally { setBusy(false); }
  };

  return (
    <div className="space-y-6" data-testid="db-snapshot-manager">
      <div>
        <h2 className="text-2xl font-semibold flex items-center gap-2">
          <Database className="w-6 h-6" /> DB Snapshot — Sync Production ⇄ Preview
        </h2>
        <p className="text-sm text-muted-foreground mt-1">
          Mirror master data (stores · users · promoters · targets · rules · brand master) between environments to validate end-to-end before going live.
        </p>
      </div>

      {/* Safety warning */}
      <Card className="border-amber-200 bg-amber-50">
        <CardContent className="p-4 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-amber-700 mt-0.5" />
          <div className="text-xs text-amber-900 space-y-1">
            <p className="font-medium">Importing on this environment will:</p>
            <ul className="list-disc list-inside ml-2 space-y-0.5">
              <li>WIPE all operational data — sales transactions, payouts, attendance, IG bot history, AI sessions, etc.</li>
              <li>REPLACE all master collections — stores, users (including your seed admin if not in snapshot!), promoters, rules, targets, brand master.</li>
              <li>Copy bcrypt password hashes — log into preview using your production credentials.</li>
            </ul>
            <p className="text-amber-700 mt-1">The receiving env refuses snapshots without at least one admin user so you can't lock yourself out.</p>
          </div>
        </CardContent>
      </Card>

      {/* Export — current env */}
      <Card>
        <CardContent className="p-6 space-y-3">
          <h3 className="font-medium flex items-center gap-2 text-sm">
            <Download className="w-4 h-4" /> Export from THIS environment
          </h3>
          <p className="text-xs text-muted-foreground">Downloads a JSON snapshot of master data only. Operational data (sales, payouts, bot activity) is NOT included.</p>
          <Button onClick={exportSnapshot} disabled={busy} data-testid="snapshot-export-btn">
            {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Download className="w-4 h-4 mr-2" />}
            Download snapshot JSON
          </Button>
        </CardContent>
      </Card>

      {/* Import — manual upload */}
      <Card>
        <CardContent className="p-6 space-y-3">
          <h3 className="font-medium flex items-center gap-2 text-sm">
            <Upload className="w-4 h-4" /> Import a snapshot file
          </h3>
          <p className="text-xs text-muted-foreground">Upload a previously-downloaded snapshot JSON to apply it on THIS environment.</p>
          <input ref={fileRef} type="file" accept=".json" className="hidden"
                 onChange={e => importFile(e.target.files?.[0], false)} data-testid="snapshot-file-input" />
          <div className="flex gap-2 flex-wrap">
            <Button onClick={() => fileRef.current?.click()} disabled={busy} data-testid="snapshot-import-btn">
              {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Upload className="w-4 h-4 mr-2" />}
              Apply snapshot
            </Button>
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => {
                const ip = document.createElement('input');
                ip.type = 'file'; ip.accept = '.json';
                ip.onchange = e => importFile(e.target.files?.[0], true);
                ip.click();
              }}
              data-testid="snapshot-import-dry-btn"
            >
              <ShieldCheck className="w-4 h-4 mr-2" /> Dry-run (no DB writes)
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Push to remote */}
      <Card>
        <CardContent className="p-6 space-y-3">
          <h3 className="font-medium flex items-center gap-2 text-sm">
            <ArrowRightLeft className="w-4 h-4" /> Push directly to another environment
          </h3>
          <p className="text-xs text-muted-foreground">
            Use from <span className="font-medium">production</span> to push master data to preview without ever touching a file. You'll need an admin JWT generated by the TARGET environment.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            <Input
              placeholder="https://your-preview.preview.emergentagent.com"
              value={pushTarget}
              onChange={e => setPushTarget(e.target.value)}
              data-testid="push-target-url"
            />
            <Input
              type="password"
              placeholder="Target admin JWT (login on the target env, copy from localStorage 'token')"
              value={pushToken}
              onChange={e => setPushToken(e.target.value)}
              data-testid="push-target-token"
            />
          </div>
          <div className="flex gap-2 flex-wrap">
            <Button onClick={() => pushSnapshot(false)} disabled={busy} data-testid="snapshot-push-btn">
              {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Send className="w-4 h-4 mr-2" />}
              Push to target
            </Button>
            <Button variant="outline" disabled={busy} onClick={() => pushSnapshot(true)} data-testid="snapshot-push-dry-btn">
              <ShieldCheck className="w-4 h-4 mr-2" /> Dry-run push
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Result panel */}
      {importResult && (
        <Card>
          <CardContent className="p-6 space-y-3" data-testid="snapshot-result">
            <h3 className="font-medium text-sm">Last result</h3>
            {importResult.dryRun && <Badge variant="outline" className="border-blue-300 text-blue-700">Dry-run only — DB unchanged</Badge>}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <p className="text-xs font-medium mb-1.5">Wiped from THIS env</p>
                <div className="border rounded-md max-h-60 overflow-y-auto">
                  <table className="w-full text-xs">
                    {Object.entries(importResult.wiped || {})
                      .filter(([, n]) => n > 0)
                      .sort((a, b) => b[1] - a[1])
                      .map(([col, n]) => (
                        <tr key={col} className="border-t first:border-0">
                          <td className="py-1 px-2 font-mono">{col}</td>
                          <td className="py-1 px-2 text-right text-red-700">−{formatNum(n)}</td>
                        </tr>
                      ))}
                  </table>
                </div>
              </div>
              <div>
                <p className="text-xs font-medium mb-1.5">Inserted from snapshot</p>
                <div className="border rounded-md max-h-60 overflow-y-auto">
                  <table className="w-full text-xs">
                    {Object.entries(importResult.inserted || {})
                      .filter(([, n]) => n > 0)
                      .sort((a, b) => b[1] - a[1])
                      .map(([col, n]) => (
                        <tr key={col} className="border-t first:border-0">
                          <td className="py-1 px-2 font-mono">{col}</td>
                          <td className="py-1 px-2 text-right text-emerald-700">+{formatNum(n)}</td>
                        </tr>
                      ))}
                  </table>
                </div>
              </div>
            </div>
            {importResult.snapshotExportedAt && (
              <p className="text-xs text-muted-foreground">
                Source snapshot exported {importResult.snapshotExportedAt} by {importResult.snapshotExportedBy}
              </p>
            )}
          </CardContent>
        </Card>
      )}

      {/* Audit log */}
      <Card>
        <CardContent className="p-6">
          <h3 className="font-medium flex items-center gap-2 text-sm mb-3">
            <History className="w-4 h-4" /> Recent snapshot activity
          </h3>
          {audit.length === 0 ? (
            <p className="text-xs text-muted-foreground italic">No snapshots yet.</p>
          ) : (
            <table className="w-full text-xs">
              <thead className="bg-muted/30">
                <tr>
                  <th className="text-left py-2 px-2">Direction</th>
                  <th className="text-left py-2 px-2">When</th>
                  <th className="text-left py-2 px-2">By</th>
                  <th className="text-left py-2 px-2">Target/Source</th>
                  <th className="text-right py-2 px-2">Inserted</th>
                </tr>
              </thead>
              <tbody>
                {audit.map(a => {
                  const when = a.importedAt || a.pushedAt;
                  const by = a.importedBy || a.pushedBy;
                  const totalInserted = a.inserted ? Object.values(a.inserted).reduce((s, n) => s + n, 0) : 0;
                  return (
                    <tr key={a.id} className="border-t" data-testid="audit-row">
                      <td className="py-1.5 px-2">
                        <Badge variant="outline" className={a.direction === 'outbound' ? 'border-blue-300 text-blue-700' : 'border-emerald-300 text-emerald-700'}>
                          {a.direction === 'outbound' ? 'PUSH' : 'IMPORT'}
                        </Badge>
                      </td>
                      <td className="py-1.5 px-2 text-muted-foreground">{when?.slice(0, 19).replace('T', ' ')}</td>
                      <td className="py-1.5 px-2">{by}</td>
                      <td className="py-1.5 px-2 font-mono text-muted-foreground">
                        {a.targetUrl || (a.snapshotMeta?.exportedByEmail || '—')}
                      </td>
                      <td className="py-1.5 px-2 text-right">{formatNum(totalInserted)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
