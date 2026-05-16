import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { BarChart3, AlertTriangle, Users, Zap, Sparkles, Clock } from 'lucide-react';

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
