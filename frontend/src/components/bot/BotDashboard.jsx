import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  LayoutDashboard, Zap, CheckCircle2, AlertCircle, MessageSquare, Bot, ChevronRight,
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const BotDashboard = () => {
  const [data, setData] = useState(null);

  useEffect(() => {
    const load = async () => {
      try {
        const { data } = await axios.get(`${API}/bot/dashboard`);
        setData(data);
      } catch (e) {
        // eslint-disable-next-line no-console
        console.debug('dashboard load failed', e?.message);
      }
    };
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, []);

  if (!data) return <div className="text-center py-12 text-muted-foreground text-sm">Loading…</div>;

  const running = data.botStatus && !['stopped', 'needs_login', 'session_expired'].includes(data.botStatus);

  return (
    <div className="space-y-4" data-testid="bot-dashboard-page">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><LayoutDashboard className="w-6 h-6 text-primary" />Bot Dashboard</h2>
        <p className="text-sm text-muted-foreground">Today's at-a-glance Instagram DM bot status.</p>
      </div>

      {/* Status pills row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        <Pill
          label="Bot status"
          value={running ? 'Running' : data.botStatus || 'stopped'}
          icon={running ? CheckCircle2 : AlertCircle}
          tone={running ? 'green' : 'amber'}
          testId="bot-dash-status"
        />
        <Pill
          label="Session"
          value={data.sessionExists ? 'Active' : 'Not linked'}
          icon={data.sessionExists ? CheckCircle2 : AlertCircle}
          tone={data.sessionExists ? 'green' : 'red'}
          testId="bot-dash-session"
        />
        <Pill
          label="Active rules"
          value={`${data.activeRules}/${data.totalRules}`}
          icon={Zap}
          tone="amber"
          testId="bot-dash-rules"
        />
        <Pill
          label="Replies today"
          value={data.todayReplied}
          icon={MessageSquare}
          tone="blue"
          testId="bot-dash-today"
          hint={`${data.todayRule} rule · ${data.todayAi} AI`}
        />
      </div>

      {/* Recent replies */}
      <Card>
        <CardHeader className="pb-3 flex flex-row items-center justify-between">
          <div>
            <CardTitle className="text-base">Recent replies</CardTitle>
            <CardDescription>Last 5 outbound messages — auto-refreshes every 15s.</CardDescription>
          </div>
          <Link to="/admin/bot/conversations" className="text-xs text-primary hover:underline flex items-center gap-1">View all<ChevronRight className="w-3 h-3" /></Link>
        </CardHeader>
        <CardContent>
          {data.recentReplies.length === 0 ? (
            <p className="text-center text-sm text-muted-foreground py-6">No replies yet today.</p>
          ) : (
            <ul className="divide-y" data-testid="bot-dash-recent">
              {data.recentReplies.map((r, i) => (
                <li key={i} className="py-2.5 text-sm">
                  <div className="flex items-center gap-2 mb-0.5">
                    <Badge variant="outline" className={r.source === 'rule' ? 'border-amber-300 text-amber-700' : 'border-purple-300 text-purple-700'}>
                      {r.source === 'rule' ? `rule · ${r.ruleName || '?'}` : 'GPT-5.2'}
                    </Badge>
                    <span className="text-xs text-muted-foreground">to @{r.senderId}</span>
                    <span className="text-[10px] text-muted-foreground ml-auto">{new Date(r.createdAt).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</span>
                  </div>
                  <p className="text-xs text-muted-foreground italic">↳ {r.inbound}</p>
                  <p className="text-sm">{r.reply}</p>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* Quick links */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
        <QuickLink to="/admin/bot/rules" label="Manage rules" icon={Zap} desc="Keyword triggers + template variables" />
        <QuickLink to="/admin/bot/simulator" label="Open simulator" icon={Bot} desc="Test reply pipeline" />
        <QuickLink to="/admin/bot/analytics" label="View analytics" icon={LayoutDashboard} desc="Weekly breakdowns" />
      </div>
    </div>
  );
};

const PILL_TONE = {
  green: 'border-green-200 bg-green-50 text-green-800',
  blue: 'border-blue-200 bg-blue-50 text-blue-800',
  amber: 'border-amber-200 bg-amber-50 text-amber-800',
  red: 'border-red-200 bg-red-50 text-red-800',
};
const Pill = ({ label, value, icon: Icon, tone, hint, testId }) => (
  <div className={`border rounded-md px-3 py-2 ${PILL_TONE[tone] || PILL_TONE.amber}`} data-testid={testId}>
    <div className="flex items-center gap-1 text-[10px] uppercase tracking-wider font-medium opacity-70">
      <Icon className="w-3 h-3" />{label}
    </div>
    <p className="text-xl font-bold leading-none mt-1.5">{value}</p>
    {hint && <p className="text-[10px] mt-1 opacity-70">{hint}</p>}
  </div>
);

const QuickLink = ({ to, label, icon: Icon, desc }) => (
  <Link to={to}>
    <Button variant="outline" className="w-full justify-start h-auto py-3">
      <div className="flex items-start gap-3 text-left">
        <Icon className="w-4 h-4 text-primary mt-0.5" />
        <div>
          <p className="font-semibold text-sm">{label}</p>
          <p className="text-xs text-muted-foreground font-normal">{desc}</p>
        </div>
      </div>
    </Button>
  </Link>
);

export default BotDashboard;
