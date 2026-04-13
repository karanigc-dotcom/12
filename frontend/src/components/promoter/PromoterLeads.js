import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Input } from '@/components/ui/input';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Phone, Flame, Clock, Target, Brain, Zap, ChevronRight, Undo2, Mic } from 'lucide-react';
import VoiceNoteRecorder from '@/components/crm/VoiceNoteRecorder';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const STATUSES = ['Contacted', 'Not Reachable', 'Interested', 'Not Interested', 'Follow-up Required', 'Closed Won', 'Closed Lost'];

const PRIORITY_COLORS = {
  'Hot': 'bg-red-500 text-white', 'Warm': 'bg-yellow-500 text-white', 'Cold': 'bg-blue-400 text-white',
};

const PromoterLeads = () => {
  const [dashboard, setDashboard] = useState(null);
  const [leads, setLeads] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedLead, setSelectedLead] = useState(null);
  const [view, setView] = useState('action');

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [dashRes, leadsRes] = await Promise.all([
        axios.get(`${API}/leads/dashboard/promoter`),
        axios.get(`${API}/leads/list?page_size=100`),
      ]);
      setDashboard(dashRes.data);
      setLeads(leadsRes.data.leads || []);
    } catch (err) {
      toast.error('Failed to load leads');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

  if (loading) return <div className="text-center py-8 text-muted-foreground">Loading your leads...</div>;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        {[
          { label: 'Active Leads', value: dashboard?.activeLeads || 0, icon: Flame, color: 'text-orange-600', bg: 'bg-orange-50' },
          { label: 'Today Follow-ups', value: dashboard?.todayFollowups || 0, icon: Clock, color: 'text-blue-600', bg: 'bg-blue-50' },
          { label: 'Closed Won', value: dashboard?.closedWon || 0, icon: Target, color: 'text-green-600', bg: 'bg-green-50' },
          { label: 'Total Leads', value: dashboard?.totalLeads || 0, icon: Target, color: 'text-primary', bg: 'bg-primary/5' },
        ].map((c) => {
          const Icon = c.icon;
          return (
            <Card key={c.label} className={`${c.bg} border-none`} data-testid={`promo-card-${c.label.toLowerCase().replace(/\s/g,'-')}`}>
              <CardContent className="p-3 flex items-center gap-2">
                <Icon className={`w-5 h-5 ${c.color}`} />
                <div>
                  <div className={`text-xl font-bold ${c.color}`}>{c.value}</div>
                  <div className="text-[9px] uppercase tracking-wider text-muted-foreground">{c.label}</div>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <div className="flex gap-2">
        <Button variant={view === 'action' ? 'default' : 'outline'} size="sm" onClick={() => setView('action')}
          data-testid="promo-view-action">Today Actions</Button>
        <Button variant={view === 'contacted' ? 'default' : 'outline'} size="sm" onClick={() => setView('contacted')}
          data-testid="promo-view-contacted">
          Contacted {dashboard?.contactedLeads > 0 && <span className="ml-1 text-xs opacity-70">({dashboard.contactedLeads})</span>}
        </Button>
        <Button variant={view === 'all' ? 'default' : 'outline'} size="sm" onClick={() => setView('all')}
          data-testid="promo-view-all">All Leads</Button>
      </div>

      <div className="space-y-2">
        {(view === 'action' ? (dashboard?.actionList || []) : view === 'contacted' ? (dashboard?.contactedList || []) : leads).length === 0 ? (
          <Card><CardContent className="py-8 text-center text-muted-foreground">
            {view === 'action' ? 'No actions needed today' : view === 'contacted' ? 'No contacted leads yet' : 'No leads assigned to you yet'}
          </CardContent></Card>
        ) : (
          (view === 'action' ? (dashboard?.actionList || []) : view === 'contacted' ? (dashboard?.contactedList || []) : leads).map((lead) => (
            <Card key={lead.id} className="cursor-pointer hover:shadow-md transition-all"
              onClick={() => setSelectedLead(lead)} data-testid={`promo-lead-${lead.id}`}>
              <CardContent className="p-3">
                <div className="flex items-center justify-between">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-semibold text-sm truncate">{lead.customerName}</span>
                      <Badge className={`text-[9px] px-1 py-0 ${PRIORITY_COLORS[lead.aiScore?.temperature || lead.priority] || 'bg-gray-300'}`}>
                        {lead.aiScore?.temperature || lead.priority}
                      </Badge>
                    </div>
                    <div className="flex items-center gap-3 text-xs text-muted-foreground">
                      <span>{lead.productInterested || 'No product'}</span>
                      <Badge variant="outline" className="text-[9px]">{lead.status}</Badge>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <a href={`tel:${lead.mobileNumber}`} onClick={(e) => e.stopPropagation()}>
                      <Button size="sm" className="bg-green-600 hover:bg-green-700 text-white h-9 w-9 p-0 rounded-full">
                        <Phone className="w-4 h-4" />
                      </Button>
                    </a>
                    <ChevronRight className="w-4 h-4 text-muted-foreground" />
                  </div>
                </div>
              </CardContent>
            </Card>
          ))
        )}
      </div>

      {selectedLead && (
        <PromoterLeadDetail lead={selectedLead} onClose={() => setSelectedLead(null)} onRefresh={() => { setSelectedLead(null); fetchData(); }} />
      )}
    </div>
  );
};

const PromoterLeadDetail = ({ lead, onClose, onRefresh }) => {
  const [status, setStatus] = useState('');
  const [notes, setNotes] = useState('');
  const [followUp, setFollowUp] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [returning, setReturning] = useState(false);
  const [returnNotes, setReturnNotes] = useState('');
  const [detail, setDetail] = useState(lead);

  useEffect(() => {
    (async () => {
      try {
        const res = await axios.get(`${API}/leads/detail/${lead.id}`);
        setDetail(res.data);
      } catch (err) {
        console.debug('Failed to load lead detail:', err.message);
      }
    })();
  }, [lead.id]);

  const handleSubmit = async () => {
    if (!status) { toast.error('Select a status'); return; }
    if (['Closed Won', 'Closed Lost'].includes(status) && !notes) { toast.error('Notes required for closing'); return; }
    setSubmitting(true);
    try {
      await axios.post(`${API}/leads/update/${lead.id}`, {
        status, notes, nextFollowUpDate: followUp || null,
      });
      toast.success('Lead updated');
      onRefresh();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed');
    } finally {
      setSubmitting(false);
    }
  };

  const handleReturn = async () => {
    setReturning(true);
    try {
      await axios.post(`${API}/leads/return-to-manager/${lead.id}`, { notes: returnNotes });
      toast.success('Lead returned to manager');
      onRefresh();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to return');
    } finally {
      setReturning(false);
    }
  };

  const ai = detail.aiScore || {};
  const timeline = [...(detail.timeline || [])].reverse().slice(0, 10);

  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-md max-h-[90vh] overflow-y-auto p-4" data-testid="promo-lead-detail-dialog">
        <DialogHeader>
          <DialogTitle className="text-lg">{detail.customerName}</DialogTitle>
        </DialogHeader>

        <a href={`tel:${detail.mobileNumber}`} className="block">
          <Button className="w-full bg-green-600 hover:bg-green-700 text-white text-lg py-6">
            <Phone className="w-5 h-5 mr-2" />Call {detail.mobileNumber}
          </Button>
        </a>

        {/* Voice Note Recorder */}
        <VoiceNoteRecorder leadId={lead.id} onComplete={onRefresh} />

        {/* AI Insights */}
        <div className="bg-blue-50 p-3 rounded-lg border border-blue-100">
          <div className="flex items-center gap-1 mb-2">
            <Brain className="w-4 h-4 text-blue-600" />
            <span className="text-xs font-semibold text-blue-800 uppercase">AI Insights</span>
          </div>
          <div className="grid grid-cols-3 gap-2 text-center">
            <div>
              <div className={`text-lg font-bold ${ai.temperature === 'Hot' ? 'text-red-600' : 'text-yellow-600'}`}>{ai.temperature || '—'}</div>
              <div className="text-[9px] text-muted-foreground">Temp</div>
            </div>
            <div>
              <div className="text-lg font-bold text-primary">{ai.closureProbability || 0}%</div>
              <div className="text-[9px] text-muted-foreground">Prob.</div>
            </div>
            <div>
              <div className="text-lg font-bold text-primary">{ai.priorityScore || 0}/10</div>
              <div className="text-[9px] text-muted-foreground">Priority</div>
            </div>
          </div>
          {ai.suggestion && (
            <div className="mt-2 flex items-center gap-1 text-xs text-blue-700 bg-white/60 p-1.5 rounded">
              <Zap className="w-3 h-3" /><strong>Next:</strong> {ai.suggestion}
            </div>
          )}
        </div>

        {/* Status Update */}
        <div className="space-y-2 border rounded-lg p-3">
          <p className="text-xs font-semibold uppercase text-muted-foreground">Update Status</p>
          <div className="flex flex-wrap gap-1.5">
            {STATUSES.map((s) => (
              <Button key={s} size="sm" variant={status === s ? 'default' : 'outline'}
                className="text-[11px] h-7" onClick={() => setStatus(s)}>{s}</Button>
            ))}
          </div>
          <Textarea placeholder="Notes..." value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} className="text-sm" />
          <div className="flex gap-2">
            <Input type="date" value={followUp} onChange={(e) => setFollowUp(e.target.value)} className="flex-1 text-xs" />
            <Button onClick={handleSubmit} disabled={submitting || !status} size="sm" data-testid="promo-update-submit">
              {submitting ? 'Saving...' : 'Save'}
            </Button>
          </div>
        </div>

        {/* Return to Manager */}
        <div className="space-y-2 border border-amber-200 rounded-lg p-3 bg-amber-50/50">
          <p className="text-xs font-semibold uppercase text-amber-700">Return to Manager</p>
          <Input placeholder="Return notes (optional)..." value={returnNotes} onChange={(e) => setReturnNotes(e.target.value)}
            className="text-sm" />
          <Button variant="outline" size="sm" onClick={handleReturn} disabled={returning}
            className="w-full border-amber-300 text-amber-700 hover:bg-amber-100" data-testid="return-to-manager-btn">
            <Undo2 className="w-3.5 h-3.5 mr-2" />{returning ? 'Returning...' : 'Return Lead to Manager'}
          </Button>
        </div>

        {/* Timeline */}
        <div>
          <p className="text-xs font-semibold uppercase text-muted-foreground mb-2">Timeline</p>
          <div className="space-y-1.5 max-h-[150px] overflow-y-auto">
            {timeline.map((e) => {
              const borderClass = e.type === 'voice_note' ? 'border-green-400'
                : e.type === 'forwarded_to_promoter' ? 'border-purple-400'
                : e.type === 'returned_to_manager' ? 'border-green-400'
                : 'border-gray-200';
              return (
                <div key={e.id} className={`text-xs border-l-2 pl-2 py-0.5 ${borderClass}`}>
                  {e.type === 'voice_note' && <span className="inline-flex items-center gap-1 text-green-700 font-medium"><Mic className="w-3 h-3" />Voice Note</span>}
                  <p>{e.note}</p>
                  {e.transcript && e.type === 'voice_note' && (
                    <p className="text-muted-foreground italic">"{e.transcript.slice(0, 100)}{e.transcript.length > 100 ? '...' : ''}"</p>
                  )}
                  <p className="text-muted-foreground">{e.timestamp?.slice(0, 16).replace('T', ' ')}</p>
                </div>
              );
            })}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default PromoterLeads;
