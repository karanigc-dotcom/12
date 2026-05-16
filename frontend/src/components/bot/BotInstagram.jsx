import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { Instagram, Copy, CheckCircle2, AlertCircle, Link2Off } from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const BotInstagram = () => {
  const [config, setConfig] = useState({ connected: false });
  const [webhookInfo, setWebhookInfo] = useState(null);
  const [form, setForm] = useState({ accessToken: '', pageId: '', igAccountId: '' });
  const [saving, setSaving] = useState(false);

  const load = async () => {
    try {
      const [c, w] = await Promise.all([
        axios.get(`${API}/bot/instagram/config`),
        axios.get(`${API}/bot/instagram/webhook-url`),
      ]);
      setConfig(c.data);
      setWebhookInfo(w.data);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to load config');
    }
  };
  useEffect(() => { load(); }, []);

  const save = async () => {
    if (!form.accessToken.trim() || !form.pageId.trim()) {
      toast.error('Access token and page ID are required');
      return;
    }
    setSaving(true);
    try {
      await axios.post(`${API}/bot/instagram/config`, form);
      toast.success('Connected');
      setForm({ accessToken: '', pageId: '', igAccountId: '' });
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  const disconnect = async () => {
    if (!window.confirm('Disconnect Instagram?')) return;
    try {
      await axios.delete(`${API}/bot/instagram/config`);
      toast.success('Disconnected');
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Disconnect failed');
    }
  };

  const copy = (text, label) => {
    navigator.clipboard.writeText(text);
    toast.success(`${label} copied`);
  };

  return (
    <div className="space-y-4 max-w-3xl" data-testid="bot-instagram-page">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><Instagram className="w-6 h-6 text-pink-500" />Instagram Connect</h2>
        <p className="text-sm text-muted-foreground">Connect a Facebook Page + Instagram Business account so the bot can reply via Meta's Graph API.</p>
      </div>

      <Card className={config.connected ? 'border-green-200 bg-green-50/30' : 'border-amber-200 bg-amber-50/30'}>
        <CardContent className="p-4 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm">
            {config.connected
              ? <CheckCircle2 className="w-5 h-5 text-green-600" />
              : <AlertCircle className="w-5 h-5 text-amber-600" />}
            <span>
              <b>Status:</b> {config.connected ? `Connected — page ${config.pageId}` : 'Not connected'}
              {config.accessTokenMasked && <span className="ml-2 text-xs text-muted-foreground">token {config.accessTokenMasked}</span>}
            </span>
          </div>
          {config.connected && (
            <Button size="sm" variant="outline" onClick={disconnect} data-testid="bot-ig-disconnect"><Link2Off className="w-4 h-4 mr-1" />Disconnect</Button>
          )}
        </CardContent>
      </Card>

      {!config.connected && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Manual setup</CardTitle>
            <CardDescription>Paste a page access token, page ID, and Instagram Business account ID from Meta Business Suite.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <Label>Page Access Token</Label>
              <Input value={form.accessToken} onChange={(e) => setForm({ ...form, accessToken: e.target.value })} type="password" placeholder="EAAB…" data-testid="bot-ig-token" />
            </div>
            <div>
              <Label>Page ID</Label>
              <Input value={form.pageId} onChange={(e) => setForm({ ...form, pageId: e.target.value })} placeholder="1234567890" data-testid="bot-ig-pageid" />
            </div>
            <div>
              <Label>Instagram Business Account ID <span className="text-muted-foreground text-xs">(optional)</span></Label>
              <Input value={form.igAccountId} onChange={(e) => setForm({ ...form, igAccountId: e.target.value })} placeholder="17841…" data-testid="bot-ig-iglinkid" />
            </div>
            <Button onClick={save} disabled={saving} data-testid="bot-ig-save">{saving ? 'Saving…' : 'Connect'}</Button>
          </CardContent>
        </Card>
      )}

      {webhookInfo && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Meta webhook setup</CardTitle>
            <CardDescription>Paste these in the Meta developer console (App → Webhooks → Instagram).</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            <div className="flex items-center gap-2">
              <Badge variant="outline" className="shrink-0">Callback URL</Badge>
              <code className="flex-1 bg-muted px-2 py-1 rounded text-xs truncate">{webhookInfo.webhookUrl}</code>
              <Button size="sm" variant="ghost" onClick={() => copy(webhookInfo.webhookUrl, 'Callback URL')} data-testid="bot-ig-copy-url"><Copy className="w-3.5 h-3.5" /></Button>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant="outline" className="shrink-0">Verify Token</Badge>
              <code className="flex-1 bg-muted px-2 py-1 rounded text-xs">{webhookInfo.verifyToken}</code>
              <Button size="sm" variant="ghost" onClick={() => copy(webhookInfo.verifyToken, 'Verify token')} data-testid="bot-ig-copy-token"><Copy className="w-3.5 h-3.5" /></Button>
            </div>
            <p className="text-xs text-muted-foreground pt-1">Subscribe to <code className="bg-muted px-1 rounded">messages</code>, <code className="bg-muted px-1 rounded">messaging_postbacks</code>.</p>
          </CardContent>
        </Card>
      )}
    </div>
  );
};

export default BotInstagram;
