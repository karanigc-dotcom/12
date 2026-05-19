/**
 * BotGuardrailSettings — admin-only card for editing the live-bot
 * guardrails. Surfaces every knob persisted in `ig_config.bot_settings`:
 *   • Active hours (IST start/end)
 *   • Hourly reply cap
 *   • Inbox poll interval range
 *   • Pre-reply delays per priority bucket
 *
 * Saves via PUT /api/bot/automation/settings — the running bot picks up
 * the new values on its next loop iteration without a restart.
 */
import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Sliders, Save, RotateCcw } from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const FIELD_GROUPS = [
  {
    title: 'Active hours (IST)',
    desc: 'Bot only sends DMs during these hours — outside this window it sleeps.',
    fields: [
      { key: 'startHour', label: 'Start hour', min: 0, max: 23 },
      { key: 'startMinute', label: 'Start minute', min: 0, max: 59 },
      { key: 'endHour', label: 'End hour', min: 0, max: 23 },
      { key: 'endMinute', label: 'End minute', min: 0, max: 59 },
    ],
  },
  {
    title: 'Rate limits',
    desc: 'Caps to avoid Instagram bot-detection. Lower = safer, higher = faster response.',
    fields: [
      { key: 'maxRepliesPerHour', label: 'Max replies per hour', min: 1, max: 60 },
      { key: 'pollMin', label: 'Min poll interval (sec)', min: 10, max: 600 },
      { key: 'pollMax', label: 'Max poll interval (sec)', min: 10, max: 600 },
    ],
  },
  {
    title: 'High-priority delay (sec)',
    desc: 'Buying-intent messages — price, buy, order, payment. Replied to fastest.',
    fields: [
      { key: 'highPriorityDelayMin', label: 'Min wait', min: 0, max: 300 },
      { key: 'highPriorityDelayMax', label: 'Max wait', min: 0, max: 300 },
    ],
  },
  {
    title: 'Medium-priority delay (sec)',
    desc: 'Location / availability / store-info questions.',
    fields: [
      { key: 'mediumPriorityDelayMin', label: 'Min wait', min: 0, max: 600 },
      { key: 'mediumPriorityDelayMax', label: 'Max wait', min: 0, max: 600 },
    ],
  },
  {
    title: 'Low-priority delay (sec)',
    desc: 'Casual messages, greetings, unclear intent.',
    fields: [
      { key: 'lowPriorityDelayMin', label: 'Min wait', min: 0, max: 900 },
      { key: 'lowPriorityDelayMax', label: 'Max wait', min: 0, max: 900 },
    ],
  },
];

const BotGuardrailSettings = () => {
  const [settings, setSettings] = useState(null);
  const [original, setOriginal] = useState(null);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    try {
      const { data } = await axios.get(`${API}/bot/automation/settings`);
      setSettings(data);
      setOriginal(data);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to load settings');
    }
  };
  useEffect(() => { load(); }, []);

  const onChange = (key, val) => {
    const num = Number(val);
    setSettings((s) => ({ ...s, [key]: isNaN(num) ? 0 : num }));
  };

  const save = async () => {
    // Light client-side validation so we catch obvious typos before the round trip.
    const errs = [];
    if (settings.pollMin > settings.pollMax) errs.push('Poll min must be ≤ poll max');
    if (settings.highPriorityDelayMin > settings.highPriorityDelayMax) errs.push('High-priority min must be ≤ max');
    if (settings.mediumPriorityDelayMin > settings.mediumPriorityDelayMax) errs.push('Medium-priority min must be ≤ max');
    if (settings.lowPriorityDelayMin > settings.lowPriorityDelayMax) errs.push('Low-priority min must be ≤ max');
    if (errs.length) { toast.error(errs[0]); return; }

    // Soft warning — aggressive poll intervals trigger IG rate-limits + shadow bans.
    // We don't BLOCK the save (admins may want fast polling for tests), just warn.
    if (settings.pollMin < 30) {
      const ok = window.confirm(
        `⚠️ Risky poll interval\n\n` +
        `Min poll = ${settings.pollMin}s is below the safe threshold of 30s. ` +
        `Polling Instagram this often (~${Math.round(60 / settings.pollMin)}× per minute) is well above what a single IG account can sustain — ` +
        `it commonly triggers session_expired errors and shadow-bans within hours.\n\n` +
        `Recommended: 60–120s. Default: 90s.\n\n` +
        `Save anyway?`
      );
      if (!ok) { return; }
    }

    setSaving(true);
    try {
      const { data } = await axios.put(`${API}/bot/automation/settings`, settings);
      setSettings(data);
      setOriginal(data);
      toast.success('Settings saved — live bot picks up on next loop');
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  const reset = () => setSettings(original);

  if (!settings) {
    return (
      <Card>
        <CardContent className="p-6 text-center text-sm text-muted-foreground">Loading guardrail settings…</CardContent>
      </Card>
    );
  }

  const dirty = JSON.stringify(settings) !== JSON.stringify(original);

  return (
    <Card data-testid="bot-guardrails-card">
      <CardHeader className="pb-3 flex flex-row items-start justify-between gap-2">
        <div>
          <CardTitle className="text-base flex items-center gap-2"><Sliders className="w-4 h-4 text-blue-500" />Bot guardrails</CardTitle>
          <CardDescription>Active hours, hourly cap, poll interval & per-priority reply delays. Live bot picks up changes on its next loop iteration.</CardDescription>
        </div>
        <div className="flex gap-1">
          <Button variant="outline" size="sm" onClick={reset} disabled={!dirty || saving} data-testid="bot-guardrails-reset">
            <RotateCcw className="w-3.5 h-3.5 mr-1" />Reset
          </Button>
          <Button size="sm" onClick={save} disabled={!dirty || saving} data-testid="bot-guardrails-save">
            <Save className="w-3.5 h-3.5 mr-1" />{saving ? 'Saving…' : 'Save'}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        {FIELD_GROUPS.map((group) => (
          <div key={group.title} className="space-y-2">
            <div>
              <p className="text-sm font-semibold">{group.title}</p>
              <p className="text-xs text-muted-foreground">{group.desc}</p>
            </div>
            {/* Inline warning when the saved poll interval is below the
                30-second safe threshold — surfaces the risk without
                blocking power-user overrides. */}
            {group.title === 'Rate limits' && settings.pollMin < 30 && (
              <div className="flex items-start gap-2 p-2.5 rounded-md bg-amber-50 border border-amber-200 text-xs text-amber-800" data-testid="bot-aggressive-poll-warning">
                <span className="text-base leading-none">⚠️</span>
                <div>
                  <p className="font-medium">Aggressive poll interval ({settings.pollMin}s)</p>
                  <p className="opacity-90">Polling Instagram every {settings.pollMin}s is ~{Math.round(60 / Math.max(1, settings.pollMin))}× per minute — far above what a single account can sustain. Common consequences: `session_expired` errors, shadow-ban, account flag. <span className="font-medium">Recommended: 60–120s.</span></p>
                </div>
              </div>
            )}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
              {group.fields.map((f) => (
                <div key={f.key}>
                  <Label className="text-xs text-muted-foreground">{f.label}</Label>
                  <Input
                    type="number"
                    min={f.min}
                    max={f.max}
                    value={settings[f.key] ?? ''}
                    onChange={(e) => onChange(f.key, e.target.value)}
                    className="h-8 text-sm"
                    data-testid={`bot-guardrails-${f.key}`}
                  />
                </div>
              ))}
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
};

export default BotGuardrailSettings;
