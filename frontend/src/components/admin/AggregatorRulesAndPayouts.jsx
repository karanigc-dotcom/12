import { useState, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { Save, RefreshCw, Info, TrendingUp, Store, Smartphone, Sparkles, Zap } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const POOL_META = {
  smPool:          { label: 'Store Manager (SM)',         icon: Store,      tone: 'emerald', desc: '% of the store\'s NON-mobile promoter pool' },
  billingExecPool: { label: 'Billing Executive (BE)',     icon: TrendingUp, tone: 'sky',     desc: 'Paired with SM — the 10 % half of the same pool by default' },
  mobileSmPool:    { label: 'Mobile & IT SM',             icon: Smartphone, tone: 'violet',  desc: '% of the store\'s MOBILE-category promoter pool' },
  mobileDmPool:    { label: 'Mobile & IT DM',             icon: Smartphone, tone: 'violet',  desc: 'Same mobile pool, paid to the supervising DM' },
  dmPayout:        { label: 'District Manager (DM)',      icon: Sparkles,   tone: 'amber',   desc: 'Cross-store rollup — % of cluster total' },
  growthBonus:     { label: 'Growth bonus',               icon: TrendingUp, tone: 'rose',    desc: 'Flat bonus when YoY growth ≥ threshold' },
  solarPool:       { label: 'Solar Incentive',            icon: Zap,        tone: 'orange',  desc: 'Separate pool from Solar product sales' },
};

const POOL_ORDER = [
  'smPool', 'billingExecPool', 'mobileSmPool', 'mobileDmPool',
  'dmPayout', 'growthBonus', 'solarPool',
];

const PoolCard = ({ k, value, onChange }) => {
  const meta = POOL_META[k] || { label: k, icon: Sparkles, tone: 'slate' };
  const Icon = meta.icon;
  const v = value || {};
  const set = (patch) => onChange({ ...v, ...patch });
  // Discover the numeric pct field
  const pctField = ['percentOfPool', 'percentOfClusterPool', 'yoyThresholdPct', 'percentOfSolarSalesValue']
    .find(f => v[f] !== undefined);
  const pctLabel = ({
    percentOfPool: 'Share %',
    percentOfClusterPool: 'Share of cluster %',
    yoyThresholdPct: 'YoY threshold %',
    percentOfSolarSalesValue: '% of Solar sales',
  })[pctField] || 'Value';

  const toneRing = {
    emerald: 'ring-emerald-200 bg-emerald-50/40',
    sky:     'ring-sky-200 bg-sky-50/40',
    violet:  'ring-violet-200 bg-violet-50/40',
    amber:   'ring-amber-200 bg-amber-50/40',
    rose:    'ring-rose-200 bg-rose-50/40',
    orange:  'ring-orange-200 bg-orange-50/40',
    slate:   'ring-slate-200 bg-slate-50/40',
  }[meta.tone];

  return (
    <Card className={`ring-1 ${toneRing}`} data-testid={`agg-pool-${k}`}>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Icon className="w-4 h-4 text-muted-foreground" />
            <CardTitle className="text-base">{meta.label}</CardTitle>
            {v.enabled === false && <Badge variant="secondary" className="text-[10px]">disabled</Badge>}
          </div>
          <Switch
            checked={!!v.enabled}
            onCheckedChange={(c) => set({ enabled: c })}
            data-testid={`agg-${k}-enabled`}
          />
        </div>
        <p className="text-xs text-muted-foreground mt-0.5">{v.description || meta.desc}</p>
      </CardHeader>
      <CardContent className="space-y-3 pt-2">
        {pctField && (
          <div>
            <Label className="text-xs">{pctLabel}</Label>
            <div className="flex items-center gap-2">
              <Input
                type="number"
                step="0.1"
                value={v[pctField] ?? ''}
                onChange={(e) => set({ [pctField]: parseFloat(e.target.value) || 0 })}
                disabled={!v.enabled}
                className="max-w-[160px]"
                data-testid={`agg-${k}-pct`}
              />
              <span className="text-sm text-muted-foreground">%</span>
            </div>
          </div>
        )}
        {/* Categories filter — only for the pools where it makes sense */}
        {(v.excludeCategories !== undefined || v.includeCategories !== undefined) && (
          <div>
            <Label className="text-xs">
              {v.excludeCategories !== undefined ? 'Exclude categories' : 'Include only categories'}
            </Label>
            <Input
              value={(v.excludeCategories ?? v.includeCategories ?? []).join(', ')}
              onChange={(e) => {
                const list = e.target.value.split(',').map(s => s.trim().toUpperCase()).filter(Boolean);
                if (v.excludeCategories !== undefined) set({ excludeCategories: list });
                else set({ includeCategories: list });
              }}
              disabled={!v.enabled}
              placeholder="MOBILE & IT PRODUCTS, ..."
              data-testid={`agg-${k}-cats`}
            />
            <p className="text-[10px] text-muted-foreground mt-1">Comma-separated. Match is upper-cased.</p>
          </div>
        )}
        {/* DM payout type select */}
        {k === 'dmPayout' && (
          <div>
            <Label className="text-xs">Payout method</Label>
            <select
              className="w-full px-3 py-2 border border-border rounded-md text-sm"
              value={v.type || 'percent_of_cluster'}
              onChange={(e) => set({ type: e.target.value })}
              disabled={!v.enabled}
              data-testid={`agg-${k}-type`}
            >
              <option value="percent_of_cluster">% of cluster total</option>
              <option value="flat_per_store">Flat ₹ per active store</option>
            </select>
          </div>
        )}
        {/* Growth bonus flat */}
        {k === 'growthBonus' && (
          <div>
            <Label className="text-xs">Flat ₹ when threshold met</Label>
            <Input
              type="number"
              value={v.payoutFlat ?? ''}
              onChange={(e) => set({ payoutFlat: parseFloat(e.target.value) || 0 })}
              disabled={!v.enabled}
              className="max-w-[200px]"
              data-testid={`agg-${k}-flat`}
            />
          </div>
        )}
      </CardContent>
    </Card>
  );
};

const PayoutsTable = ({ rows }) => {
  if (!rows || rows.length === 0) {
    return <p className="text-sm text-muted-foreground italic py-6 text-center">No store payouts yet — run the recalc above.</p>;
  }
  const fmt = (n) => n ? `₹${Number(n).toLocaleString('en-IN', { maximumFractionDigits: 0 })}` : '—';
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" data-testid="role-payouts-table">
        <thead className="text-xs text-muted-foreground bg-muted/50">
          <tr>
            <th className="text-left px-3 py-2">Store</th>
            <th className="text-left px-3 py-2">SM</th>
            <th className="text-right px-3 py-2">SM share</th>
            <th className="text-left px-3 py-2">Billing Exec</th>
            <th className="text-right px-3 py-2">BE share</th>
            <th className="text-right px-3 py-2">Mobile SM</th>
            <th className="text-right px-3 py-2">Mobile DM</th>
            <th className="text-right px-3 py-2 font-semibold">Total</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.storeId} className="border-b border-border hover:bg-muted/30">
              <td className="px-3 py-2">
                <div className="font-medium">{r.storeId}</div>
                <div className="text-[10px] text-muted-foreground truncate max-w-[180px]">{r.storeName}</div>
              </td>
              <td className="px-3 py-2 text-xs">{r.beneficiaries?.smName || <span className="text-rose-500">not linked</span>}</td>
              <td className="px-3 py-2 text-right">{fmt(r.shares?.smShare)}</td>
              <td className="px-3 py-2 text-xs">{r.beneficiaries?.billingExecName || <span className="text-rose-500">not linked</span>}</td>
              <td className="px-3 py-2 text-right">{fmt(r.shares?.billingExecShare)}</td>
              <td className="px-3 py-2 text-right">{fmt(r.shares?.mobileSmShare)}</td>
              <td className="px-3 py-2 text-right">{fmt(r.shares?.mobileDmShare)}</td>
              <td className="px-3 py-2 text-right font-semibold">{fmt(r.total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

export default function AggregatorRulesAndPayouts() {
  const qc = useQueryClient();
  const today = new Date();
  const defaultMonth = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}`;
  const [month, setMonth] = useState(defaultMonth);
  const [draft, setDraft] = useState(null);

  const { data: rules } = useQuery({
    queryKey: ['aggregator-rules'],
    queryFn: async () => (await axios.get(`${API}/admin/aggregator-rules`)).data,
    staleTime: 30_000,
  });

  useEffect(() => { if (rules && !draft) setDraft(rules); }, [rules, draft]);

  const { data: payouts, isLoading: payoutsLoading } = useQuery({
    queryKey: ['role-payouts', month],
    queryFn: async () => (await axios.get(`${API}/admin/role-payouts/stores?month=${month}`)).data,
    staleTime: 10_000,
  });

  const saveMutation = useMutation({
    mutationFn: async (body) => (await axios.put(`${API}/admin/aggregator-rules`, body)).data,
    onSuccess: () => {
      toast.success('Aggregator rules saved');
      qc.invalidateQueries({ queryKey: ['aggregator-rules'] });
    },
    onError: (e) => toast.error(e?.response?.data?.detail || 'Save failed'),
  });

  const recalcMutation = useMutation({
    mutationFn: async () => (await axios.post(`${API}/admin/recalculate-role-payouts?month=${month}`)).data,
    onSuccess: (d) => {
      toast.success(`Recalculated · ${d.storesProcessed} stores · ₹${(d.grandTotal||0).toLocaleString('en-IN')}`);
      qc.invalidateQueries({ queryKey: ['role-payouts', month] });
    },
    onError: (e) => toast.error(e?.response?.data?.detail || 'Recalc failed'),
  });

  if (!rules || !draft) {
    return <div className="p-6 text-sm text-muted-foreground">Loading aggregator rules…</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Role Aggregator</h1>
          <p className="text-sm text-muted-foreground">
            Rolls up promoter incentives into Store Manager · Billing Exec · Mobile SM/DM funds.
            All math driven by editable rules below — saved values apply on the next recalc.
          </p>
        </div>
        <Badge variant="outline" className="self-start">v{draft.version || 1}</Badge>
      </div>

      <Tabs defaultValue="rules" className="space-y-4" data-testid="role-aggregator-tabs">
        <TabsList>
          <TabsTrigger value="rules" data-testid="tab-rules">Rules</TabsTrigger>
          <TabsTrigger value="payouts" data-testid="tab-payouts">Payouts</TabsTrigger>
        </TabsList>

        {/* ── Rules tab ─────────────────────────────────────────────── */}
        <TabsContent value="rules" className="space-y-4">
          <div className="bg-blue-50 border border-blue-200 rounded-md p-3 flex gap-2 text-sm" data-testid="agg-info-banner">
            <Info className="w-4 h-4 text-blue-600 flex-shrink-0 mt-0.5" />
            <div className="text-blue-900">
              <strong>SM 90 / BE 10</strong> and <strong>Mobile SM 50 / DM 50</strong> are enabled by default.
              <strong> Growth bonus</strong>, <strong>Solar pool</strong>, and the cross-store <strong>DM payout</strong> are disabled
              until you confirm the exact formula — toggle them ON to start including them.
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {POOL_ORDER.map((k) => (
              <PoolCard
                key={k}
                k={k}
                value={draft[k]}
                onChange={(v) => setDraft({ ...draft, [k]: v })}
              />
            ))}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setDraft(rules)} data-testid="agg-reset-btn">Reset</Button>
            <Button
              onClick={() => saveMutation.mutate(draft)}
              disabled={saveMutation.isPending}
              data-testid="agg-save-btn"
            >
              <Save className="w-4 h-4 mr-2" />
              {saveMutation.isPending ? 'Saving…' : 'Save Rules'}
            </Button>
          </div>
        </TabsContent>

        {/* ── Payouts tab ───────────────────────────────────────────── */}
        <TabsContent value="payouts" className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <Label className="text-sm">Month</Label>
            <Input
              type="month"
              value={month}
              onChange={(e) => setMonth(e.target.value)}
              className="max-w-[200px]"
              data-testid="agg-month"
            />
            <Button
              variant="outline"
              onClick={() => recalcMutation.mutate()}
              disabled={recalcMutation.isPending}
              data-testid="agg-recalc-btn"
            >
              <RefreshCw className={`w-4 h-4 mr-2 ${recalcMutation.isPending ? 'animate-spin' : ''}`} />
              {recalcMutation.isPending ? 'Recalculating…' : 'Recalculate Role Payouts'}
            </Button>
            {payouts && (
              <div className="ml-auto text-sm">
                <span className="text-muted-foreground">Grand Total: </span>
                <span className="font-semibold">₹{(payouts.grandTotal || 0).toLocaleString('en-IN')}</span>
                <span className="text-muted-foreground"> · {payouts.storeCount || 0} stores</span>
              </div>
            )}
          </div>

          {payoutsLoading ? (
            <div className="text-sm text-muted-foreground py-6 text-center">Loading payouts…</div>
          ) : (
            <PayoutsTable rows={payouts?.rows || []} />
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
