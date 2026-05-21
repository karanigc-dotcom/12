import { useState, useMemo } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const INCENTIVE_TYPES = [
  { value: 'per_unit',       label: 'Flat ₹ per unit' },
  { value: 'percent_sales',  label: '% of sales value' },
  { value: 'profit_flat',    label: 'Flat ₹ per unit (only if profit > 0)' },
  { value: 'profit_percent', label: '% of profit (salesValue − baseline)' },
  { value: 'slab_units',     label: 'Slab on cumulative units' },
  { value: 'slab_profit',    label: 'Slab on cumulative profit' },
];

const BASELINES = [
  { value: 'mop6',         label: 'MOP6 (100% populated in your SAP)' },
  { value: 'mop4',         label: 'MOP4' },
  { value: 'mop3',         label: 'MOP3' },
  { value: 'mop2',         label: 'MOP2' },
  { value: 'vspPrice',     label: 'VSP Price' },
  { value: 'taxableValue', label: 'Taxable Value' },
];

const ROLE_RATES = [
  { key: 'promoterRate',           label: 'Promoter' },
  { key: 'managerRate',            label: 'Store Manager' },
  { key: 'storeManagerMobileRate', label: 'Store Manager – Mobile' },
  { key: 'clusterManagerRate',     label: 'Cluster Manager' },
  { key: 'headRate',               label: 'Retail Head' },
  { key: 'promoterInchargeRate',   label: 'Promoter Incharge' },
  { key: 'storeStaffRate',         label: 'Store Staff' },
];

const GATE_LABELS = {
  productDesc:   'productDesc',
  brand:         'brand',
  capacity:      'capacity ≥ X tons',
  vspPriceBand:  'VSP price band',
  eol:           'EOL exclude',
  discount:      'max discount %',
  customerGroup: 'customer group exclude',
};

const ISSUE_LABELS = {
  EXPIRED:              'Date range expired for this month',
  NO_CATEGORIES:        'No categories set — would match every sale',
  UNKNOWN_CATEGORY:     "Category doesn't match SAP taxonomy",
  UNKNOWN_PRODUCT_DESC: "productDesc doesn't exist in SAP for that category",
  NO_RATE_AND_NO_SLABS: 'No rate or slabs — payout is always ₹0',
  ZERO_MATCH:           'Matches zero sales (see gate breakdown below)',
};


export default function RuleFixDialog({ rule, taxonomy, month, onClose, onApplied }) {
  // Filters
  const [cats,  setCats]  = useState(rule.suggestions?.categories?.[0] || rule.categories?.[0] || '');
  const [descs, setDescs] = useState((rule.suggestions?.productDescs || rule.productDescs || []).join(', '));
  const [brands, setBrands] = useState((rule.brands || []).join(', '));

  // Validity
  const [validFrom, setValidFrom] = useState(rule.validFrom || '');
  const [validTo,   setValidTo]   = useState(rule.suggestions?.validTo || rule.validTo || '');
  const [active,    setActive]    = useState(rule.active !== false);

  // Mechanism
  const [incentiveType, setIncentiveType] = useState(rule.incentiveType || 'per_unit');
  const [profitBaseline, setProfitBaseline] = useState(rule.profitBaseline || 'mop6');

  // Per-role rates
  const [rates, setRates] = useState(() => {
    const init = {};
    ROLE_RATES.forEach(r => { init[r.key] = rule[r.key] ?? ''; });
    return init;
  });

  // Gates
  const [capacityMinTons,    setCapacityMinTons]    = useState(rule.capacityMinTons ?? '');
  const [minVspPrice,        setMinVspPrice]        = useState(rule.minVspPrice ?? '');
  const [maxVspPrice,        setMaxVspPrice]        = useState(rule.maxVspPrice ?? '');
  const [excludeEol,         setExcludeEol]         = useState(!!rule.excludeEol);
  const [maxDiscountPercent, setMaxDiscountPercent] = useState(rule.maxDiscountPercent ?? '');

  const [busy, setBusy] = useState(false);

  const isProfitType = incentiveType === 'profit_flat' || incentiveType === 'profit_percent' || incentiveType === 'slab_profit';
  const availableDescs = cats ? (taxonomy[cats] || []) : [];

  const apply = async (alsoRecalc = false) => {
    try {
      setBusy(true);
      const body = {
        categories:   cats ? [cats] : [],
        productDescs: descs.split(',').map(s => s.trim()).filter(Boolean),
        brands:       brands.split(',').map(s => s.trim()).filter(Boolean),
        validFrom, validTo, active,
        incentiveType,
        profitBaseline: isProfitType ? profitBaseline : null,
        capacityMinTons:    capacityMinTons === '' ? null : parseFloat(capacityMinTons),
        minVspPrice:        minVspPrice === ''     ? null : parseFloat(minVspPrice),
        maxVspPrice:        maxVspPrice === ''     ? null : parseFloat(maxVspPrice),
        excludeEol,
        maxDiscountPercent: maxDiscountPercent === '' ? null : parseFloat(maxDiscountPercent),
      };
      ROLE_RATES.forEach(r => {
        const v = rates[r.key];
        body[r.key] = (v === '' || v === null || v === undefined) ? null : parseFloat(v);
      });
      // strip null values so we don't accidentally overwrite with null when the field was just left blank
      const clean = Object.fromEntries(Object.entries(body).filter(([_, v]) => v !== null && v !== undefined));
      // but DO keep cleared arrays so user can intentionally empty them
      clean.categories   = body.categories;
      clean.productDescs = body.productDescs;
      clean.brands       = body.brands;
      clean.excludeEol   = body.excludeEol;

      await axios.patch(`${API}/admin/incentive-rules/${rule.ruleId}/fix`, clean);
      toast.success(`Updated "${rule.ruleName}"`);

      if (alsoRecalc) {
        await axios.post(`${API}/admin/recalculate-incentives?month=${month}`);
        toast.success(`Recalculated ${month}`);
      }
      onApplied?.();
      onClose();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to apply fix');
    } finally { setBusy(false); }
  };

  const totalGateLoss = useMemo(
    () => Object.values(rule.gateLosses || {}).reduce((s, n) => s + n, 0),
    [rule.gateLosses],
  );

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid="rule-fix-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            Edit rule: {rule.ruleName}
            <Badge variant="outline" className="text-xs">{rule.applicableTo}</Badge>
            <Badge className="text-xs">{rule.matchedCount} sales matched in {month}</Badge>
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-5 text-sm">
          {/* Issues + gate-loss breakdown */}
          {(rule.issues?.length > 0 || totalGateLoss > 0) && (
            <div className="bg-amber-50 border border-amber-200 rounded-md p-3">
              {rule.issues?.map((i, idx) => (
                <div key={idx} className="text-xs text-amber-900">⚠ {ISSUE_LABELS[i.code] || i.code}</div>
              ))}
              {totalGateLoss > 0 && (
                <div className="text-xs text-amber-900 mt-2">
                  <strong>Rows lost on gates:</strong>{' '}
                  {Object.entries(rule.gateLosses)
                    .filter(([_, n]) => n > 0)
                    .map(([k, n]) => `${GATE_LABELS[k] || k}: ${n}`)
                    .join(' · ')}
                </div>
              )}
            </div>
          )}

          {/* SECTION 1: Filters */}
          <fieldset className="border rounded-md p-3">
            <legend className="text-xs font-semibold px-1">FILTERS — which sales rows does this rule see?</legend>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-2">
              <div>
                <Label className="text-xs">SAP Category</Label>
                <select className="w-full mt-1 border rounded-md px-2 py-1.5" value={cats} onChange={e => setCats(e.target.value)} data-testid="rfd-category">
                  <option value="">(none — all categories)</option>
                  {Object.keys(taxonomy).sort().map(c => (
                    <option key={c} value={c}>{c} ({taxonomy[c].length} sub-types)</option>
                  ))}
                </select>
              </div>
              <div>
                <Label className="text-xs">Product Descs (comma-sep, empty = whole category)</Label>
                <Input value={descs} onChange={e => setDescs(e.target.value)} placeholder={availableDescs.slice(0, 4).join(', ')} data-testid="rfd-productdescs"/>
                {availableDescs.length > 0 && (
                  <div className="text-[10px] text-muted-foreground mt-0.5">Available: {availableDescs.slice(0, 8).join(' · ')}{availableDescs.length > 8 ? '…' : ''}</div>
                )}
              </div>
              <div>
                <Label className="text-xs">Brands (comma-sep, empty = all brands)</Label>
                <Input value={brands} onChange={e => setBrands(e.target.value)} placeholder="HAIER, LG, SAMSUNG" data-testid="rfd-brands"/>
              </div>
            </div>
          </fieldset>

          {/* SECTION 2: Mechanism */}
          <fieldset className="border rounded-md p-3">
            <legend className="text-xs font-semibold px-1">PAYOUT MECHANISM — how is the ₹ amount computed?</legend>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-2">
              <div>
                <Label className="text-xs">Incentive Type</Label>
                <select className="w-full mt-1 border rounded-md px-2 py-1.5" value={incentiveType} onChange={e => setIncentiveType(e.target.value)} data-testid="rfd-incentivetype">
                  {INCENTIVE_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
                </select>
              </div>
              {isProfitType && (
                <div>
                  <Label className="text-xs">Profit Baseline (cost field)</Label>
                  <select className="w-full mt-1 border rounded-md px-2 py-1.5" value={profitBaseline} onChange={e => setProfitBaseline(e.target.value)} data-testid="rfd-profitbaseline">
                    {BASELINES.map(b => <option key={b.value} value={b.value}>{b.label}</option>)}
                  </select>
                  <div className="text-[10px] text-muted-foreground mt-0.5">profit = salesValue − ({profitBaseline} × qty)</div>
                </div>
              )}
            </div>

            <div className="mt-3">
              <Label className="text-xs">Per-role Rate {incentiveType.includes('percent') ? '(%)' : '(₹/unit)'}</Label>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-1">
                {ROLE_RATES.map(r => (
                  <div key={r.key}>
                    <Label className="text-[10px] text-muted-foreground">{r.label}</Label>
                    <Input
                      type="number" step="0.01"
                      value={rates[r.key]}
                      onChange={e => setRates({ ...rates, [r.key]: e.target.value })}
                      placeholder="—"
                      data-testid={`rfd-rate-${r.key}`}
                    />
                  </div>
                ))}
              </div>
              <div className="text-[10px] text-muted-foreground mt-1">Leave blank for roles that don't receive this incentive. At least one role must have a rate.</div>
            </div>
          </fieldset>

          {/* SECTION 3: Gates */}
          <fieldset className="border rounded-md p-3">
            <legend className="text-xs font-semibold px-1">GATES — exclude sales that fail these conditions</legend>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2">
              <div>
                <Label className="text-[10px]">Min capacity (tons)</Label>
                <Input type="number" step="0.1" value={capacityMinTons} onChange={e => setCapacityMinTons(e.target.value)} placeholder="e.g. 1.5" data-testid="rfd-capmin"/>
              </div>
              <div>
                <Label className="text-[10px]">Min VSP price (₹)</Label>
                <Input type="number" value={minVspPrice} onChange={e => setMinVspPrice(e.target.value)} placeholder="e.g. 30000" data-testid="rfd-minvsp"/>
              </div>
              <div>
                <Label className="text-[10px]">Max VSP price (₹)</Label>
                <Input type="number" value={maxVspPrice} onChange={e => setMaxVspPrice(e.target.value)} placeholder="—" data-testid="rfd-maxvsp"/>
              </div>
              <div>
                <Label className="text-[10px]">Max discount %</Label>
                <Input type="number" step="0.1" value={maxDiscountPercent} onChange={e => setMaxDiscountPercent(e.target.value)} placeholder="e.g. 5" data-testid="rfd-maxdisc"/>
              </div>
              <div className="col-span-2 md:col-span-1 flex items-center gap-2 mt-4">
                <Switch checked={excludeEol} onCheckedChange={setExcludeEol} data-testid="rfd-excludeeol"/>
                <Label className="text-xs">Exclude EOL stock</Label>
              </div>
            </div>
          </fieldset>

          {/* SECTION 4: Validity */}
          <fieldset className="border rounded-md p-3">
            <legend className="text-xs font-semibold px-1">VALIDITY</legend>
            <div className="grid grid-cols-3 gap-3 mt-2">
              <div>
                <Label className="text-xs">Valid From</Label>
                <Input type="date" value={validFrom} onChange={e => setValidFrom(e.target.value)} data-testid="rfd-validfrom"/>
              </div>
              <div>
                <Label className="text-xs">Valid To</Label>
                <Input type="date" value={validTo} onChange={e => setValidTo(e.target.value)} data-testid="rfd-validto"/>
              </div>
              <div className="flex items-center gap-2 mt-5">
                <Switch checked={active} onCheckedChange={setActive} data-testid="rfd-active"/>
                <Label className="text-xs">Active</Label>
              </div>
            </div>
          </fieldset>
        </div>

        <DialogFooter className="flex flex-wrap gap-2 sm:gap-2 sm:justify-end">
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button variant="outline" onClick={() => apply(false)} disabled={busy} data-testid="rfd-save">
            {busy ? 'Saving…' : 'Save'}
          </Button>
          <Button onClick={() => apply(true)} disabled={busy} data-testid="rfd-save-recalc">
            {busy ? 'Working…' : 'Save & Recalculate'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
