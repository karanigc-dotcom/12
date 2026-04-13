import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { toast } from 'sonner';
import { Bot, Send, Loader2, Clock, ChevronDown, Sparkles } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const EXAMPLE_QUERIES = [
  "What is the task compliance rate this week?",
  "Show me unresolved mobile audit failures",
  "Which promoters were absent most in the last 30 days?",
  "How many store visits were completed this month?",
  "What is the sales summary for this month?",
  "Show promoter incentive payouts for this month",
  "Which stores have not been visited this month?",
  "Brand-wise sales breakdown for last 7 days",
];

const AIAssistant = () => {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState([]);
  const [showHistory, setShowHistory] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [msgCounter, setMsgCounter] = useState(0);
  const messagesEndRef = useRef(null);

  useEffect(() => { fetchHistory(); }, []);
  useEffect(() => { messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages]);

  const fetchHistory = async () => {
    try { const r = await axios.get(`${API}/ai/history?limit=30`); setHistory(r.data); }
    catch (err) { devLog("Fetch error:", err.message); }
  };

  const handleSend = async (question) => {
    const q = question || input.trim();
    if (!q) return;

    const userMsgId = `msg-${Date.now()}-user`;
    setMessages(prev => [...prev, { id: userMsgId, role: 'user', text: q }]);
    setInput('');
    setLoading(true);

    try {
      const r = await axios.post(`${API}/ai/chat`, { question: q, sessionId });
      if (!sessionId) setSessionId(r.data.sessionId);
      const asstMsgId = `msg-${Date.now()}-asst`;
      setMessages(prev => [...prev, {
        id: asstMsgId,
        role: 'assistant',
        text: r.data.response,
        intent: r.data.intent,
        data: r.data.data,
      }]);
      fetchHistory();
    } catch (e) {
      const detail = e.response?.data?.detail || 'Failed to get response';
      const errMsgId = `msg-${Date.now()}-err`;
      setMessages(prev => [...prev, { id: errMsgId, role: 'assistant', text: `Error: ${detail}`, error: true }]);
      toast.error(detail);
    } finally { setLoading(false); }
  };

  const handleKeyDown = (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend(); } };

  const loadFromHistory = (h) => {
    setMessages([{ role: 'user', text: h.question }, { role: 'assistant', text: h.response, intent: h.intent, data: h.queryResults }]);
    setShowHistory(false);
  };

  return (
    <div className="flex flex-col h-[calc(100vh-120px)]">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Bot className="w-6 h-6 text-primary" />
          <h2 className="text-2xl font-semibold">AI Retail Assistant</h2>
        </div>
        <Button variant="outline" size="sm" onClick={() => setShowHistory(!showHistory)}>
          <Clock className="w-4 h-4 mr-1" />{showHistory ? 'Hide' : 'History'}
        </Button>
      </div>

      <div className="flex-1 flex gap-4 min-h-0">
        {/* Chat area */}
        <div className="flex-1 flex flex-col min-h-0">
          <div className="flex-1 overflow-y-auto space-y-4 pb-4 pr-2">
            {messages.length === 0 && (
              <div className="text-center py-12 space-y-6">
                <Bot className="w-16 h-16 text-primary/30 mx-auto" />
                <div>
                  <h3 className="text-lg font-semibold">Ask me anything about your retail operations</h3>
                  <p className="text-sm text-muted-foreground mt-1">I can analyze task compliance, audits, promoter attendance, store visits, sales, and incentives</p>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 max-w-2xl mx-auto">
                  {EXAMPLE_QUERIES.map((q) => (
                    <button key={q} onClick={() => handleSend(q)}
                      className="text-left p-3 rounded-lg border bg-muted/50 hover:bg-primary/5 hover:border-primary/30 transition-colors text-sm">
                      <Sparkles className="w-3 h-3 inline mr-2 text-primary" />{q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg) => (
              <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-[85%] rounded-xl px-4 py-3 ${
                  msg.role === 'user'
                    ? 'bg-primary text-primary-foreground'
                    : msg.error ? 'bg-red-50 text-red-700 border border-red-200' : 'bg-muted'
                }`}>
                  {msg.role === 'assistant' ? (
                    <div className="prose prose-sm max-w-none dark:prose-invert">
                      <ReactMarkdown>{msg.text}</ReactMarkdown>
                      {msg.intent && (
                        <div className="mt-2 pt-2 border-t flex items-center gap-2 text-xs text-muted-foreground">
                          <span className="px-1.5 py-0.5 bg-primary/10 rounded text-primary">{msg.intent}</span>
                          {msg.data?.dateRange && <span>{msg.data.dateRange}</span>}
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="text-sm">{msg.text}</p>
                  )}
                </div>
              </div>
            ))}

            {loading && (
              <div className="flex justify-start">
                <div className="bg-muted rounded-xl px-4 py-3 flex items-center gap-2">
                  <Loader2 className="w-4 h-4 animate-spin text-primary" />
                  <span className="text-sm text-muted-foreground">Analyzing your data...</span>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Input */}
          <div className="border-t pt-3">
            <div className="flex gap-2">
              <Input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={handleKeyDown}
                placeholder="Ask about task compliance, audits, promoter absence, sales..." disabled={loading}
                className="flex-1" data-testid="ai-chat-input" />
              <Button onClick={() => handleSend()} disabled={loading || !input.trim()} className="btn-primary" data-testid="ai-send-btn">
                {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              </Button>
            </div>
          </div>
        </div>

        {/* History sidebar */}
        {showHistory && (
          <div className="w-72 border-l pl-4 overflow-y-auto">
            <h3 className="text-sm font-semibold mb-3">Recent Queries</h3>
            {history.length === 0 ? (
              <p className="text-xs text-muted-foreground">No history yet</p>
            ) : (
              <div className="space-y-2">
                {history.map((h) => (
                  <button key={`${h.timestamp}-${h.question?.slice(0, 20)}`} onClick={() => loadFromHistory(h)}
                    className="w-full text-left p-2 rounded-lg border hover:bg-muted/50 transition-colors">
                    <p className="text-xs font-medium truncate">{h.question}</p>
                    <div className="flex items-center gap-2 mt-1">
                      <span className="text-[10px] px-1 py-0.5 bg-primary/10 rounded text-primary">{h.intent}</span>
                      <span className="text-[10px] text-muted-foreground">{new Date(h.timestamp).toLocaleDateString()}</span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export default AIAssistant;
