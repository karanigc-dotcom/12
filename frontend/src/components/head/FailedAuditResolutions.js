import { useState, useEffect, useMemo, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { format } from 'date-fns';
import { AlertTriangle, CheckCircle, Clock, RefreshCw, Eye, Store, Smartphone, Calendar } from 'lucide-react';
import { AuditReviewDialog, StatusBadge } from './AuditReviewDialog';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const CARD_STYLES = {
  resolution_submitted: 'border-blue-300 bg-blue-50/50',
  pending: 'border-yellow-300 bg-yellow-50/50',
};

const FailedAuditResolutions = () => {
  const [failedAudits, setFailedAudits] = useState([]);
  const [stats, setStats] = useState({ pending: 0, awaitingReview: 0, resolved: 0, totalUnresolved: 0 });
  const [loading, setLoading] = useState(true);
  const [selectedAudit, setSelectedAudit] = useState(null);
  const [reviewNote, setReviewNote] = useState('');
  const [reviewing, setReviewing] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [auditsRes, statsRes] = await Promise.all([
        axios.get(`${API}/head/failed-audits`),
        axios.get(`${API}/head/failed-audits/stats`)
      ]);
      setFailedAudits(auditsRes.data.failedAudits || []);
      setStats(statsRes.data);
    } catch (error) {
      toast.error('Failed to load failed audits');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

  const handleReview = async (action) => {
    if (!selectedAudit) return;
    setReviewing(true);
    try {
      await axios.post(`${API}/head/failed-audits/review`, null, {
        params: { resolution_id: selectedAudit.id, action, note: reviewNote || null }
      });
      const actionText = action === 'approve' ? 'Approved' : action === 'reject' ? 'Rejected' : 'Requested resubmission';
      toast.success(`${actionText} successfully`);
      setSelectedAudit(null);
      setReviewNote('');
      fetchData();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to submit review');
    } finally {
      setReviewing(false);
    }
  };

  const sortedAudits = useMemo(() => {
    const statusOrder = { resolution_submitted: 0, pending: 1, rejected: 2 };
    return [...failedAudits].sort((a, b) => {
      const diff = (statusOrder[a.status] ?? 3) - (statusOrder[b.status] ?? 3);
      return diff !== 0 ? diff : new Date(b.createdAt) - new Date(a.createdAt);
    });
  }, [failedAudits]);

  if (loading) {
    return <div className="flex items-center justify-center py-12"><RefreshCw className="w-6 h-6 animate-spin text-muted-foreground" /></div>;
  }

  return (
    <div className="space-y-6">
      {/* Stats Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { icon: AlertTriangle, label: 'Unresolved', value: stats.totalUnresolved, highlight: stats.totalUnresolved > 0, hColor: 'text-red-500', vColor: 'text-red-600', cardCls: stats.totalUnresolved > 0 ? 'border-red-200 bg-red-50' : '' },
          { icon: Clock, label: 'Awaiting Store', value: stats.pending, hColor: 'text-yellow-500', vColor: 'text-yellow-600', cardCls: '' },
          { icon: Eye, label: 'Ready for Review', value: stats.awaitingReview, highlight: stats.awaitingReview > 0, hColor: 'text-blue-500', vColor: 'text-blue-600', cardCls: stats.awaitingReview > 0 ? 'border-blue-200 bg-blue-50' : '' },
          { icon: CheckCircle, label: 'Resolved', value: stats.resolved, hColor: 'text-green-500', vColor: 'text-green-600', cardCls: '' },
        ].map((s) => {
          const Icon = s.icon;
          return (
            <Card key={s.label} className={s.cardCls}>
              <CardContent className="pt-4">
                <div className="flex items-center gap-2">
                  <Icon className={`w-5 h-5 ${s.highlight ? s.hColor : s.hColor}`} />
                  <div>
                    <p className="text-xs text-muted-foreground">{s.label}</p>
                    <p className={`text-2xl font-bold ${s.highlight ? s.vColor : ''}`}>{s.value}</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Audit List */}
      {failedAudits.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center">
            <CheckCircle className="w-16 h-16 mx-auto text-green-500 mb-4" />
            <h3 className="text-lg font-semibold">No Pending Resolutions</h3>
            <p className="text-muted-foreground">All audit issues have been resolved</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold">Failed Audit Resolutions</h3>
            <Button variant="outline" size="sm" onClick={fetchData}><RefreshCw className="w-4 h-4 mr-2" />Refresh</Button>
          </div>

          {sortedAudits.map((audit) => (
            <Card key={audit.id} className={`cursor-pointer transition-all hover:shadow-md ${CARD_STYLES[audit.status] || ''}`}
              onClick={() => setSelectedAudit(audit)} data-testid={`failed-audit-${audit.id}`}>
              <CardContent className="p-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="flex-1 space-y-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Store className="w-4 h-4 text-muted-foreground" />
                      <span className="font-semibold">{audit.storeName}</span>
                      <StatusBadge status={audit.status} />
                      {audit.aiVerifiedOnResubmit && <Badge className="bg-green-500">AI Verified</Badge>}
                    </div>
                    <div className="flex items-center gap-4 text-sm text-muted-foreground flex-wrap">
                      <span className="flex items-center gap-1"><Smartphone className="w-3 h-3" />{audit.modelName}</span>
                      <span className="flex items-center gap-1"><Calendar className="w-3 h-3" />{format(new Date(audit.auditDate), 'MMM d, yyyy')}</span>
                    </div>
                    <div className="text-sm">
                      <span className="text-muted-foreground">Expected: </span>
                      <span className="font-mono font-semibold text-red-600">{audit.expectedSerial}</span>
                    </div>
                    {audit.foundSerials?.length > 0 && (
                      <div className="text-sm"><span className="text-muted-foreground">Found: </span><span className="font-mono">{audit.foundSerials.join(', ')}</span></div>
                    )}
                  </div>
                  <Button size="sm" variant="outline"><Eye className="w-4 h-4 mr-1" />View</Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Review Dialog */}
      <AuditReviewDialog audit={selectedAudit} onClose={() => setSelectedAudit(null)}
        reviewNote={reviewNote} setReviewNote={setReviewNote} onReview={handleReview} reviewing={reviewing} />
    </div>
  );
};

export default FailedAuditResolutions;
