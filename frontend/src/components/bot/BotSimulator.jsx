import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { FlaskConical, Send, Bot, User as UserIcon, RefreshCw } from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const BotSimulator = () => {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [conversationId, setConversationId] = useState(null);
  const [loading, setLoading] = useState(false);
  const scrollRef = useRef(null);

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [messages, loading]);

  const send = async () => {
    const text = input.trim();
    if (!text || loading) return;
    setInput('');
    setMessages((m) => [...m, { role: 'user', text }]);
    setLoading(true);
    try {
      const { data } = await axios.post(`${API}/bot/simulate`, {
        message: text,
        conversationId,
      });
      setConversationId(data.conversationId);
      // If the bot produced a deterministic 3-message concierge handoff
      // (Maps URL → prose → wa.me URL), render each as its own bubble so
      // the simulator preview matches what the customer actually sees on
      // Instagram. The first/last bubbles will be raw URLs — IG renders
      // them as Maps / WhatsApp preview cards in the real client.
      const msgs = Array.isArray(data.messages) && data.messages.length > 1 ? data.messages : null;
      if (msgs) {
        setMessages((m) => [
          ...m,
          ...msgs.map((text, idx) => ({
            role: 'bot',
            text,
            source: data.source,
            ruleName: data.ruleName,
            ms: idx === 0 ? data.responseTimeMs : null,
            bubbleIdx: idx + 1,
            bubbleTotal: msgs.length,
          })),
        ]);
      } else {
        setMessages((m) => [
          ...m,
          {
            role: 'bot',
            text: data.response,
            source: data.source,
            ruleName: data.ruleName,
            ms: data.responseTimeMs,
          },
        ]);
      }
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Simulator failed');
      setMessages((m) => m.slice(0, -1));
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    setMessages([]);
    setConversationId(null);
    setInput('');
  };

  return (
    <div className="space-y-4 max-w-3xl" data-testid="bot-simulator-page">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-2"><FlaskConical className="w-6 h-6 text-purple-500" />Simulator</h2>
          <p className="text-sm text-muted-foreground">Test the bot's reply pipeline. Keyword rules run first, GPT-5.2 falls back when nothing matches.</p>
        </div>
        <Button variant="outline" size="sm" onClick={reset} disabled={messages.length === 0} data-testid="bot-sim-reset">
          <RefreshCw className="w-4 h-4 mr-1" />Reset
        </Button>
      </div>

      <Card>
        <CardContent className="p-0">
          <div ref={scrollRef} className="h-[60vh] overflow-y-auto p-4 space-y-3 bg-muted/20" data-testid="bot-sim-messages">
            {messages.length === 0 && !loading && (
              <div className="flex items-center justify-center h-full text-center text-sm text-muted-foreground">
                Start a conversation. Try: <code className="bg-muted px-1.5 py-0.5 rounded ml-1">where is your store</code>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`flex gap-2 ${m.role === 'user' ? 'justify-end' : ''}`}>
                {m.role === 'bot' && <div className="w-7 h-7 rounded-full bg-primary/10 flex items-center justify-center shrink-0"><Bot className="w-3.5 h-3.5 text-primary" /></div>}
                <div className={`max-w-[75%] rounded-lg px-3 py-2 text-sm ${m.role === 'user' ? 'bg-primary text-primary-foreground' : 'bg-background border'}`}>
                  <p className="whitespace-pre-wrap">{m.text}</p>
                  {m.role === 'bot' && (
                    <div className="flex items-center gap-1.5 mt-1.5 text-[10px] flex-wrap">
                      <Badge variant="outline" className={m.source === 'rule' ? 'border-amber-300 text-amber-700' : m.source === 'concierge_handoff' ? 'border-emerald-300 text-emerald-700' : 'border-purple-300 text-purple-700'}>
                        {m.source === 'rule' ? `rule · ${m.ruleName || 'unnamed'}` : m.source === 'concierge_handoff' ? `concierge · 3-bubble handoff` : 'GPT-5.2'}
                      </Badge>
                      {m.bubbleTotal > 1 && (
                        <Badge variant="outline" className="border-emerald-300 text-emerald-700 text-[9px]">bubble {m.bubbleIdx}/{m.bubbleTotal}</Badge>
                      )}
                      {m.ms != null && <span className="text-muted-foreground">{m.ms}ms</span>}
                    </div>
                  )}
                </div>
                {m.role === 'user' && <div className="w-7 h-7 rounded-full bg-muted flex items-center justify-center shrink-0"><UserIcon className="w-3.5 h-3.5" /></div>}
              </div>
            ))}
            {loading && (
              <div className="flex gap-2">
                <div className="w-7 h-7 rounded-full bg-primary/10 flex items-center justify-center shrink-0"><Bot className="w-3.5 h-3.5 text-primary animate-pulse" /></div>
                <div className="bg-background border rounded-lg px-3 py-2 text-sm text-muted-foreground italic">Thinking…</div>
              </div>
            )}
          </div>
          <div className="border-t p-3 flex gap-2">
            <Input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && send()}
              placeholder="Type a test message…"
              disabled={loading}
              data-testid="bot-sim-input"
            />
            <Button onClick={send} disabled={loading || !input.trim()} data-testid="bot-sim-send">
              <Send className="w-4 h-4" />
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};

export default BotSimulator;
