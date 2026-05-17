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
  { id: 'all', label: 'All' },
  { id: 'live', label: 'Live IG' },
  { id: 'simulation', label: 'Simulator' },
];

const BotConversations = () => {
  const [list, setList] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [kind, setKind] = useState('all');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const debounceRef = useRef(null);

  const loadList = async (override) => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        kind: override?.kind ?? kind,
        search: override?.search ?? search,
      });
      const { data } = await axios.get(`${API}/bot/conversations?${params}`);
      setList(data || []);
    } catch (e) {
      // eslint-disable-next-line no-console
      console.debug('conv list failed', e?.message);
    } finally {
      setLoading(false);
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
        toast.success(`Sent (${data.source}, ${data.responseMs}ms${tag}): ${data.reply.slice(0, 80)}`);
        // Refresh the detail view to show the new reply
        await openConv(selectedDoc.id);
        loadList();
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
        </CardContent>
      </Card>
    </div>
  );
};

export default BotConversations;
