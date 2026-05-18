import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import {
  MessagesSquare, Search, Bot, User as UserIcon, RefreshCw, Send,
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const KIND_TABS = [
  { id: 'awaiting', label: 'Awaiting Reply' },
  { id: 'all', label: 'All' },
  { id: 'live', label: 'Live IG' },
  { id: 'simulation', label: 'Simulator' },
];

const BotConversations = () => {
  const [list, setList] = useState([]);
  const [inboxSnap, setInboxSnap] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [kind, setKind] = useState('awaiting');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const [replyingThreadId, setReplyingThreadId] = useState('');
  const debounceRef = useRef(null);

  const loadList = async (override) => {
    setLoading(true);
    const useKind = override?.kind ?? kind;
    try {
      if (useKind === 'awaiting') {
        // Live IG inbox snapshot — independent of any catch-up runs.
        const { data } = await axios.get(`${API}/bot/automation/inbox-snapshot`, { timeout: 90_000 });
        setInboxSnap(data);
        setList([]);
        // Surface backend-reported errors (e.g. "IG session expired") so
        // the admin sees the REAL reason, not a generic "check cookies"
        if (data?.error) {
          toast.error(`Inbox: ${data.error}`, { duration: 6000 });
        }
      } else {
        const params = new URLSearchParams({
          kind: useKind,
          search: override?.search ?? search,
        });
        const { data } = await axios.get(`${API}/bot/conversations?${params}`);
        setList(data || []);
        setInboxSnap(null);
      }
    } catch (e) {
      // eslint-disable-next-line no-console
      console.debug('conv list failed', e?.message);
      if (useKind === 'awaiting') {
        // Show the REAL underlying reason — timeout, 5xx, network — not a
        // misleading "check cookies" hint when cookies are actually fine.
        const reason = e?.code === 'ECONNABORTED'
          ? 'IG inbox fetch timed out (>90s) — server is overloaded or IG is slow. Try again.'
          : e?.response?.data?.detail || e?.response?.data?.error || e?.message || 'unknown error';
        toast.error(`Could not fetch IG inbox snapshot: ${reason}`, { duration: 8000 });
      }
    } finally {
      setLoading(false);
    }
  };

  const replyToInboxThread = async (t) => {
    setReplyingThreadId(t.threadId);
    try {
      const { data } = await axios.post(`${API}/bot/automation/reply-thread`, {
        threadId: t.threadId,
        username: t.username,
        customerText: t.customerMessage,
      }, { timeout: 120_000 });
      if (data.sent) {
        if (data.syncedFromIg && data.latestText && data.latestText !== data.originalText) {
          toast.info(`📡 Synced fresh message from IG: "${(data.latestText || '').slice(0, 60)}"`, { duration: 5000 });
        }
        toast.success(`Sent (${data.source}, ${data.responseMs}ms): ${(data.reply || '').slice(0, 80)}`);
        // Refresh inbox + main list
        await loadList();
      } else if (data.lockedByAnotherWorker) {
        toast.warning('Another worker is already replying to this thread — try again in a moment');
      } else {
        toast.error(data.error || 'Send failed — check Recent Errors on Bot · DM Automation');
      }
    } catch (e) {
      toast.error(e.response?.data?.detail || e.message || 'Reply failed');
    } finally {
      setReplyingThreadId('');
    }
  };

  const [bulkReplying, setBulkReplying] = useState(false);
  const replyAllAwaiting = async () => {
    if (!inboxSnap?.needsReplyCount) return;
    const confirmed = window.confirm(
      `Fire one-shot replies for ${inboxSnap.needsReplyCount} thread(s)? ` +
      `Each send is staggered 5-12s to stay under IG rate limits. ` +
      `Sends are bounded to 30 per click.`,
    );
    if (!confirmed) return;
    setBulkReplying(true);
    const slow = toast.loading(`Replying to ${Math.min(inboxSnap.needsReplyCount, 30)} thread(s)… can take 2-6 min`);
    try {
      const { data } = await axios.post(
        `${API}/bot/automation/reply-all-awaiting`,
        { max: 30 },
        { timeout: 10 * 60_000 },
      );
      toast.dismiss(slow);
      if (data.error) {
        toast.error(`Bulk reply: ${data.error}`);
      } else {
        toast.success(`Bulk reply complete: sent ${data.sent}, errors ${data.errors} (queued ${data.queued})`);
      }
      await loadList();
    } catch (e) {
      toast.dismiss(slow);
      toast.error(e.response?.data?.detail || e.message || 'Bulk reply failed');
    } finally {
      setBulkReplying(false);
    }
  };
  useEffect(() => { loadList(); }, []);  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => loadList(), 350);
    return () => clearTimeout(debounceRef.current);
  }, [search, kind]); // eslint-disable-line react-hooks/exhaustive-deps

  const openConv = async (id) => {
    setSelectedId(id);
    setSelectedDoc(null);
    try {
      const { data } = await axios.get(`${API}/bot/conversations/${id}`);
      setSelectedDoc(data);
    } catch (e) {
      // eslint-disable-next-line no-console
      console.debug('conv detail failed', e?.message);
    }
  };

  const [sending, setSending] = useState(false);
  const sendNow = async () => {
    if (!selectedDoc?.id) return;
    setSending(true);
    // A cold-start ephemeral send (bot not running) can take ~30s for
    // Chromium to launch + navigate. Override the global axios timeout.
    const slowToast = toast.loading('Sending… (warming the browser if the bot is stopped — up to ~30s)');
    try {
      const { data } = await axios.post(
        `${API}/bot/conversations/${selectedDoc.id}/send-now`,
        {},
        { timeout: 120_000 },
      );
      toast.dismiss(slowToast);
      if (data.sent) {
        const tag = data.ephemeral ? ' · one-shot' : '';
        if (data.syncedFromIg && data.latestText && data.latestText !== data.originalText) {
          toast.info(`📡 Synced fresh message from IG: "${(data.latestText || '').slice(0, 60)}"`, { duration: 5000 });
        }
        toast.success(`Sent (${data.source}, ${data.responseMs}ms${tag}): ${data.reply.slice(0, 80)}`);
        // Refresh the detail view to show the new reply
        await openConv(selectedDoc.id);
        loadList();
      } else if (data.lockedByAnotherWorker) {
        toast.warning('Another worker is already replying to this thread — try again in a moment');
      } else {
        toast.error('Send failed — check the activity feed on DM Automation');
      }
    } catch (e) {
      toast.dismiss(slowToast);
      toast.error(e.response?.data?.detail || e.message || 'Manual send failed');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-4" data-testid="bot-conversations-page">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><MessagesSquare className="w-6 h-6 text-blue-500" />Conversations</h2>
        <p className="text-sm text-muted-foreground">Every DM thread (live + simulator) the bot has handled.</p>
      </div>

      <Card>
        <CardHeader className="pb-3 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex gap-1 bg-muted rounded p-0.5">
              {KIND_TABS.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setKind(t.id)}
                  className={`px-3 py-1 text-xs rounded transition-colors ${kind === t.id ? 'bg-background shadow-sm font-medium' : 'text-muted-foreground hover:text-foreground'}`}
                  data-testid={`bot-conv-tab-${t.id}`}
                >{t.label}</button>
              ))}
            </div>
            <div className="relative flex-1 min-w-[200px]">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search sender / email / text…"
                className="pl-8 h-8 text-sm"
                data-testid="bot-conv-search"
              />
            </div>
            <Button variant="outline" size="sm" onClick={() => loadList()} disabled={loading} data-testid="bot-conv-refresh">
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            </Button>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {/* AWAITING REPLY tab — live IG snapshot view */}
          {kind === 'awaiting' ? (
            <div data-testid="bot-conv-awaiting-view">
              {loading && (
                <div className="px-4 py-8 text-center text-sm text-muted-foreground">
                  <RefreshCw className="w-4 h-4 animate-spin inline mr-2" />
                  Scanning IG inbox (Primary + Pending, up to 150 threads)…
                </div>
              )}
              {!loading && inboxSnap && (
                <>
                  <div className="grid grid-cols-2 md:grid-cols-5 gap-2 px-4 py-3 border-b bg-muted/30 text-xs">
                    <div data-testid="awaiting-stat-total"><span className="font-semibold">{inboxSnap.totalThreads}</span> threads scanned</div>
                    <div className="text-amber-700" data-testid="awaiting-stat-needs"><span className="font-semibold">{inboxSnap.needsReplyCount}</span> awaiting reply</div>
                    <div className="text-green-700" data-testid="awaiting-stat-closed"><span className="font-semibold">{inboxSnap.closedCount}</span> closed (handoff sent)</div>
                    <div className="text-muted-foreground" data-testid="awaiting-stat-replied"><span className="font-semibold">{inboxSnap.alreadyRepliedCount}</span> already replied</div>
                    <div className="text-pink-700" data-testid="awaiting-stat-pending"><span className="font-semibold">{inboxSnap.pendingFolderCount}</span> from Requests folder</div>
                  </div>
                  {(inboxSnap.needsReplyCount || 0) > 0 && (
                    <div className="px-4 py-2 border-b bg-amber-50/40 flex items-center justify-between gap-3 flex-wrap">
                      <p className="text-xs text-amber-800">
                        <span className="font-medium">{inboxSnap.needsReplyCount}</span> thread(s) awaiting reply.
                        Clear the whole backlog with one click (max 30 per batch, staggered 5-12s).
                      </p>
                      <Button
                        size="sm"
                        onClick={replyAllAwaiting}
                        disabled={bulkReplying}
                        data-testid="awaiting-reply-all"
                      >
                        {bulkReplying ? (
                          <><RefreshCw className="w-3.5 h-3.5 mr-1 animate-spin" />Replying… ({Math.min(inboxSnap.needsReplyCount, 30)} threads)</>
                        ) : (
                          <><Send className="w-3.5 h-3.5 mr-1" />Reply all ({Math.min(inboxSnap.needsReplyCount, 30)})</>
                        )}
                      </Button>
                    </div>
                  )}
                  {inboxSnap.error && <p className="px-4 py-4 text-sm text-red-700">{inboxSnap.error}</p>}
                  <ul className="divide-y max-h-[65vh] overflow-y-auto" data-testid="awaiting-thread-list">
                    {(inboxSnap.threads || []).map((t) => {
                      const waitMs = t.customerMessageAt ? Math.max(0, Date.now() - new Date(t.customerMessageAt).getTime()) : 0;
                      const waitMin = Math.floor(waitMs / 60000);
                      const waitLabel = waitMin >= 1440 ? `${Math.floor(waitMin / 1440)}d` : waitMin >= 60 ? `${Math.floor(waitMin / 60)}h ${waitMin % 60}m` : `${waitMin}m`;
                      const isUrgent = t.status === 'needs_reply' && waitMin > 30;
                      return (
                        <li key={t.threadId} className={`px-4 py-3 ${isUrgent ? 'border-l-4 border-red-500 bg-red-50/30' : t.status === 'needs_reply' ? 'border-l-4 border-amber-400' : ''}`} data-testid={`awaiting-row-${t.threadId}`}>
                          <div className="flex items-start gap-3">
                            <div className="flex-1 min-w-0">
                              <div className="flex items-center gap-2 mb-1 flex-wrap">
                                <span className="font-semibold text-sm">@{t.username || '?'}</span>
                                {t.source === 'pending' && <Badge className="text-[9px] bg-pink-100 text-pink-700 border-pink-300" variant="outline">📥 Requests folder</Badge>}
                                {t.inFlight && <Badge className="text-[9px] bg-blue-100 text-blue-700 border-blue-300 animate-pulse" variant="outline" data-testid={`inflight-badge-${t.threadId}`}>🔒 In progress · {t.inFlightOwner || 'worker'}</Badge>}
                                {t.status === 'needs_reply' && !t.inFlight && <Badge className={`text-[9px] ${isUrgent ? 'bg-red-100 text-red-700 border-red-300' : 'bg-amber-100 text-amber-700 border-amber-300'}`} variant="outline">⏱ {waitLabel} waiting</Badge>}
                                {t.status === 'closed_handoff_sent' && <Badge className="text-[9px] bg-green-100 text-green-700 border-green-300" variant="outline">✓ closed</Badge>}
                                {t.status === 'already_replied' && <Badge className="text-[9px]" variant="outline">replied</Badge>}
                              </div>
                              {t.customerMessage && (
                                <p className="text-xs text-foreground/80"><span className="text-muted-foreground">customer:</span> {t.customerMessage}</p>
                              )}
                              {t.lastBotReply && (
                                <p className="text-xs text-muted-foreground line-clamp-1"><span className="text-foreground/70">last bot reply:</span> {t.lastBotReply}</p>
                              )}
                              <p className="text-[10px] text-muted-foreground/70 mt-1">
                                {t.customerMessageAt && <>customer @ {new Date(t.customerMessageAt).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</>}
                                {t.lastBotReplyAt && <> · bot @ {new Date(t.lastBotReplyAt).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</>}
                              </p>
                            </div>
                            {t.status === 'needs_reply' && (
                              <Button
                                size="sm"
                                onClick={() => replyToInboxThread(t)}
                                disabled={replyingThreadId === t.threadId || t.inFlight}
                                data-testid={`awaiting-reply-${t.threadId}`}
                                title={t.inFlight ? 'Another worker is already replying to this thread' : ''}
                              >
                                {replyingThreadId === t.threadId ? <Send className="w-3.5 h-3.5 animate-pulse" /> : t.inFlight ? <><Send className="w-3.5 h-3.5 mr-1 opacity-50" />Locked</> : <><Send className="w-3.5 h-3.5 mr-1" />Reply now</>}
                              </Button>
                            )}
                          </div>
                        </li>
                      );
                    })}
                    {(!inboxSnap.threads || inboxSnap.threads.length === 0) && (
                      <li className="px-4 py-8 text-center text-sm text-muted-foreground">No threads in inbox.</li>
                    )}
                  </ul>
                </>
              )}
            </div>
          ) : (
          <div className="grid md:grid-cols-[1fr_1.5fr] divide-x min-h-[60vh]">
            {/* Left: list */}
            <ul className="divide-y overflow-y-auto max-h-[70vh]" data-testid="bot-conv-list">
              {list.length === 0 && !loading && (
                <li className="px-4 py-8 text-center text-sm text-muted-foreground">No conversations match.</li>
              )}
              {list.map((c) => {
                // "Awaiting reply" = live IG thread where the most recent
                // message is from the customer and it's been waiting >5 min.
                // Surfaces missed/stuck threads at a glance so admins can
                // hit "Send AI reply now" without scanning every row.
                const awaitingMs = c.kind === 'live' && c.lastRole === 'user' && c.lastTs
                  ? Math.max(0, Date.now() - new Date(c.lastTs).getTime())
                  : 0;
                const isAwaiting = awaitingMs > 5 * 60 * 1000;
                const awaitingMin = Math.floor(awaitingMs / 60000);
                return (
                <li
                  key={c.id}
                  onClick={() => openConv(c.id)}
                  className={`px-3 py-2 cursor-pointer hover:bg-muted/50 ${selectedId === c.id ? 'bg-muted' : ''} ${isAwaiting ? 'border-l-2 border-amber-400' : ''}`}
                  data-testid={`bot-conv-row-${c.id}`}
                >
                  <div className="flex items-center gap-2 mb-0.5">
                    <Badge variant="outline" className={`text-[9px] ${c.kind === 'live' ? 'border-pink-300 text-pink-700' : 'border-purple-300 text-purple-700'}`}>
                      {c.kind}
                    </Badge>
                    <span className="text-xs font-medium truncate flex-1">
                      {c.kind === 'live' ? `@${c.senderId || '?'}` : (c.createdByEmail || 'simulator')}
                    </span>
                    {isAwaiting && (
                      <Badge className="text-[9px] bg-amber-100 text-amber-800 border border-amber-300" data-testid={`bot-conv-awaiting-${c.id}`}>
                        {awaitingMin >= 1440 ? `${Math.floor(awaitingMin/1440)}d` : awaitingMin >= 60 ? `${Math.floor(awaitingMin/60)}h` : `${awaitingMin}m`} waiting
                      </Badge>
                    )}
                    <span className="text-[10px] text-muted-foreground shrink-0">{c.messageCount} msg</span>
                  </div>
                  <p className="text-xs text-muted-foreground truncate">{c.lastText}</p>
                  {c.lastTs && <p className="text-[10px] text-muted-foreground/70">{new Date(c.lastTs).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</p>}
                </li>
                );
              })}
            </ul>

            {/* Right: detail */}
            <div className="p-4 overflow-y-auto max-h-[70vh]" data-testid="bot-conv-detail">
              {!selectedDoc ? (
                <p className="text-center text-sm text-muted-foreground py-12">Select a conversation to view messages.</p>
              ) : (
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2 mb-3">
                    <div className="text-xs text-muted-foreground">
                      <Badge variant="outline" className="mr-2">{selectedDoc.kind}</Badge>
                      {selectedDoc.kind === 'live' ? `@${selectedDoc.senderId}` : selectedDoc.createdByEmail}
                    </div>
                    {selectedDoc.kind === 'live' && (
                      <Button
                        size="sm"
                        onClick={sendNow}
                        disabled={sending}
                        title="Generate the bot's next AI reply and send immediately, bypassing all delay rules"
                        data-testid="bot-conv-send-now"
                      >
                        <Send className="w-3.5 h-3.5 mr-1" />
                        {sending ? 'Sending…' : 'Send AI reply now'}
                      </Button>
                    )}
                  </div>
                  {(selectedDoc.messages || []).map((m, i) => (
                    <div key={i} className={`flex gap-2 ${m.role === 'user' ? 'justify-end' : ''}`}>
                      {m.role === 'bot' && <div className="w-6 h-6 rounded-full bg-primary/10 flex items-center justify-center shrink-0"><Bot className="w-3 h-3 text-primary" /></div>}
                      <div className={`max-w-[80%] rounded-lg px-3 py-1.5 text-sm ${m.role === 'user' ? 'bg-primary text-primary-foreground' : 'bg-muted'}`}>
                        <p className="whitespace-pre-wrap text-xs">{m.text}</p>
                        {m.role === 'bot' && m.source && (
                          <Badge variant="outline" className={`mt-1 text-[9px] ${m.source === 'rule' ? 'border-amber-300 text-amber-700' : 'border-purple-300 text-purple-700'}`}>
                            {m.source}
                          </Badge>
                        )}
                      </div>
                      {m.role === 'user' && <div className="w-6 h-6 rounded-full bg-muted flex items-center justify-center shrink-0"><UserIcon className="w-3 h-3" /></div>}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default BotConversations;
