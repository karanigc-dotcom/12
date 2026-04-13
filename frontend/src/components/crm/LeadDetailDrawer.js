import { useState, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Input } from '@/components/ui/input';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Phone, X, Brain, MessageSquare, ArrowRightLeft, AlertTriangle, Clock, User, Zap, Mic } from 'lucide-react';
import VoiceNoteRecorder from '@/components/crm/VoiceNoteRecorder';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUSES = ['Contacted', 'Not Reachable', 'Interested', 'Not Interested', 'Follow-up Required', 'Closed Won', 'Closed Lost'];

const PRIORITY_BADGE = { 'Hot': 'bg-red-500 text-white', 'Warm': 'bg-yellow-500 text-white', 'Cold': 'bg-blue-400 text-white' };
const TEMP_COLOR = { 'Hot': 'text-red-600', 'Warm': 'text-yellow-600', 'Cold': 'text-blue-500' };

const LeadDetailDrawer = ({ lead, onClose, onRefresh }) => {
  const [updateStatus, setUpdateStatus] = useState('');
  const [updateNotes, setUpdateNotes] = useState('');
  const [followUpDate, setFollowUpDate] = useState('');
  const [remark, setRemark] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleUpdate = useCallback(async () => {
    if (!updateStatus) { toast.error('Select a status'); return; }
    if (['Closed Won', 'Closed Lost'].includes(updateStatus) && !updateNotes) {
      toast.error('Notes required for closing'); return;
    }
    setSubmitting(true);
    try {
      await axios.post(`${API}/leads/update/${lead.id}`, {
        status: updateStatus, notes: updateNotes, nextFollowUpDate: followUpDate || null,
      });
      toast.success('Lead updated + AI re-scored');
      onRefresh();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Update failed');
    } finally {
      setSubmitting(false);
    }
  }, [lead.id, updateStatus, updateNotes, followUpDate, onRefresh]);

  const handleRemark = useCallback(async () => {
    if (!remark) return;
    try {
      await axios.post(`${API}/leads/remark/${lead.id}`, { remark });
      toast.success('Remark added');
      setRemark('');
      onRefresh();
    } catch (err) {
      toast.error('Failed to add remark');
    }
  }, [lead.id, remark, onRefresh]);

  const ai = lead.aiScore || {};
  const timeline = [...(lead.timeline || [])].reverse();

  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <User className="w-4 h-4" />{lead.customerName}
          </DialogTitle>
        </DialogHeader>

        {/* Customer Info */}
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2 items-center">
            <a href={`tel:${lead.mobileNumber}`}>
              <Button size="sm" className="bg-green-600 hover:bg-green-700 text-white" data-testid="lead-call-btn">
                <Phone className="w-4 h-4 mr-1" />Call {lead.mobileNumber}
              </Button>
            </a>
            <Badge className={PRIORITY_BADGE[lead.priority] || 'bg-gray-400 text-white'}>
              {lead.priority}
            </Badge>
            <Badge variant="outline">{lead.status}</Badge>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs text-muted-foreground">
            <div>Product: <span className="text-foreground font-medium">{lead.productInterested || '—'}</span></div>
            <div>Source: <span className="text-foreground font-medium">{lead.leadSource}</span></div>
            <div>Store: <span className="text-foreground font-medium">{lead.storeName || lead.assignedStoreId}</span></div>
            <div>City: <span className="text-foreground font-medium">{lead.city || '—'}</span></div>
          </div>

          {/* AI Insights */}
          <div className="bg-gradient-to-r from-blue-50 to-indigo-50 p-3 rounded-lg border border-blue-100" data-testid="lead-ai-insights">
            <div className="flex items-center gap-1.5 mb-2">
              <Brain className="w-4 h-4 text-blue-600" />
              <span className="text-xs font-semibold text-blue-800 uppercase tracking-wider">AI Insights</span>
            </div>
            <div className="grid grid-cols-3 gap-2 text-center mb-2">
              <div>
                <div className={`text-lg font-bold ${TEMP_COLOR[ai.temperature] || 'text-gray-500'}`}>
                  {ai.temperature || '—'}
                </div>
                <div className="text-[10px] text-muted-foreground">Temperature</div>
              </div>
              <div>
                <div className="text-lg font-bold text-primary">{ai.closureProbability || 0}%</div>
                <div className="text-[10px] text-muted-foreground">Probability</div>
              </div>
              <div>
                <div className="text-lg font-bold text-primary">{ai.priorityScore || 0}/10</div>
                <div className="text-[10px] text-muted-foreground">Priority</div>
              </div>
            </div>
            {ai.suggestion && (
              <div className="flex items-start gap-1.5 text-xs text-blue-700 bg-white/60 p-2 rounded">
                <Zap className="w-3.5 h-3.5 flex-shrink-0 mt-0.5" />
                <span><strong>Suggested:</strong> {ai.suggestion}</span>
              </div>
            )}
            {ai.intent && <p className="text-[11px] text-blue-600 mt-1">{ai.intent}</p>}
          </div>

          {/* Voice Note Recorder — after calling */}
          <VoiceNoteRecorder leadId={lead.id} onComplete={onRefresh} />

          {/* Quick Update */}
          <div className="border rounded-lg p-3 space-y-2" data-testid="lead-update-panel">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Quick Update</p>
            <div className="flex flex-wrap gap-1.5">
              {STATUSES.map((s) => (
                <Button key={s} size="sm" variant={updateStatus === s ? 'default' : 'outline'}
                  className="text-xs h-7" onClick={() => setUpdateStatus(s)} data-testid={`status-btn-${s.replace(/\s/g,'-')}`}>
                  {s}
                </Button>
              ))}
            </div>
            <Textarea placeholder="Notes..." value={updateNotes} onChange={(e) => setUpdateNotes(e.target.value)}
              rows={2} className="text-sm" data-testid="lead-update-notes" />
            <div className="flex gap-2">
              <Input type="date" value={followUpDate} onChange={(e) => setFollowUpDate(e.target.value)}
                className="flex-1 text-xs" placeholder="Follow-up date" />
              <Button onClick={handleUpdate} disabled={submitting || !updateStatus} size="sm" data-testid="lead-update-submit">
                {submitting ? 'Updating...' : 'Update'}
              </Button>
            </div>
          </div>

          {/* Add Remark */}
          <div className="flex gap-2">
            <Textarea placeholder="Add internal remark..." value={remark} onChange={(e) => setRemark(e.target.value)}
              rows={1} className="flex-1 text-sm" data-testid="lead-remark-input" />
            <Button variant="outline" size="sm" onClick={handleRemark} disabled={!remark}>
              <MessageSquare className="w-3.5 h-3.5 mr-1" />Add
            </Button>
          </div>

          {/* Timeline */}
          <div data-testid="lead-timeline">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">Timeline</p>
            <div className="space-y-2 max-h-[200px] overflow-y-auto">
              {timeline.map((event) => (
                <div key={event.id} className={`flex gap-2 text-xs border-l-2 pl-3 py-1 ${
                  event.type === 'voice_note' ? 'border-green-400' :
                  event.type === 'escalation' ? 'border-orange-400' :
                  event.type === 'ai_score' ? 'border-blue-400' :
                  event.type === 'remark' ? 'border-purple-400' :
                  'border-gray-200'
                }`}>
                  <div className="flex-1">
                    {event.type === 'voice_note' && <span className="inline-flex items-center gap-1 text-green-700 font-medium"><Mic className="w-3 h-3" />Voice Note</span>}
                    <p className="text-foreground">{event.note}</p>
                    {event.transcript && event.type === 'voice_note' && (
                      <p className="text-muted-foreground italic mt-0.5">"{event.transcript.slice(0, 150)}{event.transcript.length > 150 ? '...' : ''}"</p>
                    )}
                    <p className="text-muted-foreground">{event.userEmail} • {event.timestamp?.slice(0, 16).replace('T', ' ')}</p>
                  </div>
                </div>
              ))}
              {timeline.length === 0 && <p className="text-xs text-muted-foreground">No events yet</p>}
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default LeadDetailDrawer;
