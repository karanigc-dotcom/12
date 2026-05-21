import { useState } from 'react';
import axios from 'axios';
import { useFetch } from '@/hooks/useFetch';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { toast } from 'sonner';
import { Activity, CheckCircle2, AlertTriangle, XCircle, Wrench, RefreshCw } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const SEVERITY = {
  green:  { icon: CheckCircle2, color: 'text-emerald-600', bg: 'bg-emerald-50 border-emerald-200', label: 'Healthy' },
  yellow: { icon: AlertTriangle, color: 'text-amber-600',   bg: 'bg-amber-50 border-amber-200',     label: 'Warning' },
  red:    { icon: XCircle,       color: 'text-rose-600',    bg: 'bg-rose-50 border-rose-200',       label: 'Broken' },
};

const ISSUE_LABELS = {
  EXPIRED:              'Date range expired for this month',
  NO_CATEGORIES:        'No categories set — would match every sale',
  UNKNOWN_CATEGORY:     'Category doesn\'t match SAP taxonomy',
  UNKNOWN_PRODUCT_DESC: 'productDesc doesn\'t exist in SAP for that category',
  NO_RATE_AND_NO_SLABS: 'No rate or slabs — payout is always ₹0',
  ZERO_MATCH:           'Matches zero sales (gates: capacity / price / EOL / target)',
  ALL_DISQUALIFIED:     'All sales rows disqualified by guards',
};

const SeverityChip = ({ severity }) => {
  const cfg = SEVERITY[severity] || SEVERITY.red;
  const Icon = cfg.icon;
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-xs font-medium ${cfg.bg} ${cfg.color}`}>
      <Icon className="w-3 h-3" /> {cfg.label}
    </span>
  );
};

const RuleFixDialog = ({ rule, taxonomy, month, onClose, onApplied }) => {
  const [cats, setCats]   = useState(rule.suggestions?.categories?.[0] || rule.categories?.[0] || '');
  const [descs, setDescs] = useState((rule.suggestions?.productDescs || rule.productDescs || []).join(', '));
  const [validFrom, setValidFrom] = useState(rule.validFrom || '');
  const [validTo,   setValidTo]   = useState(rule.suggestions?.validTo || rule.validTo || '');
  const [busy, setBusy] = useState(false);

  const apply = async () => {
    try {
      setBusy(true);
      const body = {
        categories:   cats ? [cats] : [],
        productDescs: descs.split(',').map(s => s.trim()).filter(Boolean),
        validFrom,
        validTo,
      };
      await axios.patch(`${API}/admin/incentive-rules/${rule.ruleId}/fix`, body);
      toast.success(`Updated "${rule.ruleName}"`);
      onApplied?.();
      onClose();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to apply fix');
    } finally {
      setBusy(false);
    }
  };

  const availableDescs = cats ? (taxonomy[cats] || []) : [];

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-lg" data-testid="rule-fix-dialog">
        <DialogHeader>
          <DialogTitle>Quick fix: {rule.ruleName}</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 text-sm">
          <div>
            <Label className="text-xs">SAP Category</Label>
            <select
              className="w-full mt-1 border rounded-md px-2 py-1.5"
              value={cats}
              onChange={e => setCats(e.target.value)}
              data-testid="rule-fix-category-select"
            >
              <option value="">(none — all categories)</option>
              {Object.keys(taxonomy).sort().map(c => (
                <option key={c} value={c}>{c} ({taxonomy[c].length} sub-types)</option>
              ))}
            </select>
          </div>

          <div>
            <Label className="text-xs">Product Descriptions (comma-separated, leave empty for whole category)</Label>
            <Input
              value={descs}
              onChange={e => setDescs(e.target.value)}
              placeholder={availableDescs.slice(0, 4).join(', ')}
              data-testid="rule-fix-productdescs-input"
            />
            {availableDescs.length > 0 && (
              <div className="text-[10px] text-muted-foreground mt-1">
                Available: {availableDescs.slice(0, 12).join(' · ')}{availableDescs.length > 12 ? '…' : ''}
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label className="text-xs">Valid From</Label>
              <Input type="date" value={validFrom} onChange={e => setValidFrom(e.target.value)} data-testid="rule-fix-validfrom" />
            </div>
            <div>
              <Label className="text-xs">Valid To</Label>
              <Input type="date" value={validTo} onChange={e => setValidTo(e.target.value)} data-testid="rule-fix-validto" />
            </div>
          </div>

          {rule.issues?.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 rounded-md p-2 text-xs text-amber-900">
              <strong>Issues detected ({month}):</strong>
              <ul className="list-disc ml-4 mt-1 space-y-0.5">
                {rule.issues.map((i, idx) => <li key={idx}>{ISSUE_LABELS[i.code] || i.code}</li>)}
              </ul>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={apply} disabled={busy} data-testid="rule-fix-apply-btn">
            {busy ? 'Applying…' : 'Apply & Save'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};


export default function RuleDiagnostics({ month }) {
  const [fixTarget, setFixTarget] = useState(null);
  const [busy, setBusy] = useState(false);

  const { data, refetch, isFetching } = useFetch(
    ['admin', 'rule-diagnostics', month],
    `/admin/incentive-rules/diagnostics?month=${month}`,
    { staleTime: 30_000 },
  );

  if (!data) {
    return (
      <Card>
        <CardContent className="py-6 text-center text-sm text-muted-foreground">
          Loading rule health…
        </CardContent>
      </Card>
    );
  }

  const { summary, rules = [], taxonomy = {} } = data;

  const handleAutoFixAll = async () => {
    if (!window.confirm(
      `Apply all suggested fixes for ${month}?\n\n` +
      `This will update categories, productDescs, and validTo on rules where ` +
      `the diagnostic engine has a confident suggestion. You can fine-tune ` +
      `individual rules afterwards.`,
    )) return;
    try {
      setBusy(true);
      const r = await axios.post(`${API}/admin/incentive-rules/diagnostics/auto-fix-all?month=${month}`);
      toast.success(`Auto-fixed ${r.data.fixed} rules`);
      refetch();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Auto-fix failed');
    } finally { setBusy(false); }
  };

  const handleRecalc = async () => {
    try {
      setBusy(true);
      await axios.post(`${API}/admin/recalculate-incentives?month=${month}`);
      toast.success(`Recalculated ${month}`);
      refetch();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Recalc failed');
    } finally { setBusy(false); }
  };

  return (
    <Card data-testid="rule-diagnostics-card">
      <CardHeader>
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Activity className="w-4 h-4 text-emerald-600" />
              Rule Health Diagnostics
            </CardTitle>
            <CardDescription className="text-xs">
              Why each rule is (or isn't) producing payouts for {month}. Click <em>Fix</em> on any unhealthy rule to remap its categories or extend its date range.
            </CardDescription>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs text-muted-foreground flex items-center gap-3 mr-2">
              <span className="flex items-center gap-1"><span className="inline-block w-2 h-2 rounded-full bg-emerald-500"/>{summary.green}</span>
              <span className="flex items-center gap-1"><span className="inline-block w-2 h-2 rounded-full bg-amber-500"/>{summary.yellow}</span>
              <span className="flex items-center gap-1"><span className="inline-block w-2 h-2 rounded-full bg-rose-500"/>{summary.red}</span>
            </span>
            <Button size="sm" variant="outline" onClick={() => refetch()} disabled={isFetching} data-testid="rule-diagnostics-refresh-btn">
              <RefreshCw className={`w-3 h-3 mr-1 ${isFetching ? 'animate-spin' : ''}`}/> Refresh
            </Button>
            <Button size="sm" variant="outline" onClick={handleAutoFixAll} disabled={busy} data-testid="rule-diagnostics-autofix-btn">
              <Wrench className="w-3 h-3 mr-1"/> Auto-fix all
            </Button>
            <Button size="sm" onClick={handleRecalc} disabled={busy} data-testid="rule-diagnostics-recalc-btn">
              <RefreshCw className="w-3 h-3 mr-1"/> Recalculate
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-2">
        {rules.length === 0 && (
          <p className="text-sm text-muted-foreground py-4 text-center">No incentive rules defined.</p>
        )}
        {rules.map((r) => {
          const cfg = SEVERITY[r.severity] || SEVERITY.red;
          return (
            <div
              key={r.ruleId}
              className={`flex items-start justify-between gap-3 border rounded-md p-3 ${cfg.bg}`}
              data-testid={`rule-diag-row-${r.ruleId}`}
            >
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <SeverityChip severity={r.severity} />
                  <span className="font-medium text-sm">{r.ruleName}</span>
                  <Badge variant="outline" className="text-[10px]">{r.applicableTo}</Badge>
                  <Badge variant="outline" className="text-[10px]">{r.incentiveType}</Badge>
                  {r.matchedCount > 0 ? (
                    <span className="text-[10px] text-emerald-700 font-medium">{r.matchedCount} sales matched</span>
                  ) : (
                    <span className="text-[10px] text-rose-700 font-medium">0 sales matched</span>
                  )}
                </div>
                <div className="text-[11px] text-muted-foreground mt-1 truncate">
                  {(r.categories?.length ? r.categories.join(', ') : '(no category)')}
                  {r.productDescs?.length ? ` · ${r.productDescs.join(', ')}` : ''}
                  {' · '}{r.validFrom} → {r.validTo}
                </div>
                {r.issues?.length > 0 && (
                  <ul className="mt-1.5 text-[11px] text-rose-900 list-disc ml-4 space-y-0.5">
                    {r.issues.slice(0, 3).map((iss, idx) => (
                      <li key={idx}>{ISSUE_LABELS[iss.code] || iss.code}</li>
                    ))}
                  </ul>
                )}
              </div>
              {r.issues?.length > 0 && (
                <Button size="sm" variant="outline" onClick={() => setFixTarget(r)} data-testid={`rule-diag-fix-${r.ruleId}`}>
                  <Wrench className="w-3 h-3 mr-1"/> Fix
                </Button>
              )}
            </div>
          );
        })}
      </CardContent>

      {fixTarget && (
        <RuleFixDialog
          rule={fixTarget}
          taxonomy={taxonomy}
          month={month}
          onClose={() => setFixTarget(null)}
          onApplied={refetch}
        />
      )}
    </Card>
  );
}
