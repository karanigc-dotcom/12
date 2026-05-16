import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import { MessageSquareText, Trash2, Sparkles } from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const BotNLRules = () => {
  const [rules, setRules] = useState([]);
  const [description, setDescription] = useState('');
  const [creating, setCreating] = useState(false);

  const load = async () => {
    try {
      const { data } = await axios.get(`${API}/bot/nl-rules`);
      setRules(data || []);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to load NL rules');
    }
  };
  useEffect(() => { load(); }, []);

  const create = async () => {
    if (description.trim().length < 5) return;
    setCreating(true);
    try {
      await axios.post(`${API}/bot/nl-rules`, { description: description.trim() });
      toast.success('Rule parsed and added');
      setDescription('');
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Could not parse rule');
    } finally {
      setCreating(false);
    }
  };

  const remove = async (id) => {
    if (!window.confirm('Delete this rule?')) return;
    try {
      await axios.delete(`${API}/bot/nl-rules/${id}`);
      toast.success('Deleted');
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Delete failed');
    }
  };

  return (
    <div className="space-y-4 max-w-3xl" data-testid="bot-nl-rules-page">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2"><MessageSquareText className="w-6 h-6 text-blue-500" />NL Rule Builder</h2>
        <p className="text-sm text-muted-foreground">Describe a rule in plain English — GPT-5.2 extracts the keywords + response template.</p>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2"><Sparkles className="w-4 h-4 text-amber-500" />Describe a new rule</CardTitle>
          <CardDescription>Example: "When someone asks about delivery time, tell them we deliver in 24 hours and ask for their pin code."</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          <Textarea
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe a new auto-reply rule…"
            data-testid="bot-nl-desc"
          />
          <Button onClick={create} disabled={creating || description.trim().length < 5} data-testid="bot-nl-create">
            {creating ? 'Parsing…' : 'Parse & Add'}
          </Button>
        </CardContent>
      </Card>

      <div className="space-y-2">
        {rules.map((r) => (
          <Card key={r.id} data-testid={`bot-nl-row-${r.id}`}>
            <CardContent className="p-4 space-y-2">
              <div className="flex items-start justify-between gap-3">
                <div className="space-y-1 flex-1 min-w-0">
                  <p className="font-semibold text-sm">{r.parsedName}</p>
                  <p className="text-xs italic text-muted-foreground">"{r.description}"</p>
                </div>
                <Button size="sm" variant="ghost" onClick={() => remove(r.id)} data-testid={`bot-nl-del-${r.id}`}>
                  <Trash2 className="w-3.5 h-3.5 text-red-500" />
                </Button>
              </div>
              <div className="flex flex-wrap gap-1">
                {(r.parsedKeywords || []).map((k) => (
                  <Badge key={k} variant="secondary" className="text-[10px]">{k}</Badge>
                ))}
              </div>
              <p className="text-sm bg-muted/40 rounded px-3 py-2">{r.parsedResponse}</p>
            </CardContent>
          </Card>
        ))}
        {rules.length === 0 && (
          <p className="text-center text-sm text-muted-foreground py-6">No NL rules yet.</p>
        )}
      </div>
    </div>
  );
};

export default BotNLRules;
