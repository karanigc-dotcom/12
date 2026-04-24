import { useState, useEffect, useCallback, useMemo } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Input } from '@/components/ui/input';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { toast } from 'sonner';
import { Phone, Flame, Clock, AlertTriangle, Target, Brain, Zap, ChevronRight, UserPlus, Undo2, Mic } from 'lucide-react';
import VoiceNoteRecorder from '@/components/crm/VoiceNoteRecorder';
import VoiceNotesDashboard from '@/components/crm/VoiceNotesDashboard';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const STATUSES = ['Contacted', 'Not Reachable', 'Interested', 'Not Interested', 'Follow-up Required', 'Closed Won', 'Closed Lost'];

const PRIORITY_COLORS = {
  'Hot': 'bg-red-500 text-white', 'Warm': 'bg-yellow-500 text-white', 'Cold': 'bg-blue-400 text-white',
};
const PRIORITY_TEXT = { 'Hot': 'text-red-600', 'Warm': 'text-orange-500', 'Cold': 'text-blue-600' };
const EMPTY_MESSAGES = { action: 'No actions needed today', contacted: 'No contacted leads yet', all: 'No leads assigned' };
const STATUS_COLORS = {
  'New': 'bg-blue-100 text-blue-800', 'Contacted': 'bg-indigo-100 text-indigo-800',
  'Interested': 'bg-green-100 text-green-800', 'Follow-up Required': 'bg-yellow-100 text-yellow-800',
  'Closed Won': 'bg-emerald-100 text-emerald-800', 'Closed Lost': 'bg-red-100 text-red-800',
};

const TIMELINE_BORDERS = {
  voice_note: 'border-green-400',
  forwarded_to_promoter: 'border-purple-400',
  returned_to_manager: 'border-green-400',
};

const ManagerLeads = () => {
  const [dashboard, setDashboard] = useState(null);
  const [leads, setLeads] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedLead, setSelectedLead] = useState(null);
  const [view, setView] = useState('action');

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [dashRes, leadsRes] = await Promise.all([
        axios.get(`${API}/leads/dashboard/manager`),
        axios.get(`${API}/leads/list?page_size=100`),
      ]);
      setDashboard(dashRes.data);
      setLeads(leadsRes.data.leads || []);
      const healed = dashRes.data?.autoHealedCount || 0;
      if (healed > 0) {
        toast.success(`${healed} lead${healed > 1 ? 's' : ''} auto-reassigned to you from previous manager.`);
      }
    } catch (err) {
      toast.error('Failed to load leads');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

  if (loading) return <div className="text-center py-8 text-muted-foreground">Loading leads...</div>;

  const actionList = dashboard?.actionList || [];
  const contactedList = dashboard?.contactedList || [];
  const displayLeads = { action: actionList, contacted: contactedList, all: leads }[view] || leads;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        {[
          { label: 'Hot Leads', value: dashboard?.hotLeads || 0, icon: Flame, color: 'text-red-600', bg: 'bg-red-50' },
          { label: 'Today Follow-ups', value: dashboard?.todayFollowups || 0, icon: Clock, color: 'text-blue-600', bg: 'bg-blue-50' },
          { label: 'Escalations', value: dashboard?.escalations || 0, icon: AlertTriangle, color: 'text-orange-500', bg: 'bg-orange-50' },
          { label: 'Total Leads', value: dashboard?.totalLeads || 0, icon: Target, color: 'text-primary', bg: 'bg-primary/5' },
        ].map((c) => {
          const Icon = c.icon;
          return (
            <Card key={c.label} className={`${c.bg} border-none`} data-testid={`mgr-card-${c.label.toLowerCase().replace(/\s/g,'-')}`}>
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
          data-testid="view-action">Today Actions</Button>
        <Button variant={view === 'contacted' ? 'default' : 'outline'} size="sm" onClick={() => setView('contacted')}
          data-testid="view-contacted">
          Contacted {dashboard?.contactedLeads > 0 && <span className="ml-1 text-xs opacity-70">({dashboard.contactedLeads})</span>}
        </Button>
        <Button variant={view === 'all' ? 'default' : 'outline'} size="sm" onClick={() => setView('all')}
          data-testid="view-all">All Leads</Button>
        <Button variant={view === 'voice-notes' ? 'default' : 'outline'} size="sm" onClick={() => setView('voice-notes')}
          data-testid="view-voice-notes">
          <Mic className="w-3.5 h-3.5 mr-1.5" />Voice Notes
        </Button>
      </div>

      {view === 'voice-notes' ? (
        <VoiceNotesDashboard />
      ) : (
      <div className="space-y-2">
        {displayLeads.length === 0 ? (
          <Card><CardContent className="py-8 text-center text-muted-foreground">
            {EMPTY_MESSAGES[view] || 'No leads'}
          </CardContent></Card>
        ) : (
          displayLeads.map((lead) => (
            <Card key={lead.id} className="cursor-pointer hover:shadow-md transition-all active:scale-[0.99]"
              onClick={() => setSelectedLead(lead)} data-testid={`mgr-lead-${lead.id}`}>
              <CardContent className="p-3">
                <div className="flex items-center justify-between">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-semibold text-sm truncate">{lead.customerName}</span>
                      <Badge className={`text-[9px] px-1 py-0 ${PRIORITY_COLORS[lead.aiScore?.temperature || lead.priority] || 'bg-gray-300'}`}>
                        {lead.aiScore?.temperature || lead.priority}
                      </Badge>
                      {lead.isEscalated && <AlertTriangle className="w-3.5 h-3.5 text-orange-500 flex-shrink-0" />}
                    </div>
                    <div className="flex items-center gap-3 text-xs text-muted-foreground">
                      <span>{lead.productInterested || 'No product'}</span>
                      <Badge variant="outline" className={`text-[9px] ${STATUS_COLORS[lead.status] || ''}`}>{lead.status}</Badge>
                      {lead.assignedPromoterName && (
                        <Badge variant="outline" className="text-[9px] bg-purple-50 text-purple-700 border-purple-200">
                          <UserPlus className="w-2.5 h-2.5 mr-0.5" />{lead.assignedPromoterName}
                        </Badge>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <a href={`tel:${lead.mobileNumber}`} onClick={(e) => e.stopPropagation()}>
                      <Button size="sm" className="bg-green-600 hover:bg-green-700 text-white h-9 w-9 p-0 rounded-full"
                        data-testid={`mgr-call-${lead.id}`}>
                        <Phone className="w-4 h-4" />
                      </Button>
                    </a>
                    <ChevronRight className="w-4 h-4 text-muted-foreground" />
                  </div>
                </div>
                {lead.aiScore?.suggestion && (
                  <div className="mt-2 flex items-center gap-1.5 text-[11px] text-blue-600 bg-blue-50 px-2 py-1 rounded">
                    <Zap className="w-3 h-3" />{lead.aiScore.suggestion}
                  </div>
                )}
              </CardContent>
            </Card>
          ))
        )}
      </div>
      )}

      {selectedLead && (
        <ManagerLeadDetail lead={selectedLead} onClose={() => setSelectedLead(null)} onRefresh={() => { setSelectedLead(null); fetchData(); }} />
      )}
    </div>
  );
};

const ManagerLeadDetail = ({ lead, onClose, onRefresh }) => {
  const [status, setStatus] = useState('');
  const [notes, setNotes] = useState('');
  const [followUp, setFollowUp] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [detail, setDetail] = useState(lead);
  const [showForward, setShowForward] = useState(false);
  const [promoters, setPromoters] = useState([]);
  const [selectedPromoter, setSelectedPromoter] = useState('');
  const [forwardReason, setForwardReason] = useState('');
  const [forwarding, setForwarding] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const res = await axios.get(`${API}/leads/detail/${lead.id}`);
        setDetail(res.data);
      } catch (err) {
        devLog('Failed to load lead detail:', err.message);
      }
    })();
  }, [lead.id]);

  const loadPromoters = useCallback(async () => {
    if (!detail?.assignedStoreId) return;
    try {
      const res = await axios.get(`${API}/leads/store-promoters/${detail.assignedStoreId}`);
      setPromoters(res.data.promoters || []);
      setShowForward(true);
    } catch (err) {
      toast.error('Failed to load promoters');
    }
  }, [detail?.assignedStoreId]);

  const handleForward = async () => {
    if (!selectedPromoter) { toast.error('Select a promoter'); return; }
    setForwarding(true);
    try {
      await axios.post(`${API}/leads/forward-to-promoter/${lead.id}`, {
        promoterId: selectedPromoter,
        reason: forwardReason,
      });
      toast.success('Lead forwarded to promoter');
      onRefresh();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to forward');
    } finally {
      setForwarding(false);
    }
  };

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

  const ai = detail.aiScore || {};
  const timeline = useMemo(
    () => [...(detail.timeline || [])].reverse().slice(0, 10),
    [detail.timeline]
  );
  const isForwardedToPromoter = !!detail.assignedPromoterId;

  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-md max-h-[90vh] overflow-y-auto p-4" data-testid="mgr-lead-detail-dialog">
        <DialogHeader>
          <DialogTitle className="text-lg">{detail.customerName}</DialogTitle>
        </DialogHeader>

        <a href={`tel:${detail.mobileNumber}`} className="block">
          <Button className="w-full bg-green-600 hover:bg-green-700 text-white text-lg py-6" data-testid="mgr-detail-call">
            <Phone className="w-5 h-5 mr-2" />Call {detail.mobileNumber}
          </Button>
        </a>

        {/* Lead Details */}
        <div className="bg-muted/30 p-3 rounded-lg border space-y-2" data-testid="mgr-lead-details">
          <p className="text-xs font-semibold uppercase text-muted-foreground">Lead Details</p>
          <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm">
            {detail.productInterested && (
              <>
                <span className="text-muted-foreground">Product</span>
                <span className="font-medium">{detail.productInterested}</span>
              </>
            )}
            <span className="text-muted-foreground">Status</span>
            <span className="font-medium">{detail.status || '—'}</span>
            <span className="text-muted-foreground">Priority</span>
            <span className={`font-medium ${PRIORITY_TEXT[detail.priority] || 'text-gray-600'}`}>
              {detail.priority || '—'}
            </span>
            <span className="text-muted-foreground">Source</span>
            <span className="font-medium">{detail.leadSource || '—'}</span>
            {detail.storeName && (
              <>
                <span className="text-muted-foreground">Store</span>
                <span className="font-medium">{detail.storeName}</span>
              </>
            )}
            {(detail.city || detail.area) && (
              <>
                <span className="text-muted-foreground">Location</span>
                <span className="font-medium">{[detail.city, detail.area].filter(Boolean).join(', ')}</span>
              </>
            )}
            {detail.alternateNumber && (
              <>
                <span className="text-muted-foreground">Alt. Phone</span>
                <span className="font-medium">{detail.alternateNumber}</span>
              </>
            )}
            {detail.expectedClosureDate && (
              <>
                <span className="text-muted-foreground">Exp. Closure</span>
                <span className="font-medium">{detail.expectedClosureDate}</span>
              </>
            )}
          </div>
          {detail.notes && (
            <div className="pt-1 border-t mt-1">
              <span className="text-xs text-muted-foreground">Notes: </span>
              <span className="text-sm">{detail.notes}</span>
            </div>
          )}
        </div>

        {/* Promoter assignment indicator */}
        {isForwardedToPromoter && (
          <div className="flex items-center gap-2 p-2 bg-purple-50 border border-purple-200 rounded-lg text-sm text-purple-700">
            <UserPlus className="w-4 h-4" />
            <span>Assigned to promoter: <strong>{detail.assignedPromoterName}</strong></span>
          </div>
        )}

        {/* Voice Note Recorder */}
        <VoiceNoteRecorder leadId={lead.id} onComplete={onRefresh} />

        {/* AI Insights */}
        <div className="bg-blue-50 p-3 rounded-lg border border-blue-100" data-testid="mgr-ai-insights">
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

        {/* Forward to Promoter */}
        {!showForward ? (
          <Button variant="outline" size="sm" className="w-full border-purple-200 text-purple-700 hover:bg-purple-50"
            onClick={loadPromoters} data-testid="forward-to-promoter-btn">
            <UserPlus className="w-4 h-4 mr-2" />Forward to Promoter
          </Button>
        ) : (
          <div className="space-y-2 border border-purple-200 rounded-lg p-3 bg-purple-50/50">
            <p className="text-xs font-semibold uppercase text-purple-700">Forward to Promoter</p>
            {promoters.length === 0 ? (
              <p className="text-xs text-muted-foreground">No active promoters at this store</p>
            ) : (
              <>
                <Select value={selectedPromoter} onValueChange={setSelectedPromoter}>
                  <SelectTrigger data-testid="promoter-select">
                    <SelectValue placeholder="Select promoter..." />
                  </SelectTrigger>
                  <SelectContent>
                    {promoters.map((p) => (
                      <SelectItem key={p.id} value={p.id}>{p.name} ({p.brand} - {p.category})</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Input placeholder="Reason (optional)..." value={forwardReason} onChange={(e) => setForwardReason(e.target.value)}
                  className="text-sm" />
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" onClick={() => setShowForward(false)} className="flex-1">Cancel</Button>
                  <Button size="sm" onClick={handleForward} disabled={forwarding || !selectedPromoter}
                    className="flex-1 bg-purple-600 hover:bg-purple-700 text-white" data-testid="confirm-forward-btn">
                    {forwarding ? 'Forwarding...' : 'Forward'}
                  </Button>
                </div>
              </>
            )}
          </div>
        )}

        {/* Quick Status Update */}
        <div className="space-y-2 border rounded-lg p-3">
          <p className="text-xs font-semibold uppercase text-muted-foreground">Update Status</p>
          <div className="flex flex-wrap gap-1.5">
            {STATUSES.map((s) => (
              <Button key={s} size="sm" variant={status === s ? 'default' : 'outline'}
                className="text-[11px] h-7" onClick={() => setStatus(s)} data-testid={`mgr-status-${s.replace(/\s/g,'-')}`}>{s}</Button>
            ))}
          </div>
          <Textarea placeholder="Notes (optional)..." value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} className="text-sm" />
          <div className="flex gap-2">
            <Input type="date" value={followUp} onChange={(e) => setFollowUp(e.target.value)} className="flex-1 text-xs" />
            <Button onClick={handleSubmit} disabled={submitting || !status} size="sm" data-testid="mgr-update-submit">
              {submitting ? 'Saving...' : 'Save'}
            </Button>
          </div>
        </div>

        {/* Timeline */}
        <div>
          <p className="text-xs font-semibold uppercase text-muted-foreground mb-2">Timeline</p>
          <div className="space-y-1.5 max-h-[150px] overflow-y-auto">
            {timeline.map((e) => (
              <div key={e.id} className={`text-xs border-l-2 pl-2 py-0.5 ${TIMELINE_BORDERS[e.type] || 'border-gray-200'}`}>
                {e.type === 'voice_note' && <span className="inline-flex items-center gap-1 text-green-700 font-medium"><Mic className="w-3 h-3" />Voice Note</span>}
                <p>{e.note}</p>
                {e.transcript && e.type === 'voice_note' && (
                  <p className="text-muted-foreground italic">"{e.transcript.slice(0, 120)}{e.transcript.length > 120 ? '...' : ''}"</p>
                )}
                <p className="text-muted-foreground">{e.timestamp?.slice(0, 16).replace('T', ' ')}</p>
              </div>
            ))}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default ManagerLeads;
