import { useState } from 'react';
import axios from 'axios';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Badge } from '@/components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { useConfirm } from '@/hooks/useConfirm';
import { toast } from 'sonner';
import { Send, Link2, Trash2, Copy, AlertCircle, CheckCircle2 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const TONE_CLASSES = {
  green: 'border-green-200 bg-green-50 text-green-800',
  red: 'border-red-200 bg-red-50 text-red-800',
  amber: 'border-amber-200 bg-amber-50 text-amber-800',
  muted: 'border-border bg-muted/30 text-foreground',
};

const SummaryStat = ({ label, value, tone = 'muted', hint, testId, active, onClick }) => {
  const base = `border rounded-md px-3 py-2 ${TONE_CLASSES[tone]}`;
  const interactive = onClick
    ? `cursor-pointer transition-all hover:shadow-sm hover:scale-[1.02] ${active ? 'ring-2 ring-primary ring-offset-1' : ''}`
    : '';
  return (
    <div className={`${base} ${interactive}`} data-testid={testId} onClick={onClick} role={onClick ? 'button' : undefined}>
      <p className="text-[10px] uppercase tracking-wider font-medium opacity-70">{label}</p>
      <p className="text-2xl font-bold leading-none mt-1">{value}</p>
      {hint && <p className="text-[10px] mt-1 opacity-70">{hint}</p>}
    </div>
  );
};

const TelegramSettings = () => {
  const qc = useQueryClient();
  const { confirm, ConfirmDialog } = useConfirm();

  const { data: config } = useQuery({
    queryKey: ['telegram', 'config'],
    queryFn: async () => (await axios.get(`${API}/telegram/config`)).data,
  });
  const { data: linked = [] } = useQuery({
    queryKey: ['telegram', 'users'],
    queryFn: async () => (await axios.get(`${API}/telegram/users`)).data,
    refetchInterval: 15_000,
  });
  const { data: users = [] } = useQuery({
    queryKey: ['admin', 'users-list'],
    queryFn: async () => (await axios.get(`${API}/admin/users`)).data,
  });
  const { data: deliveries = [] } = useQuery({
    queryKey: ['telegram', 'deliveries'],
    queryFn: async () => (await axios.get(`${API}/telegram/deliveries?limit=30`)).data,
    refetchInterval: 30_000,
  });
  const { data: summary } = useQuery({
    queryKey: ['telegram', 'summary'],
    queryFn: async () => (await axios.get(`${API}/telegram/summary`)).data,
    refetchInterval: 30_000,
  });

  const [linkDialog, setLinkDialog] = useState(null);
  const [search, setSearch] = useState('');
  const [deliveryFilter, setDeliveryFilter] = useState('all'); // all | sent | failed | suppressed

  const updateConfig = async (patch) => {
    const r = await axios.post(`${API}/telegram/config`, patch);
    qc.setQueryData(['telegram', 'config'], r.data);
    toast.success('Settings saved');
  };

  const issueLinkCode = async (user) => {
    try {
      const { data } = await axios.post(`${API}/telegram/link-code`, { userId: user.id });
      setLinkDialog({ user, ...data });
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  const unlink = async (userId, email) => {
    const ok = await confirm('Unlink Telegram?', `Stop sending Telegram alerts to ${email}?`);
    if (!ok) return;
    await axios.delete(`${API}/telegram/users/${userId}`);
    toast.success('Unlinked');
    qc.invalidateQueries({ queryKey: ['telegram', 'users'] });
  };

  const sendTest = async (userId) => {
    const { data } = await axios.post(`${API}/telegram/test`, { userId });
    if (data.sent) toast.success('Test alert sent');
    else toast.error('Failed — user may not have linked yet');
    qc.invalidateQueries({ queryKey: ['telegram', 'deliveries'] });
  };

  const [sendingMe, setSendingMe] = useState(false);
  const sendTestToMe = async () => {
    setSendingMe(true);
    try {
      const { data } = await axios.post(`${API}/telegram/test/me`);
      if (data.sent) toast.success('Test alert sent to your Telegram — check now');
      else toast.error('Send failed. Check delivery log below.');
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Could not send. Are you linked yet?');
    } finally {
      setSendingMe(false);
      qc.invalidateQueries({ queryKey: ['telegram', 'deliveries'] });
    }
  };

  const setupWebhook = async () => {
    const base = window.location.origin;
    try {
      const { data } = await axios.post(`${API}/telegram/setup-webhook`, { baseUrl: base });
      toast.success('Webhook registered: ' + data.webhookUrl);
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  const linkedIds = new Set(linked.map((l) => l.userId));
  const unlinkedUsers = users
    .filter((u) => !linkedIds.has(u.id))
    .filter((u) => !search || u.email?.toLowerCase().includes(search.toLowerCase()) || u.role?.includes(search.toLowerCase()));

  // Delivery filter: 'sent' / 'failed' / 'suppressed' / 'all'.
  // Status strings: 'sent', 'failed: <reason>', 'suppressed_silent_hours'.
  const filteredDeliveries = deliveryFilter === 'all'
    ? deliveries
    : deliveries.filter((d) => {
        if (deliveryFilter === 'failed') return d.status?.startsWith('failed');
        if (deliveryFilter === 'suppressed') return d.status?.startsWith('suppressed');
        return d.status === deliveryFilter; // 'sent'
      });

  if (!config) return <div>Loading...</div>;

  return (
    <>
      <div className="space-y-4">
        {/* Status banner */}
        <Card className={config.botConfigured ? 'border-green-200 bg-green-50' : 'border-red-200 bg-red-50'}>
          <CardContent className="p-4 flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm">
              {config.botConfigured ? <CheckCircle2 className="w-5 h-5 text-green-600" /> : <AlertCircle className="w-5 h-5 text-red-600" />}
              <span>Bot: <b>@ValuePlusUPbot</b> · {config.botConfigured ? 'Configured' : 'TELEGRAM_BOT_TOKEN missing'}</span>
            </div>
            <Button size="sm" variant="outline" onClick={setupWebhook} data-testid="setup-webhook">
              Register Webhook
            </Button>
          </CardContent>
        </Card>

        {/* Send-to-me test banner — instant wiring check */}
        <Card className="border-primary/30 bg-primary/5">
          <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="text-sm">
              <p className="font-semibold flex items-center gap-1.5">
                <Send className="w-4 h-4 text-primary" />
                Verify your own Telegram wiring
              </p>
              <p className="text-xs text-muted-foreground mt-0.5">
                Fires a critical alert to <b>your</b> linked Telegram chat right now. Use this anytime to confirm you'll receive escalations.
              </p>
            </div>
            <Button onClick={sendTestToMe} disabled={sendingMe} className="shrink-0" data-testid="send-test-to-me-btn">
              <Send className="w-4 h-4 mr-2" />
              {sendingMe ? 'Sending…' : 'Send me a test alert now'}
            </Button>
          </CardContent>
        </Card>

        {/* 24h alert summary */}
        {summary && (
          <Card data-testid="tg-summary-card">
            <CardHeader className="pb-3">
              <CardTitle className="text-base">Last 24h alert summary</CardTitle>
              <CardDescription className="text-xs">Auto-refreshes every 30s</CardDescription>
            </CardHeader>
            <CardContent className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
              <SummaryStat label="Sent" value={summary.sent} tone="green" testId="tg-stat-sent"
                onClick={() => setDeliveryFilter(deliveryFilter === 'sent' ? 'all' : 'sent')}
                active={deliveryFilter === 'sent'} />
              <SummaryStat label="Failed" value={summary.failed} tone={summary.failed > 0 ? 'red' : 'muted'} testId="tg-stat-failed"
                onClick={() => setDeliveryFilter(deliveryFilter === 'failed' ? 'all' : 'failed')}
                active={deliveryFilter === 'failed'} />
              <SummaryStat label="Suppressed" value={summary.suppressed} tone="muted" hint="silent hours" testId="tg-stat-suppressed"
                onClick={() => setDeliveryFilter(deliveryFilter === 'suppressed' ? 'all' : 'suppressed')}
                active={deliveryFilter === 'suppressed'} />
              <SummaryStat label="Tier-1" value={summary.tier1Total} tone="amber" hint={`${summary.tier1Acked} acked`} testId="tg-stat-tier1" />
              <SummaryStat label="Tier-2" value={summary.tier2Fired} tone={summary.tier2Fired > 0 ? 'red' : 'muted'} hint="fired" testId="tg-stat-tier2" />
              <SummaryStat label="Auto-resolved" value={summary.autoResolved} tone="green" hint="task submitted" testId="tg-stat-resolved" />
              <SummaryStat label="Linked users" value={summary.linkedUsers} tone="muted" hint="active" testId="tg-stat-linked" />
            </CardContent>
          </Card>
        )}

        {/* Configuration */}
        <Card>
          <CardHeader>
            <CardTitle>Notification Settings</CardTitle>
            <CardDescription>Reminders, escalation timings, and silent hours</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <Label className="text-sm">Enable Telegram alerts</Label>
                <p className="text-xs text-muted-foreground">Master switch for all outbound messages</p>
              </div>
              <Switch checked={config.enabled} onCheckedChange={(v) => updateConfig({ enabled: v })} data-testid="tg-enabled" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label className="text-xs">Reminder lead time (minutes before deadline)</Label>
                <Input type="number" defaultValue={config.reminderLeadMinutes}
                  onBlur={(e) => updateConfig({ reminderLeadMinutes: Number(e.target.value) })}
                  className="mt-1 h-9" data-testid="tg-reminder-lead" />
              </div>
              <div>
                <Label className="text-xs">Escalation delay (minutes after deadline)</Label>
                <Input type="number" defaultValue={config.escalationDelayMinutes}
                  onBlur={(e) => updateConfig({ escalationDelayMinutes: Number(e.target.value) })}
                  className="mt-1 h-9" data-testid="tg-esc-delay" />
              </div>
              <div>
                <Label className="text-xs">Tier-2 escalation delay (minutes after head alert)</Label>
                <Input type="number" defaultValue={config.tier2EscalationDelayMinutes}
                  onBlur={(e) => updateConfig({ tier2EscalationDelayMinutes: Number(e.target.value) })}
                  className="mt-1 h-9" data-testid="tg-tier2-delay" />
              </div>
              <div>
                <Label className="text-xs">Silent hours start (IST HH:MM)</Label>
                <Input defaultValue={config.silentHoursStartIst}
                  onBlur={(e) => updateConfig({ silentHoursStartIst: e.target.value })}
                  className="mt-1 h-9" data-testid="tg-silent-start" />
              </div>
              <div>
                <Label className="text-xs">Silent hours end (IST HH:MM)</Label>
                <Input defaultValue={config.silentHoursEndIst}
                  onBlur={(e) => updateConfig({ silentHoursEndIst: e.target.value })}
                  className="mt-1 h-9" data-testid="tg-silent-end" />
              </div>
            </div>
            <p className="text-xs text-muted-foreground">
              During silent hours, only <b>critical</b> alerts are sent. Reminders & info messages queue up suppressed.<br/>
              <b>Tier-2 escalation</b> fires to admins + power retailers if the head doesn't tap "✓ Acknowledge" on the Tier-1 alert within the configured delay.
            </p>
          </CardContent>
        </Card>

        {/* Linked users */}
        <Card>
          <CardHeader>
            <CardTitle>Linked Users <Badge variant="outline" className="ml-2">{linked.length}</Badge></CardTitle>
            <CardDescription>Users who have linked their Telegram account and will receive alerts</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {linked.length === 0 ? (
              <div className="p-6 text-sm text-muted-foreground text-center border-2 border-dashed mx-4 mb-4 rounded">
                No users linked yet. Generate a link code below.
              </div>
            ) : (
              <table className="w-full text-sm">
                <thead><tr className="border-b bg-muted/40">
                  <th className="text-left p-2">Email</th><th className="text-left p-2">Role</th>
                  <th className="text-left p-2">Telegram</th><th className="text-center p-2">Actions</th>
                </tr></thead>
                <tbody className="divide-y">
                  {linked.map((u) => (
                    <tr key={u.userId} data-testid={`tg-linked-${u.userId}`}>
                      <td className="p-2 text-xs">{u.email}</td>
                      <td className="p-2"><Badge variant="outline" className="text-[10px]">{u.role}</Badge></td>
                      <td className="p-2 text-xs text-muted-foreground">{u.username ? '@' + u.username : 'chat ' + u.chatId}</td>
                      <td className="p-2 text-center">
                        <Button size="sm" variant="ghost" onClick={() => sendTest(u.userId)} title="Send test alert">
                          <Send className="w-4 h-4" />
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => unlink(u.userId, u.email)} title="Unlink">
                          <Trash2 className="w-4 h-4 text-red-500" />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>

        {/* Issue link codes */}
        <Card>
          <CardHeader>
            <CardTitle>Generate Link Code</CardTitle>
            <CardDescription>One-time code for a user to bind their Telegram chat. Expires in 30 min.</CardDescription>
          </CardHeader>
          <CardContent>
            <Input placeholder="Filter by email or role..." value={search} onChange={(e) => setSearch(e.target.value)} className="mb-2" />
            <div className="max-h-72 overflow-auto border rounded divide-y">
              {unlinkedUsers.map((u) => (
                <div key={u.id} className="flex justify-between items-center px-3 py-2 hover:bg-muted/30">
                  <div className="text-xs">
                    <span className="font-medium">{u.email}</span>
                    <span className="ml-2 text-muted-foreground">{u.role}</span>
                  </div>
                  <Button size="sm" variant="outline" onClick={() => issueLinkCode(u)} data-testid={`tg-issue-${u.id}`}>
                    <Link2 className="w-3.5 h-3.5 mr-1" />Generate Code
                  </Button>
                </div>
              ))}
              {unlinkedUsers.length === 0 && <div className="p-4 text-xs text-muted-foreground text-center">All matching users are already linked.</div>}
            </div>
          </CardContent>
        </Card>

        {/* Recent deliveries */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 flex-wrap">
              <span>Recent Deliveries</span>
              {deliveryFilter !== 'all' && (
                <Badge variant="outline" className="text-[10px] gap-1 capitalize" data-testid="tg-filter-pill">
                  Filter: {deliveryFilter}
                  <button
                    onClick={() => setDeliveryFilter('all')}
                    className="ml-0.5 hover:text-red-600"
                    data-testid="tg-filter-clear"
                    aria-label="Clear filter"
                  >×</button>
                </Badge>
              )}
            </CardTitle>
            <CardDescription>
              Last 30 outgoing messages (sent, failed, suppressed)
              {deliveryFilter !== 'all' && <> — tap any stat above to switch filters</>}
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0 max-h-96 overflow-auto">
            <table className="w-full text-xs">
              <thead><tr className="border-b bg-muted/40 sticky top-0">
                <th className="text-left p-2">Time (IST)</th><th className="text-left p-2">Chat</th>
                <th className="text-left p-2">Severity</th><th className="text-left p-2">Status</th>
              </tr></thead>
              <tbody className="divide-y">
                {filteredDeliveries.map((d) => (
                  <tr key={d.id || `${d.chatId}-${d.createdAt}-${d.status}`}>
                    <td className="p-2">{new Date(d.createdAt).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</td>
                    <td className="p-2 font-mono">{d.chatId}</td>
                    <td className="p-2">
                      <Badge variant="outline" className={`text-[10px] ${d.severity === 'critical' ? 'border-red-300 text-red-700' : d.severity === 'warn' ? 'border-yellow-300 text-yellow-700' : ''}`}>{d.severity}</Badge>
                    </td>
                    <td className="p-2">
                      {d.status === 'sent' ? <span className="text-green-700">✓ {d.status}</span>
                        : d.status?.startsWith('failed') ? <span className="text-red-600">{d.status}</span>
                        : <span className="text-muted-foreground">{d.status}</span>}
                    </td>
                  </tr>
                ))}
                {filteredDeliveries.length === 0 && (
                  <tr><td colSpan={4} className="text-center p-6 text-muted-foreground">
                    {deliveryFilter === 'all'
                      ? 'No deliveries yet.'
                      : `No "${deliveryFilter}" deliveries in the last 30 messages.`}
                  </td></tr>
                )}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </div>

      {/* Link Code Dialog */}
      <Dialog open={!!linkDialog} onOpenChange={(o) => !o && setLinkDialog(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Link Code Generated</DialogTitle>
            <DialogDescription>Share these instructions with <b>{linkDialog?.user?.email}</b></DialogDescription>
          </DialogHeader>
          {linkDialog && (
            <div className="space-y-3">
              <div className="bg-muted/30 rounded p-3 text-center font-mono text-xl tracking-widest" data-testid="link-code-display">
                {linkDialog.code}
              </div>
              <div className="text-sm space-y-1">
                <p>1. Open Telegram and search <b>@{linkDialog.botUsername}</b></p>
                <p>2. Send: <code className="bg-muted px-1 rounded">/link {linkDialog.code}</code></p>
                <p className="text-xs text-muted-foreground mt-2">Code expires in 30 minutes. Can be used once.</p>
              </div>
              <Button size="sm" variant="outline" onClick={() => {
                navigator.clipboard.writeText(`Open Telegram → @${linkDialog.botUsername} → send: /link ${linkDialog.code}`);
                toast.success('Copied to clipboard');
              }}><Copy className="w-3.5 h-3.5 mr-1" />Copy instructions</Button>
            </div>
          )}
        </DialogContent>
      </Dialog>
      <ConfirmDialog />
    </>
  );
};

export default TelegramSettings;
