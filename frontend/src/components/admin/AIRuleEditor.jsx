/**
 * AIRuleEditor — friendly button/dropdown-based editor for a single rule in
 * the AI Rule Import preview. Replaces the raw-JSON Textarea so non-technical
 * users can tweak rules without touching code.
 *
 * Designed around the 3 primary roles (Promoter / Store Manager / SM Mobile)
 * with secondary roles available behind a "+ More roles" expand.
 */
import { useEffect, useState, useRef } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Badge } from '@/components/ui/badge';
import { ChevronDown, ChevronUp, Plus, Trash2, User, Briefcase, Smartphone, Info, Loader2, BarChart3 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

// Primary roles shown at the top — `roleType` maps to the calc engine value
const PRIMARY_ROLES = [
  { key: 'promoterRate',           roleType: 'promoter',             label: 'Promoter',         icon: User,        color: 'bg-blue-50 border-blue-300 text-blue-900' },
  { key: 'managerRate',            roleType: 'store_manager',        label: 'Store Manager',    icon: Briefcase,   color: 'bg-purple-50 border-purple-300 text-purple-900' },
  { key: 'storeManagerMobileRate', roleType: 'store_manager_mobile', label: 'SM Mobile',        icon: Smartphone,  color: 'bg-pink-50 border-pink-300 text-pink-900' },
];
const SECONDARY_ROLES = [
  { key: 'billingExecutiveRate',      roleType: 'billing_executive',  label: 'Billing Executive' },
  { key: 'districtManagerRate',       roleType: 'district_manager',   label: 'District Manager (DM)' },
  { key: 'mobileDistrictManagerRate', roleType: 'mobile_dm',          label: 'Mobile DM' },
  { key: 'clusterManagerRate',        roleType: 'cluster_manager',    label: 'Cluster Manager' },
  { key: 'headRate',                  roleType: 'head',               label: 'Retail Head' },
  { key: 'promoterInchargeRate',      roleType: 'promoter_incharge',  label: 'Promoter Incharge' },
  { key: 'storeStaffRate',            roleType: 'store_staff',        label: 'Store Staff' },
];

const INCENTIVE_TYPES = [
  { value: 'per_unit',          label: 'Flat ₹ per unit sold',                hint: 'Simple: every qualifying unit pays a fixed ₹ amount' },
  { value: 'percent_sales',     label: '% of sales value',                    hint: 'Pays a % of the bill amount' },
  { value: 'percent_taxable',   label: '% of taxable value',                  hint: 'Pays a % of TaxableValue (pre-tax). Used for EOL 0.5%, Critical EOL 1.5%, Extended Warranty.' },
  { value: 'profit_flat',       label: 'Flat ₹ per unit (only if profit > 0)', hint: 'Pays a fixed ₹ only when the unit was sold above cost' },
  { value: 'profit_percent',    label: '% of profit',                          hint: 'Pays a % of (sales − cost). See "Profit baseline" below.' },
  { value: 'slab_units',        label: 'Slabs by units sold',                  hint: 'e.g. 50 units → ₹2,500 · 100 units → ₹10,000' },
  { value: 'slab_profit',       label: 'Slabs by profit earned',               hint: 'e.g. ₹50,000 profit → ₹5,000 bonus · ₹1L → ₹15,000' },
  { value: 'slab_sales_value',  label: 'Slabs by line salesValue',             hint: 'Per-unit payout depends on the line\u2019s salesValue. e.g. <₹15k → ₹100, ≥₹15k → ₹150 (JBL / Havells WP / Inverter pattern).' },
];

const BASELINES = [
  { value: 'mop6',         label: 'MOP6 — cost basis (recommended)' },
  { value: 'mop4',         label: 'MOP4' },
  { value: 'mop3',         label: 'MOP3 / dealer net' },
  { value: 'mop2',         label: 'MOP2' },
  { value: 'vspPrice',     label: 'VSP / list price' },
  { value: 'taxableValue', label: 'Taxable value (pre-tax)' },
];


function Tooltip({ text }) {
  return (
    <span title={text} className="cursor-help inline-block ml-1">
      <Info className="w-3 h-3 text-muted-foreground" />
    </span>
  );
}


export default function AIRuleEditor({ rule, month = '2026-03', onSave, onCancel }) {
  // ── Local state mirrors the rule object ─────────────────────────────
  const [name,          setName]          = useState(rule.name || '');
  const [cats,          setCats]          = useState(rule.categories?.[0] || rule.category || '');
  const [descs,         setDescs]         = useState((rule.productDescs || []).join(', '));
  const [brands,        setBrands]        = useState((rule.brands || []).join(', '));
  const [charDescs,     setCharDescs]     = useState((rule.charDescs || []).join(', '));
  const [eolFlagsIn,    setEolFlagsIn]    = useState(() => {
    const flags = new Set((rule.eolFlagsIn || []).map(f => String(f).toUpperCase()));
    return { E: flags.has('E'), P: flags.has('P'), N: flags.has('N') };
  });
  const [additive,      setAdditive]      = useState(!!rule.additive);
  const [incentiveType, setIncentiveType] = useState(rule.incentiveType || 'per_unit');
  const [profitBaseline, setProfitBaseline] = useState(rule.profitBaseline || 'mop6');

  const [rates, setRates] = useState(() => {
    const init = {};
    [...PRIMARY_ROLES, ...SECONDARY_ROLES].forEach(r => { init[r.key] = rule[r.key] ?? ''; });
    return init;
  });
  const [showMoreRoles, setShowMoreRoles] = useState(
    SECONDARY_ROLES.some(r => rule[r.key] != null && rule[r.key] !== ''),
  );

  const [slabs, setSlabs] = useState(() => (rule.slabs || []).map(s => ({
    minUnits: s.minUnits ?? s.minValue ?? '', payoutFlat: s.payoutFlat ?? '',
  })));

  const [capacityMinTons,    setCapacityMinTons]    = useState(rule.capacityMinTons ?? '');
  const [minVspPrice,        setMinVspPrice]        = useState(rule.minVspPrice ?? '');
  const [maxVspPrice,        setMaxVspPrice]        = useState(rule.maxVspPrice ?? '');
  const [excludeEol,         setExcludeEol]         = useState(!!rule.excludeEol);
  const [maxDiscountPercent, setMaxDiscountPercent] = useState(rule.maxDiscountPercent ?? '');
  const [priceAtVsp,         setPriceAtVsp]         = useState(rule.priceCondition === 'at_vsp');
  const [showAdvanced,       setShowAdvanced]       = useState(false);

  const [validFrom, setValidFrom] = useState(rule.validFrom || '');
  const [validTo,   setValidTo]   = useState(rule.validTo || '');
  const [active,    setActive]    = useState(rule.active !== false);

  // SAP taxonomy — for the category + productDesc pickers
  const [taxonomy, setTaxonomy] = useState({});
  useEffect(() => {
    axios.get(`${API}/admin/sales-taxonomy?month=${month}`)
      .then(r => setTaxonomy(r.data?.taxonomy || {}))
      .catch(() => {});
  }, [month]);
  const availableDescs = cats ? (taxonomy[cats] || []) : [];
  const isProfit = incentiveType === 'profit_flat' || incentiveType === 'profit_percent' || incentiveType === 'slab_profit';
  const isSlab = incentiveType === 'slab_units' || incentiveType === 'slab_profit' || incentiveType === 'slab_sales_value';
  const isSlabValue = incentiveType === 'slab_sales_value';
  const rateUnit = (incentiveType === 'percent_sales' || incentiveType === 'percent_taxable' || incentiveType === 'profit_percent') ? '%' : '₹/unit';

  // ── Live earnings preview (debounced) ───────────────────────────────
  const [previews, setPreviews] = useState({});       // { promoterRate: { totalAmount, affectedCount } }
  const [previewBusy, setPreviewBusy] = useState({}); // { promoterRate: true }
  const debounceRef = useRef(null);

  // Build a snapshot of the rule as it currently stands in the form
  const buildSnapshot = () => {
    const r = {
      incentiveType, profitBaseline, additive,
      category: cats || null,
      categories: cats ? [cats] : [],
      productDescs: descs.split(',').map(s => s.trim()).filter(Boolean),
      brands: brands.split(',').map(s => s.trim()).filter(Boolean),
      charDescs: charDescs.split(',').map(s => s.trim()).filter(Boolean),
      eolFlagsIn: Object.keys(eolFlagsIn).filter(k => eolFlagsIn[k]),
      capacityMinTons:    capacityMinTons === ''   ? null : parseFloat(capacityMinTons),
      minVspPrice:        minVspPrice === ''       ? null : parseFloat(minVspPrice),
      maxVspPrice:        maxVspPrice === ''       ? null : parseFloat(maxVspPrice),
      excludeEol,
      maxDiscountPercent: maxDiscountPercent === ''? null : parseFloat(maxDiscountPercent),
      priceCondition:     priceAtVsp ? 'at_vsp' : 'none',
      slabs: isSlab ? slabs.filter(s => s.minUnits !== '' && s.payoutFlat !== '')
                            .map(s => isSlabValue
                              ? ({ minValue: parseFloat(s.minUnits), payoutFlat: parseFloat(s.payoutFlat) })
                              : ({ minUnits: parseFloat(s.minUnits), payoutFlat: parseFloat(s.payoutFlat) })) : null,
      validFrom: validFrom || '2023-01-01',
      validTo:   validTo   || '2099-12-31',
      active: true,
    };
    [...PRIMARY_ROLES, ...SECONDARY_ROLES].forEach(role => {
      const v = rates[role.key];
      r[role.key] = (v === '' || v === null || v === undefined) ? null : parseFloat(v);
    });
    return r;
  };

  // Debounced fetch — runs ~600ms after any field stops changing
  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      const snap = buildSnapshot();
      const rolesWithRate = [...PRIMARY_ROLES, ...SECONDARY_ROLES].filter(role => {
        const v = snap[role.key];
        return typeof v === 'number' && v > 0;
      });
      if (!cats || rolesWithRate.length === 0) {
        setPreviews({});
        return;
      }
      // Fire each role's preview in parallel
      const fresh = {};
      const busy = {};
      rolesWithRate.forEach(r => { busy[r.key] = true; });
      setPreviewBusy(busy);
      await Promise.all(rolesWithRate.map(async role => {
        try {
          const r = await axios.post(`${API}/admin/incentive-rules/preview-earnings`, {
            rule: snap, month, roleType: role.roleType,
          });
          fresh[role.key] = r.data;
        } catch {
          fresh[role.key] = { totalAmount: 0, affectedCount: 0, error: true };
        }
      }));
      setPreviews(fresh);
      setPreviewBusy({});
    }, 600);
    return () => debounceRef.current && clearTimeout(debounceRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cats, descs, brands, charDescs, JSON.stringify(eolFlagsIn), additive,
      incentiveType, profitBaseline,
      JSON.stringify(rates), JSON.stringify(slabs),
      capacityMinTons, minVspPrice, maxVspPrice, excludeEol,
      maxDiscountPercent, priceAtVsp, validFrom, validTo, month]);

  // ── Multi-month simulation ──────────────────────────────────────────
  const [simBusy, setSimBusy] = useState(false);
  const [simResult, setSimResult] = useState(null);
  const simulateAcrossMonths = async () => {
    if (!cats) { return; }
    setSimBusy(true); setSimResult(null);
    try {
      const snap = buildSnapshot();
      const roles = [...PRIMARY_ROLES, ...SECONDARY_ROLES]
        .filter(role => typeof snap[role.key] === 'number' && snap[role.key] > 0)
        .map(role => role.roleType);
      if (roles.length === 0) { setSimBusy(false); return; }
      const r = await axios.post(`${API}/admin/incentive-rules/preview-earnings-multi-month`, {
        rule: snap, roleTypes: roles,
      });
      setSimResult(r.data);
    } catch (e) {
      setSimResult({ error: e.response?.data?.detail || 'Simulation failed' });
    } finally { setSimBusy(false); }
  };

  // ── Save / Cancel ──────────────────────────────────────────────────
  const save = () => {
    const out = { ...rule, name };
    out.categories   = cats ? [cats] : [];
    out.category     = cats || null;
    out.productDescs = descs.split(',').map(s => s.trim()).filter(Boolean);
    out.brands       = brands.split(',').map(s => s.trim()).filter(Boolean);
    out.charDescs    = charDescs.split(',').map(s => s.trim()).filter(Boolean);
    out.eolFlagsIn   = Object.keys(eolFlagsIn).filter(k => eolFlagsIn[k]);
    out.additive     = !!additive;
    out.incentiveType = incentiveType;
    if (isProfit) out.profitBaseline = profitBaseline;
    // per-role rates (only carry over the ones that are populated)
    [...PRIMARY_ROLES, ...SECONDARY_ROLES].forEach(r => {
      const v = rates[r.key];
      out[r.key] = (v === '' || v === null || v === undefined) ? null : parseFloat(v);
    });
    out.slabs = isSlab ? slabs
      .filter(s => s.minUnits !== '' && s.payoutFlat !== '')
      .map(s => isSlabValue
        ? ({ minValue: parseFloat(s.minUnits), payoutFlat: parseFloat(s.payoutFlat) })
        : ({ minUnits: parseFloat(s.minUnits), payoutFlat: parseFloat(s.payoutFlat) })) : null;
    out.capacityMinTons    = capacityMinTons === '' ? null : parseFloat(capacityMinTons);
    out.minVspPrice        = minVspPrice === ''     ? null : parseFloat(minVspPrice);
    out.maxVspPrice        = maxVspPrice === ''     ? null : parseFloat(maxVspPrice);
    out.excludeEol         = excludeEol;
    out.maxDiscountPercent = maxDiscountPercent === '' ? null : parseFloat(maxDiscountPercent);
    out.priceCondition     = priceAtVsp ? 'at_vsp' : (rule.priceCondition || 'none');
    out.validFrom = validFrom || rule.validFrom;
    out.validTo   = validTo   || rule.validTo;
    out.active    = active;
    onSave?.(out);
  };

  return (
    <Card className="border-blue-200 bg-blue-50/30" data-testid="ai-rule-editor">
      <CardContent className="p-5 space-y-5">

        {/* ── Header ──────────────────────────────────────── */}
        <div>
          <Label className="text-xs uppercase tracking-wide text-muted-foreground">Rule name</Label>
          <Input value={name} onChange={e => setName(e.target.value)} className="font-medium text-base" data-testid="aire-name" />
        </div>

        {/* ── WHO GETS PAID? ─────────────────────────────── */}
        <div>
          <h4 className="font-semibold text-sm mb-2">👥 Who gets paid?</h4>
          <p className="text-xs text-muted-foreground mb-3">Set the rate for each role that earns under this rule. Leave blank for roles that don't apply.</p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {PRIMARY_ROLES.map(r => {
              const Icon = r.icon;
              const v = rates[r.key];
              const isOn = v !== '' && v !== null && v !== undefined && !isNaN(parseFloat(v));
              const preview = previews[r.key];
              const busy = previewBusy[r.key];
              return (
                <div key={r.key} className={`border-2 rounded-md p-3 ${isOn ? r.color : 'bg-muted/20 border-muted'}`}>
                  <div className="flex items-center gap-2 mb-2">
                    <Icon className="w-4 h-4" />
                    <span className="font-medium text-sm">{r.label}</span>
                  </div>
                  <div className="flex items-baseline gap-1">
                    <Input
                      type="number" step="0.01"
                      value={v}
                      onChange={e => setRates({ ...rates, [r.key]: e.target.value })}
                      placeholder="—"
                      className="text-base font-medium"
                      data-testid={`aire-rate-${r.key}`}
                    />
                    <span className="text-xs text-muted-foreground whitespace-nowrap">{rateUnit}</span>
                  </div>
                  {/* Live earnings preview */}
                  {isOn && (
                    <div className="mt-2 text-[11px] font-medium" data-testid={`aire-preview-${r.key}`}>
                      {busy ? (
                        <span className="flex items-center gap-1 text-muted-foreground">
                          <Loader2 className="w-3 h-3 animate-spin"/> computing for {month}…
                        </span>
                      ) : preview ? (
                        <div className="space-y-0.5">
                          <div className="text-sm font-semibold">
                            ₹{preview.totalAmount?.toLocaleString('en-IN', {maximumFractionDigits: 0}) || 0}
                            <span className="text-[10px] font-normal text-muted-foreground"> total for {month}</span>
                          </div>
                          <div className="text-[10px] text-muted-foreground">
                            {preview.affectedCount || 0} {r.label.toLowerCase()}s affected · {preview.matchedSales || 0} sales matched
                          </div>
                        </div>
                      ) : (
                        <span className="text-[10px] text-muted-foreground">type a rate to see live earnings…</span>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          <button
            type="button"
            className="text-xs text-blue-600 hover:underline mt-2 flex items-center gap-1"
            onClick={() => setShowMoreRoles(!showMoreRoles)}
            data-testid="aire-toggle-secondary-roles"
          >
            {showMoreRoles ? <ChevronUp className="w-3 h-3"/> : <ChevronDown className="w-3 h-3"/>}
            {showMoreRoles ? 'Hide' : 'Show'} more roles (Cluster Manager · Retail Head · Promoter Incharge · Store Staff)
          </button>
          {showMoreRoles && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2">
              {SECONDARY_ROLES.map(r => {
                const preview = previews[r.key];
                const busy = previewBusy[r.key];
                return (
                <div key={r.key}>
                  <Label className="text-[10px] text-muted-foreground">{r.label}</Label>
                  <div className="flex items-baseline gap-1">
                    <Input
                      type="number" step="0.01"
                      value={rates[r.key]}
                      onChange={e => setRates({ ...rates, [r.key]: e.target.value })}
                      placeholder="—"
                      data-testid={`aire-rate-${r.key}`}
                    />
                    <span className="text-[10px] text-muted-foreground whitespace-nowrap">{rateUnit}</span>
                  </div>
                  {(busy || preview) && (
                    <div className="text-[10px] mt-1" data-testid={`aire-preview-${r.key}`}>
                      {busy ? (
                        <span className="text-muted-foreground"><Loader2 className="w-2.5 h-2.5 inline animate-spin"/> calc…</span>
                      ) : (
                        <span className="font-medium">₹{preview.totalAmount?.toLocaleString('en-IN', {maximumFractionDigits: 0})} · {preview.affectedCount} pax</span>
                      )}
                    </div>
                  )}
                </div>
              );})}
            </div>
          )}
        </div>

        {/* ── WHICH SALES? ───────────────────────────────── */}
        <div>
          <h4 className="font-semibold text-sm mb-2">📦 Which sales does this apply to?</h4>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <Label className="text-xs">Category</Label>
              <select
                className="w-full mt-1 border rounded-md px-2 py-2 text-sm bg-background"
                value={cats}
                onChange={e => setCats(e.target.value)}
                data-testid="aire-category"
              >
                <option value="">— Pick a category —</option>
                {Object.keys(taxonomy).sort().map(c => (
                  <option key={c} value={c}>{c} ({taxonomy[c].length} sub-types)</option>
                ))}
              </select>
            </div>
            <div>
              <Label className="text-xs">Product types (optional — leave empty for whole category)</Label>
              <Input
                value={descs}
                onChange={e => setDescs(e.target.value)}
                placeholder={availableDescs.slice(0, 3).join(', ') || 'e.g. AIR CONDITIONER'}
                data-testid="aire-productdescs"
              />
              {availableDescs.length > 0 && (
                <div className="text-[10px] text-muted-foreground mt-0.5">
                  Available: {availableDescs.slice(0, 6).join(' · ')}{availableDescs.length > 6 ? '…' : ''}
                </div>
              )}
            </div>
            <div className="md:col-span-2">
              <Label className="text-xs">Brands (optional — comma-separated)</Label>
              <Input value={brands} onChange={e => setBrands(e.target.value)} placeholder="HAIER, LG, SAMSUNG (blank = all brands)" data-testid="aire-brands" />
            </div>
            <div className="md:col-span-2">
              <Label className="text-xs flex items-center">
                Sub-types / CharDesc (optional)
                <Tooltip text="Narrows by SAP CharDesc — e.g. 'INVERTER SPLIT AC' vs 'WINDOW AC' inside the AIR CONDITIONER productDesc"/>
              </Label>
              <Input value={charDescs} onChange={e => setCharDescs(e.target.value)} placeholder="INVERTER SPLIT AC, WINDOW AC (blank = all sub-types)" data-testid="aire-chardescs" />
            </div>
            <div className="md:col-span-2">
              <Label className="text-xs flex items-center">
                EOL flag filter
                <Tooltip text="If checked, the rule fires ONLY when sale.eol matches one of the selected flags. E = End-of-Life, P = Promotion, N = Normal. Leave all unchecked to ignore EOL flags."/>
              </Label>
              <div className="flex items-center gap-3 mt-1 text-sm">
                {['E', 'P', 'N'].map(f => (
                  <label key={f} className="flex items-center gap-1.5 cursor-pointer" data-testid={`aire-eolflag-${f}`}>
                    <input
                      type="checkbox"
                      checked={!!eolFlagsIn[f]}
                      onChange={e => setEolFlagsIn({ ...eolFlagsIn, [f]: e.target.checked })}
                    />
                    <span className="font-mono">{f}</span>
                    <span className="text-[10px] text-muted-foreground">
                      ({f === 'E' ? 'EOL' : f === 'P' ? 'Promo' : 'Normal'})
                    </span>
                  </label>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* ── HOW IS IT CALCULATED? ──────────────────────── */}
        <div>
          <h4 className="font-semibold text-sm mb-2">🧮 How is the amount calculated?</h4>
          <div className="space-y-2">
            {INCENTIVE_TYPES.map(t => (
              <label key={t.value} className={`flex items-start gap-2 border rounded-md p-2 cursor-pointer ${incentiveType === t.value ? 'border-blue-500 bg-blue-50' : 'border-muted'}`} data-testid={`aire-type-${t.value}`}>
                <input
                  type="radio" name="incentiveType"
                  checked={incentiveType === t.value}
                  onChange={() => setIncentiveType(t.value)}
                  className="mt-1"
                />
                <div className="flex-1">
                  <div className="text-sm font-medium">{t.label}</div>
                  <div className="text-[11px] text-muted-foreground">{t.hint}</div>
                </div>
              </label>
            ))}
          </div>

          {isProfit && (
            <div className="mt-3 border rounded-md p-3 bg-amber-50 border-amber-200">
              <Label className="text-xs font-medium">Profit baseline (the cost field used in the math)</Label>
              <select
                className="w-full mt-1 border rounded-md px-2 py-1.5 text-sm bg-background"
                value={profitBaseline}
                onChange={e => setProfitBaseline(e.target.value)}
                data-testid="aire-profitbaseline"
              >
                {BASELINES.map(b => <option key={b.value} value={b.value}>{b.label}</option>)}
              </select>
              <div className="text-[11px] text-muted-foreground mt-1">
                profit = salesValue − ({profitBaseline} × qty). Negative profit pays ₹0 (never negative incentive).
              </div>
            </div>
          )}

          {isSlab && (
            <div className="mt-3 border rounded-md p-3">
              <div className="flex items-center justify-between mb-2">
                <Label className="text-xs font-medium">Slabs</Label>
                <Button size="sm" variant="outline" onClick={() => setSlabs([...slabs, { minUnits: '', payoutFlat: '' }])} data-testid="aire-addslab">
                  <Plus className="w-3 h-3 mr-1"/> Add slab
                </Button>
              </div>
              <div className="space-y-2">
                {slabs.length === 0 && <div className="text-xs text-muted-foreground italic">No slabs yet — click "Add slab"</div>}
                {slabs.map((s, i) => (
                  <div key={i} className="flex items-center gap-2 text-sm">
                    <span className="text-xs text-muted-foreground">When {incentiveType === 'slab_profit' ? '₹ profit' : (isSlabValue ? '₹ salesValue' : 'units')} ≥</span>
                    <Input
                      type="number"
                      value={s.minUnits}
                      onChange={e => setSlabs(slabs.map((x, j) => j === i ? { ...x, minUnits: e.target.value } : x))}
                      className="w-28"
                      data-testid={`aire-slab-min-${i}`}
                    />
                    <span className="text-xs text-muted-foreground">pay ₹</span>
                    <Input
                      type="number"
                      value={s.payoutFlat}
                      onChange={e => setSlabs(slabs.map((x, j) => j === i ? { ...x, payoutFlat: e.target.value } : x))}
                      className="w-32"
                      data-testid={`aire-slab-payout-${i}`}
                    />
                    <Button size="icon" variant="ghost" onClick={() => setSlabs(slabs.filter((_, j) => j !== i))}>
                      <Trash2 className="w-3 h-3 text-rose-600"/>
                    </Button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* ── CONDITIONS ─────────────────────────────────── */}
        <div>
          <h4 className="font-semibold text-sm mb-2">🚦 Conditions (sales that fail these are excluded)</h4>
          <div className="space-y-2 text-sm">
            <label className="flex items-center gap-2 cursor-pointer">
              <Switch checked={priceAtVsp} onCheckedChange={setPriceAtVsp} data-testid="aire-pricevsp"/>
              <span>Must be sold at VSP price (no discount allowed) <Tooltip text="Excludes any bill sold below the list/VSP price"/></span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <Switch checked={excludeEol} onCheckedChange={setExcludeEol} data-testid="aire-eol"/>
              <span>Exclude End-of-Life (EOL) stock <Tooltip text="Skips bills where eol='Y' in SAP"/></span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <Switch checked={additive} onCheckedChange={setAdditive} data-testid="aire-additive"/>
              <span>
                Additive (fires alongside other rules)
                <Tooltip text="When ON, this rule's payout is ADDED to whatever the primary rule already paid for the same sale. Use for EOL toppers (0.5% on every EOL line ON TOP of the AC ₹400) or Critical-EOL 1.5%. When OFF (default), the calc engine picks ONE best-matching rule per sale and skips the rest."/>
              </span>
            </label>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2 pt-1">
              <div>
                <Label className="text-[10px]">Min capacity (tons)</Label>
                <Input type="number" step="0.1" value={capacityMinTons} onChange={e => setCapacityMinTons(e.target.value)} placeholder="e.g. 1.5" data-testid="aire-capmin"/>
              </div>
              <div>
                <Label className="text-[10px]">Min VSP price (₹)</Label>
                <Input type="number" value={minVspPrice} onChange={e => setMinVspPrice(e.target.value)} placeholder="e.g. 30000" data-testid="aire-minvsp"/>
              </div>
              <div>
                <Label className="text-[10px]">Max VSP price (₹)</Label>
                <Input type="number" value={maxVspPrice} onChange={e => setMaxVspPrice(e.target.value)} placeholder="—" data-testid="aire-maxvsp"/>
              </div>
              <div>
                <Label className="text-[10px]">Max discount allowed (%)</Label>
                <Input type="number" step="0.1" value={maxDiscountPercent} onChange={e => setMaxDiscountPercent(e.target.value)} placeholder="e.g. 5" data-testid="aire-maxdisc"/>
              </div>
            </div>
          </div>
        </div>

        {/* ── VALIDITY ────────────────────────────────────── */}
        <div>
          <h4 className="font-semibold text-sm mb-2">📅 When is this rule active?</h4>
          <div className="grid grid-cols-3 gap-3 text-sm">
            <div>
              <Label className="text-xs">Valid from</Label>
              <Input type="date" value={validFrom} onChange={e => setValidFrom(e.target.value)} data-testid="aire-validfrom"/>
            </div>
            <div>
              <Label className="text-xs">Valid to</Label>
              <Input type="date" value={validTo} onChange={e => setValidTo(e.target.value)} data-testid="aire-validto"/>
            </div>
            <div className="flex items-center gap-2 mt-5">
              <Switch checked={active} onCheckedChange={setActive} data-testid="aire-active"/>
              <Label className="text-xs">{active ? 'Active' : 'Inactive'}</Label>
            </div>
          </div>
        </div>

        {/* ── Multi-month simulation ───────────────────────── */}
        <div className="border-t pt-3 -mx-1">
          <div className="flex items-center justify-between flex-wrap gap-2 mb-2">
            <div>
              <h4 className="font-semibold text-sm flex items-center gap-2">
                <BarChart3 className="w-4 h-4 text-emerald-600"/>
                Simulate across all months
              </h4>
              <p className="text-[11px] text-muted-foreground">Run these settings against every month of sales data — sanity-check before save.</p>
            </div>
            <Button size="sm" variant="outline" onClick={simulateAcrossMonths} disabled={simBusy || !cats} data-testid="aire-simulate-multi">
              {simBusy ? (<><Loader2 className="w-3 h-3 mr-1 animate-spin"/> Simulating…</>) : (<><BarChart3 className="w-3 h-3 mr-1"/> Simulate</>)}
            </Button>
          </div>

          {simResult?.error && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-md p-2">{simResult.error}</div>
          )}
          {simResult?.months?.length > 0 && (() => {
            const maxTotal = Math.max(...simResult.months.map(m => m.monthTotal || 0), 1);
            return (
              <div className="border rounded-md overflow-hidden">
                <table className="w-full text-xs">
                  <thead className="bg-muted/50">
                    <tr>
                      <th className="text-left px-3 py-1.5">Month</th>
                      {simResult.roles.map(role => (
                        <th key={role} className="text-right px-3 py-1.5 capitalize">
                          {role.replace(/_/g, ' ')}
                        </th>
                      ))}
                      <th className="text-right px-3 py-1.5">Total</th>
                      <th className="px-3 py-1.5 w-32">Trend</th>
                    </tr>
                  </thead>
                  <tbody>
                    {simResult.months.map(m => {
                      const barWidth = ((m.monthTotal || 0) / maxTotal * 100).toFixed(1);
                      return (
                        <tr key={m.month} className="border-t" data-testid={`sim-row-${m.month}`}>
                          <td className="px-3 py-1.5 font-medium">{m.month}</td>
                          {simResult.roles.map(role => {
                            const r = m.perRole?.[role] || {};
                            return (
                              <td key={role} className="text-right px-3 py-1.5">
                                <div className="font-medium">₹{Number(r.totalAmount || 0).toLocaleString('en-IN', {maximumFractionDigits: 0})}</div>
                                <div className="text-[10px] text-muted-foreground">{r.affectedCount || 0} pax</div>
                              </td>
                            );
                          })}
                          <td className="text-right px-3 py-1.5 font-semibold">₹{Number(m.monthTotal || 0).toLocaleString('en-IN', {maximumFractionDigits: 0})}</td>
                          <td className="px-3 py-1.5">
                            <div className="bg-muted h-3 rounded-sm overflow-hidden">
                              <div className="bg-emerald-500 h-full" style={{ width: `${barWidth}%` }}/>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                    <tr className="border-t bg-muted/30">
                      <td className="px-3 py-1.5 font-bold">Grand total</td>
                      {simResult.roles.map((_, i) => <td key={i}></td>)}
                      <td className="text-right px-3 py-1.5 font-bold">
                        ₹{Number(simResult.grandTotal || 0).toLocaleString('en-IN', {maximumFractionDigits: 0})}
                      </td>
                      <td></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            );
          })()}
        </div>

        {/* ── Advanced raw JSON peek (debugging) ─────────── */}
        <button
          type="button"
          onClick={() => setShowAdvanced(!showAdvanced)}
          className="text-[11px] text-muted-foreground underline"
          data-testid="aire-toggle-advanced"
        >
          {showAdvanced ? 'Hide' : 'Show'} raw rule JSON (advanced — read-only)
        </button>
        {showAdvanced && (
          <pre className="bg-slate-900 text-emerald-200 text-[10px] p-2 rounded-md overflow-x-auto max-h-48 overflow-y-auto">
{JSON.stringify(rule, null, 2)}
          </pre>
        )}

        {/* ── Actions ────────────────────────────────────── */}
        <div className="flex justify-end gap-2 pt-2 border-t">
          <Button variant="outline" onClick={onCancel} data-testid="aire-cancel">Cancel</Button>
          <Button onClick={save} disabled={!name || !cats} data-testid="aire-save">Save changes</Button>
        </div>

      </CardContent>
    </Card>
  );
}
