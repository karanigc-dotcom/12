import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Switch } from '@/components/ui/switch';
import { Badge } from '@/components/ui/badge';
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription,
} from '@/components/ui/dialog';
import { Plus, Edit2, Trash2, Zap, Variable } from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const empty = { id: null, name: '', keywords: '', responseTemplate: '', priority: 0, active: true };

const BotRules = () => {
  const [rules, setRules] = useState([]);
  const [templateVars, setTemplateVars] = useState([]);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [form, setForm] = useState(empty);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    try {
      const [r, v] = await Promise.all([
        axios.get(`${API}/bot/rules`),
        axios.get(`${API}/bot/template-variables`),
      ]);
      setRules(r.data || []);
      setTemplateVars(v.data?.variables || []);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to load rules');
    }
  };
  useEffect(() => { load(); }, []);

  const openCreate = () => { setForm(empty); setDialogOpen(true); };
  const openEdit = (rule) => {
    setForm({
      id: rule.id,
      name: rule.name,
      keywords: (rule.keywords || []).join(', '),
      responseTemplate: rule.responseTemplate,
      priority: rule.priority || 0,
      active: rule.active,
    });
    setDialogOpen(true);
  };
  const save = async () => {
    if (!form.name.trim() || !form.responseTemplate.trim()) {
      toast.error('Name and response template are required');
      return;
    }
    setLoading(true);
    try {
      const payload = {
        name: form.name.trim(),
        keywords: form.keywords.split(',').map((k) => k.trim()).filter(Boolean),
        responseTemplate: form.responseTemplate,
        priority: Number(form.priority) || 0,
        active: !!form.active,
      };
      if (form.id) {
        await axios.put(`${API}/bot/rules/${form.id}`, payload);
        toast.success('Rule updated');
      } else {
        await axios.post(`${API}/bot/rules`, payload);
        toast.success('Rule created');
      }
      setDialogOpen(false);
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Save failed');
    } finally {
      setLoading(false);
    }
  };
  const remove = async (id) => {
    if (!window.confirm('Delete this rule?')) return;
    try {
      await axios.delete(`${API}/bot/rules/${id}`);
      toast.success('Rule deleted');
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Delete failed');
    }
  };
  const insertVar = (name) => {
    setForm((f) => ({ ...f, responseTemplate: (f.responseTemplate || '') + name }));
  };

  return (
    <div className="space-y-4" data-testid="bot-rules-page">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-2"><Zap className="w-6 h-6 text-amber-500" />Reply Rules</h2>
          <p className="text-sm text-muted-foreground">Keyword-triggered auto-replies for Instagram DMs. Highest priority wins.</p>
        </div>
        <Button onClick={openCreate} data-testid="bot-rule-new-btn"><Plus className="w-4 h-4 mr-1" />New Rule</Button>
      </div>

      <Card>
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/40">
                <th className="text-left p-3">Priority</th>
                <th className="text-left p-3">Name</th>
                <th className="text-left p-3">Keywords</th>
                <th className="text-left p-3 hidden md:table-cell">Response preview</th>
                <th className="text-left p-3">Status</th>
                <th className="text-right p-3 w-32">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {rules.map((r) => (
                <tr key={r.id} data-testid={`bot-rule-row-${r.id}`}>
                  <td className="p-3"><Badge variant="outline">{r.priority || 0}</Badge></td>
                  <td className="p-3 font-medium">{r.name}</td>
                  <td className="p-3">
                    <div className="flex flex-wrap gap-1 max-w-xs">
                      {(r.keywords || []).slice(0, 4).map((k) => (
                        <Badge key={k} variant="secondary" className="text-[10px]">{k}</Badge>
                      ))}
                      {r.keywords?.length > 4 && <Badge variant="secondary" className="text-[10px]">+{r.keywords.length - 4}</Badge>}
                    </div>
                  </td>
                  <td className="p-3 text-muted-foreground hidden md:table-cell max-w-md truncate">{r.responseTemplate}</td>
                  <td className="p-3">{r.active ? <Badge className="bg-green-100 text-green-700">Active</Badge> : <Badge variant="secondary">Off</Badge>}</td>
                  <td className="p-3 text-right">
                    <Button size="sm" variant="ghost" onClick={() => openEdit(r)} data-testid={`bot-rule-edit-${r.id}`}><Edit2 className="w-3.5 h-3.5" /></Button>
                    <Button size="sm" variant="ghost" onClick={() => remove(r.id)} data-testid={`bot-rule-del-${r.id}`}><Trash2 className="w-3.5 h-3.5 text-red-500" /></Button>
                  </td>
                </tr>
              ))}
              {rules.length === 0 && (
                <tr><td colSpan={6} className="text-center py-8 text-muted-foreground">No rules yet. Create your first one to start auto-replying to DMs.</td></tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="sm:max-w-2xl" data-testid="bot-rule-dialog">
          <DialogHeader>
            <DialogTitle>{form.id ? 'Edit rule' : 'New rule'}</DialogTitle>
            <DialogDescription>Match incoming DMs by keyword and send a templated reply. Tap a variable chip below to insert it.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3 pt-1">
            <div>
              <Label>Name</Label>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Store Locations" data-testid="bot-rule-name" />
            </div>
            <div>
              <Label>Keywords (comma-separated)</Label>
              <Input value={form.keywords} onChange={(e) => setForm({ ...form, keywords: e.target.value })} placeholder="store, location, address" data-testid="bot-rule-keywords" />
            </div>
            <div>
              <Label>Response template</Label>
              <Textarea
                rows={4}
                value={form.responseTemplate}
                onChange={(e) => setForm({ ...form, responseTemplate: e.target.value })}
                placeholder="Hi {customer_name}! We have {store_count} stores. Nearest is {store_name}…"
                data-testid="bot-rule-template"
              />
              <div className="mt-2">
                <p className="text-xs text-muted-foreground mb-1 flex items-center gap-1"><Variable className="w-3 h-3" />Click to insert a variable:</p>
                <div className="flex flex-wrap gap-1">
                  {templateVars.map((v) => (
                    <button
                      key={v.name}
                      type="button"
                      onClick={() => insertVar(v.name)}
                      className="text-[10px] font-mono px-2 py-0.5 rounded bg-muted hover:bg-primary/10 hover:text-primary transition-colors"
                      title={v.description}
                      data-testid={`bot-rule-var-${v.name.replace(/[{}]/g, '')}`}
                    >{v.name}</button>
                  ))}
                </div>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Priority</Label>
                <Input type="number" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} data-testid="bot-rule-priority" />
                <p className="text-[10px] text-muted-foreground mt-1">Higher = checked first</p>
              </div>
              <div className="flex items-end pb-2 gap-2">
                <Switch checked={form.active} onCheckedChange={(v) => setForm({ ...form, active: v })} data-testid="bot-rule-active" />
                <Label>Active</Label>
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>Cancel</Button>
            <Button onClick={save} disabled={loading} data-testid="bot-rule-save">{form.id ? 'Update' : 'Create'}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default BotRules;
