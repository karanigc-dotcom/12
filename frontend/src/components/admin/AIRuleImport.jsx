import { useState, useEffect, useRef, useCallback } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Input } from '@/components/ui/input';
import {
  Sparkles, FileSpreadsheet, Upload, Loader2, Save,
  MessageSquare, X, FileText, CheckCircle2, AlertCircle, History,
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const formatINR = n => `₹${Number(n || 0).toLocaleString('en-IN')}`;

// ─── Compact rule preview chip ────────────────────────────────────
function RulePreview({ rule, onEdit, onRemove, idx }) {
  return (
    <Card data-testid="ai-rule-preview">
      <CardContent className="p-4">
        <div className="flex justify-between items-start gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap mb-2">
              <p className="font-medium text-sm truncate">{rule.name || `Rule ${idx + 1}`}</p>
              <Badge variant="outline" className="text-xs">{rule.incentiveType}</Badge>
              <Badge variant="outline" className="text-xs">{rule.applicableTo}</Badge>
              {rule.priceCondition && rule.priceCondition !== 'none' && (
                <Badge variant="outline" className="text-xs">{rule.priceCondition}</Badge>
              )}
            </div>
            <div className="text-xs text-muted-foreground space-y-0.5">
              {rule.brands?.length > 0 && <div>Brands: <span className="font-medium">{rule.brands.join(', ')}</span></div>}
              {rule.categories?.length > 0 && <div>Categories: <span className="font-medium">{rule.categories.join(', ')}</span></div>}
              {rule.capacityMinTons && <div>Capacity ≥ <span className="font-medium">{rule.capacityMinTons}T</span></div>}
              {(rule.minVspPrice || rule.maxVspPrice) && (
                <div>VSP Price: <span className="font-medium">{formatINR(rule.minVspPrice || 0)} – {formatINR(rule.maxVspPrice || 0)}</span></div>
              )}
              <div className="flex gap-3 flex-wrap pt-1">
                {rule.promoterRate != null && <span>Promoter: <span className="font-medium">{formatINR(rule.promoterRate)}</span></span>}
                {rule.managerRate != null && <span>Manager: <span className="font-medium">{formatINR(rule.managerRate)}</span></span>}
                {rule.rate != null && rule.promoterRate == null && <span>Rate: <span className="font-medium">{rule.rate}</span></span>}
                {rule.slabs?.length > 0 && <span>Slabs: <span className="font-medium">{rule.slabs.length}</span></span>}
                {rule.minMonthlyUnits != null && <span>Min/mo: <span className="font-medium">{rule.minMonthlyUnits}</span></span>}
                {rule.maxDiscountPercent != null && <span>Max discount: <span className="font-medium">{rule.maxDiscountPercent}%</span></span>}
                {rule.penaltyReductionIfEolBelow != null && <span>EOL penalty: <span className="font-medium">{'<'}{rule.penaltyReductionIfEolBelow}%</span></span>}
              </div>
              <div className="pt-1">Valid: {rule.validFrom} → {rule.validTo}</div>
              {rule._aiNotes && (
                <div className="pt-1 text-amber-700 italic">💡 {rule._aiNotes}</div>
              )}
            </div>
          </div>
          <div className="flex gap-1 shrink-0">
            <Button size="sm" variant="ghost" onClick={onEdit} data-testid="ai-rule-edit-json"><FileText className="w-3.5 h-3.5" /></Button>
            <Button size="sm" variant="ghost" onClick={onRemove} className="text-red-600"><X className="w-3.5 h-3.5" /></Button>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

// ─── Main component ───────────────────────────────────────────────
export default function AIRuleImport() {
  const fileRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [rules, setRules] = useState([]);
  const [textInput, setTextInput] = useState('');
  const [chatMsg, setChatMsg] = useState('');
  const [chatHistory, setChatHistory] = useState([]);
  const [editJson, setEditJson] = useState(null);
  const [recentSessions, setRecentSessions] = useState([]);

  const fetchRecent = useCallback(async () => {
    try {
      const r = await axios.get(`${API}/admin/incentive/rule-sessions?limit=10`);
      setRecentSessions(r.data.sessions || []);
    } catch {/* silent */}
  }, []);

  useEffect(() => { fetchRecent(); }, [fetchRecent]);

  const POLL_INTERVAL_MS = 4000;
  const POLL_MAX_TRIES = 75; // ~5 minutes

  const pollSession = async (id) => {
    for (let i = 0; i < POLL_MAX_TRIES; i++) {
      try {
        const r = await axios.get(`${API}/admin/incentive/rule-sessions/${id}`);
        const status = r.data.status;
        if (status === 'completed') {
          setRules(r.data.rules || []);
          toast.success(`AI extracted ${(r.data.rules || []).length} rules via ${r.data.modelUsed || 'AI'}`);
          fetchRecent();
          return true;
        }
        if (status === 'failed') {
          const err = r.data.error || 'AI parsing failed';
          toast.error(err, { duration: 12000 });
          if (r.data.errorDetail?.attempts) {
            console.error('AI parse attempts:', r.data.errorDetail.attempts);
          }
          return false;
        }
        // status === 'parsing' → keep polling
      } catch (e) {
        console.warn('Poll error', e);
      }
      await new Promise(res => setTimeout(res, POLL_INTERVAL_MS));
    }
    toast.error('AI parser timed out after 5 minutes. Try again or paste rules as text.', { duration: 12000 });
    return false;
  };

  const uploadFile = async (file) => {
    if (!file) return;
    const ok = ['.pptx', '.pdf', '.txt', '.md'].some(ext => file.name.toLowerCase().endsWith(ext));
    if (!ok) {
      toast.error('Supported: .pptx, .pdf, .txt, .md');
      return;
    }
    setBusy(true);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const r = await axios.post(`${API}/admin/incentive/rules-from-document`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 60000,
      });
      const id = r.data.sessionId;
      setSessionId(id);
      setRules([]);
      setChatHistory([]);
      toast.info(`Parsing ${file.name} — extracted ${r.data.extractedTextChars} characters. AI is reading…`, { duration: 6000 });
      await pollSession(id);
    } catch (e) {
      const detail = e.response?.data?.detail;
      const msg = (typeof detail === 'object' && detail?.message) ? detail.message
        : (typeof detail === 'string') ? detail
        : (e.code === 'ECONNABORTED' ? 'Upload request timed out' : e.message);
      toast.error(msg, { duration: 10000 });
      console.error('AI parse failed', e.response?.data || e);
    } finally { setBusy(false); }
  };

  const parseText = async () => {
    if (!textInput.trim()) {
      toast.error('Type or paste some text first');
      return;
    }
    setBusy(true);
    try {
      const r = await axios.post(`${API}/admin/incentive/rules-from-text`, { text: textInput }, {
        timeout: 60000,
      });
      const id = r.data.sessionId;
      setSessionId(id);
      setRules([]);
      setChatHistory([]);
      toast.info('AI is reading your text — usually 10–30 seconds…', { duration: 6000 });
      await pollSession(id);
    } catch (e) {
      const detail = e.response?.data?.detail;
      const msg = (typeof detail === 'object' && detail?.message) ? detail.message
        : (typeof detail === 'string') ? detail
        : e.message;
      toast.error(msg, { duration: 10000 });
      console.error('AI parse failed', e.response?.data || e);
    } finally { setBusy(false); }
  };

  const sendChat = async () => {
    if (!chatMsg.trim() || !sessionId) return;
    const userMsg = chatMsg;
    setChatMsg('');
    setBusy(true);
    setChatHistory(h => [...h, { role: 'user', text: userMsg }]);
    try {
      const r = await axios.post(`${API}/admin/incentive/rules-chat`, {
        sessionId, message: userMsg,
      });
      setRules(r.data.rules || []);
      setChatHistory(h => [...h, { role: 'ai', text: `Updated — now ${r.data.ruleCount} rule(s)` }]);
    } catch (e) {
      setChatHistory(h => [...h, { role: 'ai', text: `Error: ${e.response?.data?.detail?.message || e.message}`, isError: true }]);
    } finally { setBusy(false); }
  };

  const saveRules = async () => {
    if (!rules.length || !sessionId) return;
    if (!window.confirm(
      `Save ${rules.length} rule(s) to the live Incentive Rules collection? You can still edit them individually afterwards on the Incentive Management page.`
    )) return;
    setBusy(true);
    try {
      const r = await axios.post(`${API}/admin/incentive/save-rules`, { sessionId, rules });
      toast.success(`Saved ${r.data.inserted} rule(s)`);
      if (r.data.errors?.length) {
        toast.error(`${r.data.errors.length} rule(s) had errors — check console`);
        console.error('Save errors', r.data.errors);
      }
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Save failed');
    } finally { setBusy(false); }
  };

  const loadSession = async (id) => {
    setBusy(true);
    try {
      const r = await axios.get(`${API}/admin/incentive/rule-sessions/${id}`);
      setSessionId(id);
      setRules(r.data.rules || []);
      setChatHistory((r.data.chatHistory || []).flatMap(c => ([
        { role: 'user', text: c.userMessage },
        { role: 'ai', text: 'Updated ✓' },
      ])));
      toast.success('Session loaded');
    } catch (e) {
      toast.error('Failed to load session');
    } finally { setBusy(false); }
  };

  const removeRule = (idx) => {
    setRules(rules.filter((_, i) => i !== idx));
  };

  return (
    <div className="space-y-6" data-testid="ai-rule-import">
      <div>
        <h2 className="text-2xl font-semibold flex items-center gap-2">
          <Sparkles className="w-6 h-6" /> AI Rule Import
        </h2>
        <p className="text-sm text-muted-foreground mt-1">
          Upload a PPT / PDF or paste your incentive scheme — GPT-5.2 converts it to structured rules. Edit with natural language before saving.
        </p>
      </div>

      {/* Input row: file OR text */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardContent className="p-6 space-y-3">
            <h3 className="font-medium text-sm">Upload incentive document</h3>
            <p className="text-xs text-muted-foreground">.pptx, .pdf, .txt — AI will read every slide / page.</p>
            <input
              ref={fileRef}
              type="file"
              accept=".pptx,.pdf,.txt,.md"
              className="hidden"
              onChange={e => uploadFile(e.target.files?.[0])}
              data-testid="ai-file-input"
            />
            <Button
              onClick={() => fileRef.current?.click()}
              disabled={busy}
              data-testid="ai-upload-btn"
              className="w-full"
            >
              {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Upload className="w-4 h-4 mr-2" />}
              {busy ? 'AI parsing in background…' : 'Choose file'}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6 space-y-3">
            <h3 className="font-medium text-sm">Or paste plain text</h3>
            <Textarea
              value={textInput}
              onChange={e => setTextInput(e.target.value)}
              placeholder="Paste your scheme text here…&#10;e.g.&#10;'AC HAIER 1.5T and above — ₹400/unit (ISD + SM, at VSP only).'"
              rows={6}
              className="font-mono text-xs"
              data-testid="ai-text-input"
            />
            <Button onClick={parseText} disabled={busy || !textInput.trim()} className="w-full" data-testid="ai-parse-text-btn">
              {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Sparkles className="w-4 h-4 mr-2" />}
              Parse with AI
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Active session — rules + chat */}
      {sessionId && (
        <>
          <Card data-testid="ai-session-active">
            <CardContent className="p-6 space-y-4">
              <div className="flex justify-between items-center">
                <div>
                  <h3 className="font-medium text-sm flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    Active session: <code className="font-mono text-xs bg-muted px-1.5 py-0.5 rounded">{sessionId}</code>
                  </h3>
                  <p className="text-xs text-muted-foreground mt-1">{rules.length} rule(s) ready · refine with chat below or remove individual rules · then click Save</p>
                </div>
                <Button onClick={saveRules} disabled={busy || !rules.length} data-testid="ai-save-rules-btn">
                  {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Save className="w-4 h-4 mr-2" />}
                  Save {rules.length} rule(s)
                </Button>
              </div>

              {/* Rule previews */}
              <div className="space-y-2">
                {rules.length === 0 ? (
                  <p className="text-sm text-muted-foreground italic">No rules parsed yet.</p>
                ) : rules.map((r, i) => (
                  <RulePreview
                    key={i}
                    idx={i}
                    rule={r}
                    onRemove={() => removeRule(i)}
                    onEdit={() => setEditJson({ idx: i, json: JSON.stringify(r, null, 2) })}
                  />
                ))}
              </div>

              {/* JSON-edit modal */}
              {editJson != null && (
                <Card className="border-amber-200 bg-amber-50/30">
                  <CardContent className="p-4 space-y-2">
                    <p className="text-xs font-medium">Edit Rule #{editJson.idx + 1} JSON</p>
                    <Textarea
                      value={editJson.json}
                      onChange={e => setEditJson({ ...editJson, json: e.target.value })}
                      rows={14}
                      className="font-mono text-xs"
                      data-testid="ai-rule-edit-json-input"
                    />
                    <div className="flex gap-2">
                      <Button size="sm" onClick={() => {
                        try {
                          const parsed = JSON.parse(editJson.json);
                          const next = [...rules];
                          next[editJson.idx] = parsed;
                          setRules(next);
                          setEditJson(null);
                          toast.success('Rule updated');
                        } catch (e) {
                          toast.error('Invalid JSON');
                        }
                      }}>Apply</Button>
                      <Button size="sm" variant="outline" onClick={() => setEditJson(null)}>Cancel</Button>
                    </div>
                  </CardContent>
                </Card>
              )}
            </CardContent>
          </Card>

          {/* Chat refinement */}
          <Card>
            <CardContent className="p-6 space-y-3">
              <h3 className="font-medium text-sm flex items-center gap-2">
                <MessageSquare className="w-4 h-4" /> Refine with natural language
              </h3>
              <p className="text-xs text-muted-foreground">
                Examples: "Change AC rate to ₹600", "Add a slab at 50 units = ₹2000", "Remove the cooler rule", "Set validFrom to 2026-04-01 for all rules"
              </p>

              {chatHistory.length > 0 && (
                <div className="space-y-2 max-h-64 overflow-y-auto border rounded-md p-3 bg-muted/20">
                  {chatHistory.map((m, i) => (
                    <div key={i} className={`text-xs ${m.role === 'user' ? 'text-blue-900' : m.isError ? 'text-red-600' : 'text-emerald-700'}`}>
                      <span className="font-medium">{m.role === 'user' ? 'You' : 'AI'}:</span> {m.text}
                    </div>
                  ))}
                </div>
              )}

              <div className="flex gap-2">
                <Input
                  value={chatMsg}
                  onChange={e => setChatMsg(e.target.value)}
                  onKeyDown={e => e.key === 'Enter' && !busy && sendChat()}
                  placeholder="Type your refinement…"
                  className="flex-1"
                  disabled={busy}
                  data-testid="ai-chat-input"
                />
                <Button onClick={sendChat} disabled={busy || !chatMsg.trim()} data-testid="ai-chat-send-btn">
                  {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Send'}
                </Button>
              </div>
            </CardContent>
          </Card>
        </>
      )}

      {/* Recent sessions */}
      <Card>
        <CardContent className="p-6">
          <h3 className="font-medium text-sm flex items-center gap-2 mb-3">
            <History className="w-4 h-4" /> Recent AI sessions
          </h3>
          {recentSessions.length === 0 ? (
            <p className="text-xs text-muted-foreground italic">No sessions yet.</p>
          ) : (
            <div className="space-y-1.5">
              {recentSessions.map(s => (
                <div key={s.sessionId} className="flex items-center justify-between text-xs border-b pb-1.5 last:border-0" data-testid="ai-session-row">
                  <div className="flex-1 min-w-0">
                    <code className="font-mono">{s.sessionId.slice(0, 32)}</code>
                    <span className="ml-2 text-muted-foreground">{s.source || ''}</span>
                    <span className="ml-2 text-muted-foreground">· {s.createdByEmail}</span>
                    <span className="ml-2 text-muted-foreground">· {(s.rules || []).length} rule(s)</span>
                  </div>
                  <Button size="sm" variant="ghost" onClick={() => loadSession(s.sessionId)}>Load</Button>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
