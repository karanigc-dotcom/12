import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { BarChart3, AlertTriangle, Users, Zap, Sparkles, Clock, Target, Store, Timer } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const BotAnalytics = () => {
  const [data, setData] = useState(null);
  const [days, setDays] = useState(7);

  useEffect(() => {
    const load = async () => {
      try {
        const { data } = await axios.get(`${API}/bot/analytics?days=${days}`);
        setData(data);
      } catch (e) {
        // eslint-disable-next-line no-console
        console.debug('analytics load failed', e?.message);
      }
    };
    load();
  }, [days]);

  if (!data) return <div className="text-center py-12 text-muted-foreground text-sm">Loading…</div>;

  const total = data.totalReplied || 0;
  const rulePct = total ? Math.round((data.sourceBreakdown.rule / total) * 100) : 0;
  const aiPct = total ? 100 - rulePct : 0;
  const maxDaily = Math.max(1, ...data.daily.map((d) => d.replied));

  return (
    <div className="space-y-4" data-testid="bot-analytics-page">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-2"><BarChart3 className="w-6 h-6 text-blue-500" />Bot Analytics</h2>
          <p className="text-sm text-muted-foreground">Aggregated from live bot replies. Computed dynamically — no daily roll-up.</p>
        </div>
        <div className="flex gap-1 bg-muted rounded p-0.5">
          {[1, 7, 30].map((d) => (
            <button
              key={d}
              onClick={() => setDays(d)}
              className={`px-3 py-1 text-xs rounded transition-colors ${days === d ? 'bg-background shadow-sm font-medium' : 'text-muted-foreground hover:text-foreground'}`}
              data-testid={`bot-analytics-range-${d}`}
            >{d === 1 ? '24h' : `${d}d`}</button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
        <Stat label="Total replied" value={data.totalReplied} icon={Zap} tone="green" testId="bot-analytics-total" />
        <Stat label="Rule-based" value={`${data.sourceBreakdown.rule} (${rulePct}%)`} icon={Zap} tone="amber" testId="bot-analytics-rule" />
        <Stat label="AI fallback" value={`${data.sourceBreakdown.ai} (${aiPct}%)`} icon={Sparkles} tone="purple" testId="bot-analytics-ai" />
        <Stat label="Unique senders" value={data.uniqueSenders} icon={Users} tone="blue" testId="bot-analytics-senders" />
        <Stat label="Errors" value={data.errorCount} icon={AlertTriangle} tone={data.errorCount > 0 ? 'red' : 'muted'} testId="bot-analytics-errors" />
      </div>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2">
            <Timer className="w-4 h-4 text-indigo-600" />Response time SLA
          </CardTitle>
          <CardDescription>
            Gap between consecutive bot replies in a thread = how fast the bot kept up with the live conversation. Target: under 30 minutes always; ideal: under 5 minutes.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {(() => {
            const sla = data.sla || { totalReplies: 0, onTarget: 0, acceptable: 0, breached: 0, breachedThreads: 0, compliancePct: 100, breachExamples: [] };
            if (!sla.totalReplies) {
              return <p className="text-center text-sm text-muted-foreground py-6">No bot replies in this window yet.</p>;
            }
            const onTargetPct = (sla.onTarget / sla.totalReplies) * 100;
            const acceptablePct = (sla.acceptable / sla.totalReplies) * 100;
            const breachedPct = (sla.breached / sla.totalReplies) * 100;
            return (
              <div className="space-y-4" data-testid="bot-analytics-sla">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                  <Stat label="Compliance" value={`${sla.compliancePct}%`} icon={Target} tone={sla.compliancePct >= 95 ? 'green' : sla.compliancePct >= 80 ? 'amber' : 'red'} testId="bot-sla-compliance" />
                  <Stat label="< 5 min" value={sla.onTarget} icon={Zap} tone="green" testId="bot-sla-on-target" />
                  <Stat label="5-30 min" value={sla.acceptable} icon={Clock} tone="amber" testId="bot-sla-acceptable" />
                  <Stat label="> 30 min breach" value={`${sla.breached} (${sla.breachedThreads}🧵)`} icon={AlertTriangle} tone={sla.breached ? 'red' : 'muted'} testId="bot-sla-breached" />
                </div>
                {/* Stacked progress bar */}
                <div className="space-y-1">
                  <div className="flex h-3 rounded overflow-hidden">
                    <div className="bg-emerald-500" style={{ width: `${onTargetPct}%` }} title={`${sla.onTarget} replies under 5 min`} />
                    <div className="bg-amber-400" style={{ width: `${acceptablePct}%` }} title={`${sla.acceptable} replies 5-30 min`} />
                    <div className="bg-red-500" style={{ width: `${breachedPct}%` }} title={`${sla.breached} replies over 30 min`} />
                  </div>
                  <div className="flex justify-between text-[11px] text-muted-foreground">
                    <span><span className="inline-block w-2 h-2 bg-emerald-500 rounded-full mr-1"></span>&lt; 5m ({Math.round(onTargetPct)}%)</span>
                    <span><span className="inline-block w-2 h-2 bg-amber-400 rounded-full mr-1"></span>5-30m ({Math.round(acceptablePct)}%)</span>
                    <span><span className="inline-block w-2 h-2 bg-red-500 rounded-full mr-1"></span>&gt; 30m ({Math.round(breachedPct)}%)</span>
                  </div>
                </div>
                {(sla.breachExamples || []).length > 0 && (
                  <div className="border-t pt-3">
                    <p className="text-xs font-medium mb-2 flex items-center gap-1 text-red-700">
                      <AlertTriangle className="w-3.5 h-3.5" />Recent breaches
                    </p>
                    <div className="space-y-1 max-h-56 overflow-y-auto" data-testid="bot-sla-breach-list">
                      {sla.breachExamples.map((b, idx) => (
                        <div key={`${b.threadId}-${b.at}-${idx}`} className="flex items-start gap-2 text-xs p-2 bg-red-50 border border-red-100 rounded">
                          <span className="font-semibold text-red-700 shrink-0">{b.gapMinutes}m</span>
                          <div className="flex-1 min-w-0">
                            <p className="font-medium truncate">@{b.username || '?'}</p>
                            <p className="text-muted-foreground truncate"><span className="text-foreground/70">in:</span> {b.customerMessage || '—'}</p>
                            <p className="text-muted-foreground truncate"><span className="text-foreground/70">out:</span> {b.botReply || '—'}</p>
                            <p className="text-[10px] text-muted-foreground/70">{new Date(b.at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</p>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })()}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2">
            <Target className="w-4 h-4 text-emerald-600" />Conversion to store contact
          </CardTitle>
          <CardDescription>
            % of customers who got the closing handoff (Maps + Call + WhatsApp) and stopped replying — assumed to have tapped one of the contact paths. The opposite ("engaged") = still chatting after the handoff.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {(() => {
            const conv = data.conversion || { handoffs: 0, converted: 0, engaged: 0, conversionRate: 0, byStore: [], unknownStoreHandoffs: 0 };
            if (!conv.handoffs) {
              return <p className="text-center text-sm text-muted-foreground py-6">No closing handoffs in this window yet.</p>;
            }
            return (
              <div className="space-y-4" data-testid="bot-analytics-conversion">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                  <Stat label="Handoffs sent" value={conv.handoffs} icon={Target} tone="blue" testId="bot-conv-handoffs" />
                  <Stat label="Converted" value={`${conv.converted} (${conv.conversionRate}%)`} icon={Target} tone="green" testId="bot-conv-converted" />
                  <Stat label="Still engaged" value={conv.engaged} icon={Users} tone="amber" testId="bot-conv-engaged" />
                  <Stat label="Per-store unmapped" value={conv.unknownStoreHandoffs} icon={Store} tone={conv.unknownStoreHandoffs ? 'muted' : 'muted'} testId="bot-conv-unmapped" />
                </div>
                {/* Stacked progress bar */}
                <div className="space-y-1">
                  <div className="flex h-3 rounded overflow-hidden">
                    <div className="bg-emerald-500" style={{ width: `${(conv.converted / conv.handoffs) * 100}%` }} />
                    <div className="bg-amber-400" style={{ width: `${(conv.engaged / conv.handoffs) * 100}%` }} />
                  </div>
                  <div className="flex justify-between text-[11px] text-muted-foreground">
                    <span><span className="inline-block w-2 h-2 bg-emerald-500 rounded-full mr-1"></span>Converted</span>
                    <span><span className="inline-block w-2 h-2 bg-amber-400 rounded-full mr-1"></span>Engaged</span>
                  </div>
                </div>
                {conv.byStore.length > 0 && (
                  <div className="border-t pt-3">
                    <p className="text-xs font-medium mb-2 flex items-center gap-1">
                      <Store className="w-3.5 h-3.5 text-muted-foreground" />Per-store breakdown
                    </p>
                    <div className="overflow-x-auto">
                      <table className="w-full text-xs" data-testid="bot-conv-by-store">
                        <thead>
                          <tr className="text-muted-foreground border-b">
                            <th className="text-left py-1.5 font-medium">Store</th>
                            <th className="text-right py-1.5 font-medium">Handoffs</th>
                            <th className="text-right py-1.5 font-medium">Converted</th>
                            <th className="text-right py-1.5 font-medium">Engaged</th>
                            <th className="text-right py-1.5 font-medium">Rate</th>
                          </tr>
                        </thead>
                        <tbody>
                          {conv.byStore.map((s) => (
                            <tr key={s.storeId} className="border-b last:border-b-0">
                              <td className="py-1.5">
                                <span className="font-medium">{s.storeName}</span>
                                <span className="text-muted-foreground ml-1">({s.storeId})</span>
                              </td>
                              <td className="text-right py-1.5">{s.handoffs}</td>
                              <td className="text-right py-1.5 text-emerald-700">{s.converted}</td>
                              <td className="text-right py-1.5 text-amber-700">{s.engaged}</td>
                              <td className="text-right py-1.5 font-semibold">{s.conversionRate}%</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            );
          })()}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2"><Clock className="w-4 h-4 text-blue-500" />Daily replies</CardTitle>
          <CardDescription>Avg response time: {data.avgResponseMs ? `${data.avgResponseMs} ms` : '—'}</CardDescription>
        </CardHeader>
        <CardContent>
          {data.daily.length === 0 ? (
            <p className="text-center text-sm text-muted-foreground py-6">No replies in this window.</p>
          ) : (
            <div className="space-y-1" data-testid="bot-analytics-daily">
              {data.daily.map((d) => (
                <div key={d.date} className="flex items-center gap-2 text-xs">
                  <span className="font-mono text-muted-foreground w-24 shrink-0">{d.date}</span>
                  <div className="flex-1 h-5 bg-muted rounded overflow-hidden">
                    <div
                      className="h-full bg-blue-500 transition-all"
                      style={{ width: `${(d.replied / maxDaily) * 100}%` }}
                    />
                  </div>
                  <span className="w-10 text-right font-medium">{d.replied}</span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Top matched rules</CardTitle>
          <CardDescription>Which rules are doing the heavy lifting.</CardDescription>
        </CardHeader>
        <CardContent>
          {data.topRules.length === 0 ? (
            <p className="text-center text-sm text-muted-foreground py-6">No rule-based replies yet.</p>
          ) : (
            <ul className="space-y-1" data-testid="bot-analytics-top-rules">
              {data.topRules.map((r) => (
                <li key={r.ruleName} className="flex items-center justify-between text-sm py-1">
                  <span className="font-medium">{r.ruleName}</span>
                  <Badge variant="secondary">{r.count}</Badge>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

const TONE = {
  green: 'border-green-200 bg-green-50 text-green-800',
  blue: 'border-blue-200 bg-blue-50 text-blue-800',
  amber: 'border-amber-200 bg-amber-50 text-amber-800',
  purple: 'border-purple-200 bg-purple-50 text-purple-800',
  red: 'border-red-200 bg-red-50 text-red-800',
  muted: 'border-border bg-muted/30 text-foreground',
};
const Stat = ({ label, value, icon: Icon, tone, testId }) => (
  <div className={`border rounded-md px-3 py-2 ${TONE[tone] || TONE.muted}`} data-testid={testId}>
    <div className="flex items-center gap-1 text-[10px] uppercase tracking-wider font-medium opacity-70">
      <Icon className="w-3 h-3" />{label}
    </div>
    <p className="text-lg font-bold leading-none mt-1.5">{value}</p>
  </div>
);

export default BotAnalytics;
