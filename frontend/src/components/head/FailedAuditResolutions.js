import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { format } from 'date-fns';
import { 
  AlertTriangle, 
  CheckCircle, 
  XCircle, 
  Clock, 
  RefreshCw,
  Eye,
  Store,
  Smartphone,
  Calendar,
  Image as ImageIcon,
  MessageSquare
} from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const FailedAuditResolutions = () => {
  const [failedAudits, setFailedAudits] = useState([]);
  const [stats, setStats] = useState({ pending: 0, awaitingReview: 0, resolved: 0, totalUnresolved: 0 });
  const [loading, setLoading] = useState(true);
  const [selectedAudit, setSelectedAudit] = useState(null);
  const [reviewNote, setReviewNote] = useState('');
  const [reviewing, setReviewing] = useState(false);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    setLoading(true);
    try {
      const [auditsRes, statsRes] = await Promise.all([
        axios.get(`${API}/audit/head/failed-audits`),
        axios.get(`${API}/audit/head/failed-audits/stats`)
      ]);
      setFailedAudits(auditsRes.data.failedAudits || []);
      setStats(statsRes.data);
    } catch (error) {
      toast.error('Failed to load failed audits');
    } finally {
      setLoading(false);
    }
  };

  const handleReview = async (action) => {
    if (!selectedAudit) return;
    
    setReviewing(true);
    try {
      await axios.post(`${API}/audit/head/failed-audits/review`, null, {
        params: {
          resolution_id: selectedAudit.id,
          action: action,
          note: reviewNote || null
        }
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

  const getStatusBadge = (status) => {
    switch (status) {
      case 'pending':
        return <Badge variant="outline" className="bg-yellow-100 text-yellow-800 border-yellow-300">Awaiting Store Response</Badge>;
      case 'resolution_submitted':
        return <Badge variant="outline" className="bg-blue-100 text-blue-800 border-blue-300">Ready for Review</Badge>;
      case 'approved':
        return <Badge variant="outline" className="bg-green-100 text-green-800 border-green-300">Approved</Badge>;
      case 'rejected':
        return <Badge variant="outline" className="bg-red-100 text-red-800 border-red-300">Rejected</Badge>;
      default:
        return <Badge variant="outline">{status}</Badge>;
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <RefreshCw className="w-6 h-6 animate-spin text-muted-foreground" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Stats Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card className={stats.totalUnresolved > 0 ? 'border-red-200 bg-red-50' : ''}>
          <CardContent className="pt-4">
            <div className="flex items-center gap-2">
              <AlertTriangle className={`w-5 h-5 ${stats.totalUnresolved > 0 ? 'text-red-500' : 'text-muted-foreground'}`} />
              <div>
                <p className="text-xs text-muted-foreground">Unresolved</p>
                <p className={`text-2xl font-bold ${stats.totalUnresolved > 0 ? 'text-red-600' : ''}`}>
                  {stats.totalUnresolved}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
        
        <Card>
          <CardContent className="pt-4">
            <div className="flex items-center gap-2">
              <Clock className="w-5 h-5 text-yellow-500" />
              <div>
                <p className="text-xs text-muted-foreground">Awaiting Store</p>
                <p className="text-2xl font-bold text-yellow-600">{stats.pending}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        
        <Card className={stats.awaitingReview > 0 ? 'border-blue-200 bg-blue-50' : ''}>
          <CardContent className="pt-4">
            <div className="flex items-center gap-2">
              <Eye className={`w-5 h-5 ${stats.awaitingReview > 0 ? 'text-blue-500' : 'text-muted-foreground'}`} />
              <div>
                <p className="text-xs text-muted-foreground">Ready for Review</p>
                <p className={`text-2xl font-bold ${stats.awaitingReview > 0 ? 'text-blue-600' : ''}`}>
                  {stats.awaitingReview}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
        
        <Card>
          <CardContent className="pt-4">
            <div className="flex items-center gap-2">
              <CheckCircle className="w-5 h-5 text-green-500" />
              <div>
                <p className="text-xs text-muted-foreground">Resolved</p>
                <p className="text-2xl font-bold text-green-600">{stats.resolved}</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Failed Audits List */}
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
            <Button variant="outline" size="sm" onClick={fetchData}>
              <RefreshCw className="w-4 h-4 mr-2" />
              Refresh
            </Button>
          </div>
          
          {/* Priority: Show "Ready for Review" first */}
          {failedAudits
            .sort((a, b) => {
              // Sort by status priority, then by date
              const statusOrder = { resolution_submitted: 0, pending: 1, rejected: 2 };
              const aOrder = statusOrder[a.status] ?? 3;
              const bOrder = statusOrder[b.status] ?? 3;
              if (aOrder !== bOrder) return aOrder - bOrder;
              return new Date(b.createdAt) - new Date(a.createdAt);
            })
            .map((audit) => (
              <Card 
                key={audit.id}
                className={`cursor-pointer transition-all hover:shadow-md ${
                  audit.status === 'resolution_submitted' ? 'border-blue-300 bg-blue-50/50' :
                  audit.status === 'pending' ? 'border-yellow-300 bg-yellow-50/50' : ''
                }`}
                onClick={() => setSelectedAudit(audit)}
                data-testid={`failed-audit-${audit.id}`}
              >
                <CardContent className="p-4">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="flex-1 space-y-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        <Store className="w-4 h-4 text-muted-foreground" />
                        <span className="font-semibold">{audit.storeName}</span>
                        {getStatusBadge(audit.status)}
                        {audit.aiVerifiedOnResubmit && (
                          <Badge className="bg-green-500">AI Verified</Badge>
                        )}
                      </div>
                      
                      <div className="flex items-center gap-4 text-sm text-muted-foreground flex-wrap">
                        <span className="flex items-center gap-1">
                          <Smartphone className="w-3 h-3" />
                          {audit.modelName}
                        </span>
                        <span className="flex items-center gap-1">
                          <Calendar className="w-3 h-3" />
                          {format(new Date(audit.auditDate), 'MMM d, yyyy')}
                        </span>
                      </div>
                      
                      <div className="text-sm">
                        <span className="text-muted-foreground">Expected: </span>
                        <span className="font-mono font-semibold text-red-600">{audit.expectedSerial}</span>
                      </div>
                      
                      {audit.foundSerials?.length > 0 && (
                        <div className="text-sm">
                          <span className="text-muted-foreground">Found: </span>
                          <span className="font-mono">{audit.foundSerials.join(', ')}</span>
                        </div>
                      )}
                    </div>
                    
                    <div className="flex items-center gap-2">
                      <Button size="sm" variant="outline">
                        <Eye className="w-4 h-4 mr-1" />
                        View
                      </Button>
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
        </div>
      )}

      {/* Review Dialog */}
      <Dialog open={!!selectedAudit} onOpenChange={() => setSelectedAudit(null)}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="failed-audit-review-dialog">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-red-500" />
              Failed Audit Resolution
            </DialogTitle>
            <DialogDescription>
              {selectedAudit?.storeName} • {selectedAudit?.modelName}
            </DialogDescription>
          </DialogHeader>

          {selectedAudit && (
            <div className="space-y-6">
              {/* Status */}
              <div className="flex items-center gap-2">
                {getStatusBadge(selectedAudit.status)}
                {selectedAudit.aiVerifiedOnResubmit && (
                  <Badge className="bg-green-500">AI Verified on Resubmit</Badge>
                )}
              </div>

              {/* Serial Info */}
              <div className="p-4 bg-red-50 rounded-lg border border-red-200">
                <h4 className="font-semibold text-red-800 mb-2">Serial Number Mismatch</h4>
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <span className="text-muted-foreground">Expected:</span>
                    <p className="font-mono font-bold text-red-600">{selectedAudit.expectedSerial}</p>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Found in Image:</span>
                    <p className="font-mono">{selectedAudit.foundSerials?.join(', ') || 'None detected'}</p>
                  </div>
                </div>
                <p className="text-xs text-muted-foreground mt-2">
                  AI Confidence: {Math.round((selectedAudit.aiConfidence || 0) * 100)}%
                </p>
              </div>

              {/* Original Image */}
              <div>
                <Label className="text-sm font-medium">Original Submission</Label>
                <p className="text-xs text-muted-foreground mb-2">
                  {format(new Date(selectedAudit.originalSubmittedAt), 'MMM d, yyyy h:mm a')}
                </p>
                <div className="border rounded-lg overflow-hidden bg-gray-100">
                  <img 
                    src={selectedAudit.originalImageUrl} 
                    alt="Original submission" 
                    className="w-full max-h-64 object-contain"
                  />
                </div>
              </div>

              {/* Resolution Image (if submitted) */}
              {selectedAudit.resolutionImageUrl && (
                <div>
                  <Label className="text-sm font-medium flex items-center gap-2">
                    Resolution Submission
                    {selectedAudit.aiVerifiedOnResubmit && (
                      <CheckCircle className="w-4 h-4 text-green-500" />
                    )}
                  </Label>
                  <p className="text-xs text-muted-foreground mb-2">
                    {selectedAudit.resolutionSubmittedAt && format(new Date(selectedAudit.resolutionSubmittedAt), 'MMM d, yyyy h:mm a')}
                  </p>
                  <div className="border rounded-lg overflow-hidden bg-gray-100 border-blue-300">
                    <img 
                      src={selectedAudit.resolutionImageUrl} 
                      alt="Resolution submission" 
                      className="w-full max-h-64 object-contain"
                    />
                  </div>
                  {selectedAudit.resolutionNote && (
                    <p className="text-sm mt-2 p-2 bg-gray-50 rounded">
                      <MessageSquare className="w-3 h-3 inline mr-1" />
                      {selectedAudit.resolutionNote}
                    </p>
                  )}
                </div>
              )}

              {/* Review Section */}
              {selectedAudit.status === 'resolution_submitted' && (
                <div className="space-y-4 pt-4 border-t">
                  <div>
                    <Label>Review Note (Optional)</Label>
                    <Textarea
                      value={reviewNote}
                      onChange={(e) => setReviewNote(e.target.value)}
                      placeholder="Add a note for the store manager..."
                      rows={3}
                    />
                  </div>
                  
                  <div className="flex flex-col sm:flex-row gap-3">
                    <Button
                      variant="outline"
                      onClick={() => handleReview('request_resubmit')}
                      disabled={reviewing}
                      className="flex-1 border-yellow-300 text-yellow-700 hover:bg-yellow-50"
                    >
                      <RefreshCw className="w-4 h-4 mr-2" />
                      Request Resubmit
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => handleReview('reject')}
                      disabled={reviewing}
                      className="flex-1 border-red-300 text-red-700 hover:bg-red-50"
                    >
                      <XCircle className="w-4 h-4 mr-2" />
                      Reject
                    </Button>
                    <Button
                      onClick={() => handleReview('approve')}
                      disabled={reviewing}
                      className="flex-1 bg-green-600 hover:bg-green-700"
                    >
                      <CheckCircle className="w-4 h-4 mr-2" />
                      Approve
                    </Button>
                  </div>
                </div>
              )}

              {selectedAudit.status === 'pending' && (
                <div className="p-4 bg-yellow-50 rounded-lg border border-yellow-200 text-center">
                  <Clock className="w-8 h-8 mx-auto text-yellow-500 mb-2" />
                  <p className="font-medium">Awaiting Store Response</p>
                  <p className="text-sm text-muted-foreground">
                    The store manager needs to submit a new photo with the correct serial number
                  </p>
                </div>
              )}
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default FailedAuditResolutions;
