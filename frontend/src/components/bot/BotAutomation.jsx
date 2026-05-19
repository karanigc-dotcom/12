import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import {
  Dialog, DialogContent, DialogHeader, DialogTitle,
} from '@/components/ui/dialog';
import {
  Bot, Cookie, Play, Square, AlertCircle, CheckCircle2, Loader2, Activity, Image as ImageIcon,
  Trash2, RefreshCcw,
} from 'lucide-react';
import { toast } from 'sonner';
import BotGuardrailSettings from './BotGuardrailSettings';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const kindColor = (k) => ({
  replied: 'bg-green-100 text-green-700 border-green-300',
  skipped: 'bg-gray-100 text-gray-600 border-gray-300',
  error: 'bg-red-100 text-red-700 border-red-300',
  warn: 'bg-amber-100 text-amber-700 border-amber-300',
  info: 'bg-blue-100 text-blue-700 border-blue-300',
}[k] || 'bg-muted text-foreground');

const formatRelative = (iso) => {
  if (!iso) return 'never';
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return 'never';
  const diffSec = Math.max(0, Math.floor((Date.now() - then) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) {
    const h = Math.floor(diffSec / 3600);
    const m = Math.floor((diffSec % 3600) / 60);
    return m ? `${h}h ${m}m ago` : `${h}h ago`;
  }
  const days = Math.floor(diffSec / 86400);
  return `${days}d ago`;
};

// Classify a raw error message into a short tag + plain-English summary so
// admins can scan the list at a glance instead of squinting at stack-traces.
const errorSummary = (raw) => {
  const m = (raw || '').toLowerCase();
  if (m.includes('wrong_url') || m.includes('wrong url')) {
    return { tag: 'SESSION', what: 'IG redirected away from the thread — cookies almost certainly expired. Re-import them.' };
  }
  if (m.includes('send_unverified')) {
    return { tag: 'SEND', what: 'Bot typed the reply but couldn’t verify it sent (input never cleared) — check the debug screenshot' };
  }
  if (m.includes('send failed')) {
    if (m.includes('manual')) return { tag: 'MANUAL', what: 'Send AI reply now failed — thread navigation/send button not reachable' };
    if (m.includes('catchup')) return { tag: 'CATCHUP', what: 'Catch-up send failed — IG thread page didn’t load or send button missing' };
    return { tag: 'SEND', what: 'Send failed — Playwright couldn’t click the IG send button (check debug screenshot)' };
  }
  if (m.includes('login') || m.includes('session') || m.includes('cookie')) {
    return { tag: 'SESSION', what: 'Instagram session may be expired — re-import cookies' };
  }
  if (m.includes('challenge') || m.includes('verify')) {
    return { tag: 'IG CHALLENGE', what: 'Instagram triggered a security challenge — log in manually on instagram.com and re-import cookies' };
  }
  if (m.includes('timeout') || m.includes('timed out')) {
    return { tag: 'TIMEOUT', what: 'A page action timed out — IG was slow or rate-limiting; usually self-recovers' };
  }
  if (m.includes('rate') || m.includes('429') || m.includes('limit')) {
    return { tag: 'RATE-LIMIT', what: 'Instagram rate-limited us — bot will back off automatically' };
  }
  if (m.includes('chromium') || m.includes('browser') || m.includes('playwright')) {
    return { tag: 'BROWSER', what: 'Chromium / Playwright issue — click "Install browser" then restart the bot' };
  }
  if (m.includes('llm') || m.includes('openai') || m.includes('gpt')) {
    return { tag: 'LLM', what: 'AI reply generation failed — emergent LLM key may be empty or out of credits' };
  }
  return { tag: 'OTHER', what: 'See full message →' };
};

const BotAutomation = () => {
  const [status, setStatus] = useState(null);
  const [session, setSession] = useState(null);
  const [activity, setActivity] = useState([]);
  const [errors, setErrors] = useState([]);
  const [screenshots, setScreenshots] = useState([]);
  const [shotPreview, setShotPreview] = useState(null);
  const [rawCookies, setRawCookies] = useState('');
  const [importing, setImporting] = useState(false);
  const [acting, setActing] = useState(false);
  const pollRef = useRef(null);

  const loadAll = async () => {
    try {
      const [s, sess, act, errs, shots] = await Promise.all([
        axios.get(`${API}/bot/automation/status`),
        axios.get(`${API}/bot/automation/session`),
        axios.get(`${API}/bot/automation/activity?limit=30`),
        axios.get(`${API}/bot/automation/activity?limit=25&kind=error`),
        axios.get(`${API}/bot/automation/screenshots`),
      ]);
      setStatus(s.data);
      setSession(sess.data);
      setActivity(act.data || []);
      setErrors(errs.data || []);
      setScreenshots(shots.data || []);
    } catch (e) {
      // Silent on poll failures so the UI doesn't spam errors during transient blips
      // eslint-disable-next-line no-console
      console.debug('automation load failed', e?.message);
    }
  };

  useEffect(() => {
    loadAll();
    pollRef.current = setInterval(loadAll, 5000);
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, []);

  const importCookies = async () => {
    let parsed;
    try {
      parsed = JSON.parse(rawCookies);
      if (!Array.isArray(parsed)) throw new Error('Not an array');
    } catch (e) {
      toast.error('Cookies must be a JSON array (exported from Cookie Editor extension)');
      return;
    }
    setImporting(true);
    try {
      const { data } = await axios.post(`${API}/bot/automation/cookies`, { cookies: parsed });
      toast.success(`Cookies saved — ig_user_id ${data.igUserId} (${data.cookieCount} cookies)`);
      setRawCookies('');
      loadAll();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Cookie import failed');
    } finally {
      setImporting(false);
    }
  };

  const deleteSession = async () => {
    if (!window.confirm('Delete the saved Instagram session? The bot will not be able to send replies until you re-import cookies.')) return;
    try {
      await axios.delete(`${API}/bot/automation/session`);
      toast.success('Session deleted');
      loadAll();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Delete failed');
    }
  };

  const start = async () => {
    setActing(true);
    try {
      await axios.post(`${API}/bot/automation/start`);
      toast.success('Bot started');
      loadAll();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Start failed');
    } finally { setActing(false); }
  };

  const installBrowser = async () => {
    setActing(true);
    try {
      const { data } = await axios.post(`${API}/bot/automation/install-browser`);
      if (data.ok) {
        toast.success('Chromium installed / already cached');
      } else {
        toast.error(`Install failed — see output below`, { duration: 8000 });
      }
      // Show output in an alert/console for the admin
      // eslint-disable-next-line no-console
      console.log('chromium install output:\n', data.output);
      window.alert(`Chromium install ${data.ok ? 'OK' : 'FAILED'}:\n\n${data.output.slice(-1500)}`);
      loadAll();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Install request failed');
    } finally { setActing(false); }
  };

  const stop = async () => {
    setActing(true);
    try {
      await axios.post(`${API}/bot/automation/stop`);
      toast.success('Bot stopped');
      loadAll();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Stop failed');
    } finally { setActing(false); }
  };

  const runCatchupNow = async (dryRun) => {
    setActing(true);
    const slow = toast.loading(dryRun ? 'Previewing catch-up targets…' : 'Running catch-up sweep… this can take 1-3 min if the browser needs to start');
    try {
      const { data } = await axios.post(
        `${API}/bot/automation/catchup-now?dry_run=${dryRun ? 'true' : 'false'}`,
        {},
        { timeout: 5 * 60_000 },
      );
      toast.dismiss(slow);
      if (data.error) {
        toast.error(`Catch-up: ${data.error}`);
        return;
      }
      if (dryRun) {
        const lines = (data.details || []).map((d) => `  • @${d.username}${d.forceClose ? ' (force-close)' : ''} — ${d.lastText}`).join('\n');
        const summary = `Scan complete:\n  scanned ${data.scanned}\n  queued ${data.queued}\n  already closed: ${data.skipped?.alreadyClosed || 0}\n  too recent: ${data.skipped?.tooRecent || 0}\n  on 24h cooldown: ${data.skipped?.cooldown24h || 0}\n\nWould nudge:\n${lines || '  (none)'}`;
        window.alert(summary);
        toast.success(`Dry-run: ${data.queued} thread(s) would be nudged`);
      } else {
        toast.success(`Catch-up complete: sent ${data.sent}, errors ${data.errors} (scanned ${data.scanned})`);
        loadAll();
      }
    } catch (e) {
      toast.dismiss(slow);
      toast.error(e.response?.data?.detail || e.message || 'Catch-up failed');
    } finally { setActing(false); }
  };

  const backfillMissing = async () => {
    setActing(true);
    const slow = toast.loading('Backfilling missing conversations from thread audit log…');
    try {
      const { data } = await axios.post(
        `${API}/bot/automation/backfill-missing`,
        {},
        { timeout: 5 * 60_000 },
      );
      toast.dismiss(slow);
      const summary = (
        `Backfill complete:\n` +
        `  threads scanned: ${data.scannedThreads}\n` +
        `  replies scanned: ${data.scannedReplies}\n` +
        `  messages added: ${data.backfilledMessages}\n` +
        `  conversations created: ${data.createdConversations}\n` +
        `  already present (skipped): ${data.skippedAlreadyPresent}`
      );
      window.alert(summary);
      toast.success(`Backfill: ${data.backfilledMessages} message(s) restored, ${data.createdConversations} conversation(s) created`);
      loadAll();
    } catch (e) {
      toast.dismiss(slow);
      toast.error(e.response?.data?.detail || e.message || 'Backfill failed');
    } finally { setActing(false); }
  };

  // The screenshot endpoint requires a Bearer token; <img> tags don't send
  // it, so we fetch via axios as a blob and turn it into an object URL.
  const [shotBlobUrl, setShotBlobUrl] = useState('');
  useEffect(() => {
    let revoke = '';
    if (shotPreview) {
      axios.get(`${API}/bot/automation/screenshots/${shotPreview.id}`, { responseType: 'blob' })
        .then((res) => {
          const blob = new Blob([res.data], { type: 'image/png' });
          const url = URL.createObjectURL(blob);
          revoke = url;
          setShotBlobUrl(url);
        })
        .catch(() => setShotBlobUrl(''));
    } else {
      setShotBlobUrl('');
    }
    return () => { if (revoke) URL.revokeObjectURL(revoke); };
  }, [shotPreview]);


  if (!status) {
    return <div className="flex items-center justify-center py-12"><Loader2 className="w-5 h-5 animate-spin" /></div>;
  }

  const running = status.running;

  return (
    <div className="space-y-4" data-testid="bot-automation-page">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Bot className="w-6 h-6 text-primary" />DM Automation</h2>
        <p className="text-sm text-muted-foreground">Live Instagram DM bot. Polls inbox every ~2 min during active hours, sends replies via headless browser.</p>
      </div>

      {/* Status banner */}
      <Card className={running ? 'border-green-300 bg-green-50/30' : 'border-amber-300 bg-amber-50/30'}>
        <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            {running ? <CheckCircle2 className="w-6 h-6 text-green-600 shrink-0" /> : <AlertCircle className="w-6 h-6 text-amber-600 shrink-0" />}
            <div className="min-w-0">
              <p className="font-semibold text-sm">{running ? 'Running' : 'Stopped'}</p>
              <p className="text-xs text-muted-foreground truncate">{status.status}</p>
              {!running && (status.lastPoll || status.startedAt) && (
                <p className="text-xs text-muted-foreground mt-0.5" data-testid="bot-last-active-badge">
                  Last active <span className="font-medium text-foreground/80">{formatRelative(status.lastPoll || status.startedAt)}</span>
                  {' · '}{status.totalChecked || 0} checked
                  {' · '}{status.totalReplied || 0} replied
                  {status.errors ? <> · <span className="text-red-600">{status.errors} errors</span></> : null}
                </p>
              )}
              {!running && status.stopReason && (
                <p className="text-xs mt-1 text-red-700" data-testid="bot-stop-reason">
                  <span className="font-medium">Stopped reason:</span>{' '}
                  <span className="inline-block px-1.5 py-0.5 rounded bg-red-100 border border-red-200 text-[10px] uppercase tracking-wide mr-1.5">{status.stopReason.replace(/_/g, ' ')}</span>
                  {status.stopDetail || ''}
                  {status.stoppedAt && (
                    <span className="block text-muted-foreground mt-0.5">at {new Date(status.stoppedAt).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} (IST)</span>
                  )}
                </p>
              )}
              {status.pauseReason && (
                <p className="text-xs text-red-700 mt-0.5">{status.pauseReason}</p>
              )}
            </div>
          </div>
          <div className="flex gap-2 flex-wrap">
            <Button
              size="sm"
              variant="outline"
              onClick={() => runCatchupNow(true)}
              disabled={acting || !session?.exists}
              title="Preview which threads would receive a catch-up nudge (no messages sent)"
              data-testid="bot-catchup-dryrun"
            >
              <RefreshCcw className="w-3.5 h-3.5 mr-1" />Catch-up preview
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => runCatchupNow(false)}
              disabled={acting || !session?.exists}
              title="Re-engage every stuck thread from the last 7 days now (24h per-thread cooldown applies)"
              data-testid="bot-catchup-run"
            >
              <RefreshCcw className="w-3.5 h-3.5 mr-1" />Run catch-up now
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={backfillMissing}
              disabled={acting}
              title="One-time repair: restore missing Conversations / Analytics entries for historical sends that the old buggy code never persisted. Idempotent — safe to re-run."
              data-testid="bot-backfill-missing"
            >
              <RefreshCcw className="w-3.5 h-3.5 mr-1" />Backfill missing
            </Button>
            <Button size="sm" variant="outline" onClick={installBrowser} disabled={acting} title="Reinstall Chromium" data-testid="bot-auto-install">
              <Cookie className="w-3.5 h-3.5 mr-1" />Install browser
            </Button>
            {running ? (
              <Button variant="destructive" onClick={stop} disabled={acting} data-testid="bot-auto-stop"><Square className="w-4 h-4 mr-1" />Stop</Button>
            ) : (
              <Button onClick={start} disabled={acting || !session?.exists} data-testid="bot-auto-start"><Play className="w-4 h-4 mr-1" />Start</Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        <Stat label="Replied" value={status.totalReplied || 0} tone="green" testId="bot-stat-replied" />
        <Stat label="Skipped" value={status.totalSkipped || 0} tone="muted" testId="bot-stat-skipped" />
        <Stat label="Checked" value={status.totalChecked || 0} tone="blue" testId="bot-stat-checked" />
        <Stat label="Errors" value={status.errors || 0} tone={status.errors ? 'red' : 'muted'} testId="bot-stat-errors" />
      </div>

      {/* Recent errors — surfaces what's failing so admins can act on it
          rather than just seeing a scary counter */}
      {errors.length > 0 && (
        <Card className="border-red-200">
          <CardHeader className="pb-3">
            <CardTitle className="text-base flex items-center gap-2 text-red-700">
              <AlertCircle className="w-4 h-4" />Recent errors
              <Badge variant="outline" className="ml-1 border-red-300 text-red-700 text-[10px]">last {errors.length}</Badge>
            </CardTitle>
            <CardDescription>What the bot tripped on. Click an entry to copy the full text.</CardDescription>
          </CardHeader>
          <CardContent className="p-0 max-h-80 overflow-y-auto">
            <ul className="divide-y text-xs" data-testid="bot-auto-errors">
              {errors.map((e) => {
                const summary = errorSummary(e.message);
                return (
                  <li
                    key={e.id || e.ts + e.message}
                    className="px-4 py-2 flex items-start gap-2 hover:bg-red-50/40 cursor-pointer"
                    onClick={() => { navigator.clipboard.writeText(e.message || ''); toast.success('Error text copied'); }}
                    data-testid="bot-auto-error-row"
                  >
                    <Badge variant="outline" className="shrink-0 text-[9px] border-red-300 text-red-700">{summary.tag}</Badge>
                    <div className="flex-1 min-w-0">
                      <p className="font-medium break-words">{summary.what}</p>
                      <p className="text-[11px] text-muted-foreground break-all line-clamp-2">{e.message}</p>
                      <p className="text-[10px] text-muted-foreground/70">{formatRelative(e.ts)} · {new Date(e.ts).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</p>
                    </div>
                  </li>
                );
              })}
            </ul>
          </CardContent>
        </Card>
      )}

      {/* Guardrail settings */}
      <BotGuardrailSettings />

      {/* Session card */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2"><Cookie className="w-4 h-4 text-amber-500" />Instagram Session</CardTitle>
          <CardDescription>Export cookies from Cookie Editor (Chrome/Firefox extension) on instagram.com, paste the JSON array below.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {session?.exists ? (
            <div className="flex items-center justify-between gap-3 p-3 rounded-md bg-green-50 border border-green-200">
              <div className="text-sm">
                <p className="font-medium text-green-800">Session active</p>
                <p className="text-xs text-green-700 opacity-80">IG user ID <code className="bg-white/60 px-1 rounded">{session.igUserId}</code> · {session.cookieCount} cookies · saved {new Date(session.updatedAt).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</p>
              </div>
              <Button variant="outline" size="sm" onClick={deleteSession} disabled={running} title={running ? 'Stop the bot first' : ''} data-testid="bot-auto-del-session"><Trash2 className="w-3.5 h-3.5 mr-1" />Delete</Button>
            </div>
          ) : (
            <div className="flex items-center gap-2 p-3 rounded-md bg-amber-50 border border-amber-200 text-sm text-amber-800">
              <AlertCircle className="w-4 h-4" />No session imported yet — paste cookies below to enable the bot.
            </div>
          )}
          <Textarea
            rows={4}
            value={rawCookies}
            onChange={(e) => setRawCookies(e.target.value)}
            placeholder='[{"name":"sessionid","value":"…","domain":".instagram.com",…},…]'
            className="font-mono text-xs"
            data-testid="bot-auto-cookies"
          />
          <Button onClick={importCookies} disabled={importing || !rawCookies.trim()} data-testid="bot-auto-import"><Cookie className="w-4 h-4 mr-1" />{importing ? 'Importing…' : (session?.exists ? 'Replace cookies' : 'Import cookies')}</Button>
        </CardContent>
      </Card>

      {/* Activity feed */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2"><Activity className="w-4 h-4 text-blue-500" />Activity feed</CardTitle>
          <CardDescription>Last 30 events — auto-refreshes every 5s.</CardDescription>
        </CardHeader>
        <CardContent className="p-0 max-h-80 overflow-y-auto">
          {activity.length === 0 ? (
            <p className="text-center text-sm text-muted-foreground py-6">No activity yet.</p>
          ) : (
            <ul className="divide-y text-xs" data-testid="bot-auto-activity">
              {activity.map((a) => (
                <li key={a.id || a.ts + a.message} className="px-4 py-2 flex items-start gap-2">
                  <Badge variant="outline" className={`shrink-0 text-[9px] ${kindColor(a.kind)}`}>{a.kind}</Badge>
                  <div className="flex-1 min-w-0">
                    <p className="truncate">{a.message}</p>
                    <p className="text-[10px] text-muted-foreground">{new Date(a.ts).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* Debug screenshots */}
      {screenshots.length > 0 && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base flex items-center gap-2"><ImageIcon className="w-4 h-4 text-purple-500" />Debug screenshots</CardTitle>
            <CardDescription>Captured when the bot's send fails — click to inspect what the headless browser saw.</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
            {screenshots.map((s) => (
              <button
                key={s.id}
                onClick={() => setShotPreview(s)}
                className="border rounded p-2 text-xs text-left hover:bg-muted transition-colors"
                data-testid={`bot-auto-shot-${s.id}`}
              >
                <p className="font-medium truncate">{s.label}</p>
                <p className="text-[10px] text-muted-foreground">{new Date(s.createdAt).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</p>
              </button>
            ))}
          </CardContent>
        </Card>
      )}

      <Dialog open={!!shotPreview} onOpenChange={(o) => !o && setShotPreview(null)}>
        <DialogContent className="max-w-4xl">
          <DialogHeader>
            <DialogTitle>{shotPreview?.label}</DialogTitle>
          </DialogHeader>
          {shotPreview && (
            shotBlobUrl ? (
              <img
                src={shotBlobUrl}
                alt={shotPreview.label}
                className="w-full rounded border"
              />
            ) : (
              <div className="flex items-center justify-center py-12 text-sm text-muted-foreground">
                <Loader2 className="w-4 h-4 animate-spin mr-2" />Loading screenshot…
              </div>
            )
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

const STAT_TONE = {
  green: 'border-green-200 bg-green-50 text-green-800',
  blue: 'border-blue-200 bg-blue-50 text-blue-800',
  red: 'border-red-200 bg-red-50 text-red-800',
  muted: 'border-border bg-muted/30 text-foreground',
};

const Stat = ({ label, value, tone, testId }) => (
  <div className={`border rounded-md px-3 py-2 ${STAT_TONE[tone] || STAT_TONE.muted}`} data-testid={testId}>
    <p className="text-[10px] uppercase tracking-wider font-medium opacity-70">{label}</p>
    <p className="text-xl font-bold leading-none mt-1">{value}</p>
  </div>
);

export default BotAutomation;
