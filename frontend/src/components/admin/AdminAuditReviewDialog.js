import { useState } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { CheckCircle, XCircle, RefreshCw, AlertTriangle, Eye, Image as ImageIcon } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const formatDateTime = (dateStr) => {
  if (!dateStr) return 'N/A';
  try { return new Date(dateStr).toLocaleString('en-US', { year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }); }
  catch (err) { return dateStr; }
};

const AdminAuditReviewDialog = ({ audit, onClose, onReviewComplete }) => {
  const [reviewNote, setReviewNote] = useState('');
  const [reviewing, setReviewing] = useState(false);

  const handleReview = async (action) => {
    setReviewing(true);
    try {
      await axios.post(`${API}/admin/failed-audits/review`, null, {
        params: { resolution_id: audit.id, action, note: reviewNote || null }
      });
      const actionText = action === 'approve' ? 'Approved' : action === 'reject' ? 'Rejected' : 'Requested resubmission';
      toast.success(`${actionText} successfully`);
      onClose();
      onReviewComplete?.();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to submit review');
    } finally { setReviewing(false); }
  };

  return (
    <Dialog open={!!audit} onOpenChange={() => onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="admin-audit-review-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-red-500" />Failed Audit Review
          </DialogTitle>
          <DialogDescription>
            {audit?.storeName} &bull; {audit?.modelName}
          </DialogDescription>
        </DialogHeader>

        {audit && (
          <div className="space-y-5">
            <div className="flex items-center gap-2 flex-wrap">
              {audit.status === 'pending' ? (
                <Badge variant="outline" className="bg-yellow-100 text-yellow-800 border-yellow-300">Awaiting Store Response</Badge>
              ) : (
                <Badge variant="outline" className="bg-blue-100 text-blue-800 border-blue-300">Resolution Submitted</Badge>
              )}
              {audit.aiVerifiedOnResubmit && <Badge className="bg-green-500">AI Verified on Resubmit</Badge>}
            </div>

            <div className="p-4 bg-red-50 rounded-lg border border-red-200">
              <h4 className="font-semibold text-red-800 mb-2">Serial Number Mismatch</h4>
              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <span className="text-muted-foreground">Expected:</span>
                  <p className="font-mono font-bold text-red-600">{audit.expectedSerial}</p>
                </div>
                <div>
                  <span className="text-muted-foreground">Found in Image:</span>
                  <p className="font-mono">{audit.foundSerials?.join(', ') || 'None detected'}</p>
                </div>
              </div>
              <p className="text-xs text-muted-foreground mt-2">
                AI Confidence: {Math.round((audit.aiConfidence || 0) * 100)}%
              </p>
            </div>

            <div>
              <Label className="text-sm font-medium flex items-center gap-2">
                <ImageIcon className="w-4 h-4" /> Original Submission
              </Label>
              <p className="text-xs text-muted-foreground mb-2">{formatDateTime(audit.originalSubmittedAt)}</p>
              {audit.originalImageUrl ? (
                <div className="border rounded-lg overflow-hidden bg-gray-100">
                  <img src={audit.originalImageUrl} alt="Original submission" className="w-full max-h-72 object-contain" />
                </div>
              ) : (
                <div className="border rounded-lg p-6 bg-gray-50 text-center text-muted-foreground text-sm">
                  <ImageIcon className="w-8 h-8 mx-auto mb-2 opacity-40" />
                  Image no longer available (resolution already approved or older than 14 days after approval).
                </div>
              )}
            </div>

            {audit.resolutionImageUrl && (
              <div>
                <Label className="text-sm font-medium flex items-center gap-2">
                  <ImageIcon className="w-4 h-4 text-blue-600" /> Resolution Submission
                  {audit.aiVerifiedOnResubmit && <CheckCircle className="w-4 h-4 text-green-500" />}
                </Label>
                <p className="text-xs text-muted-foreground mb-2">{formatDateTime(audit.resolutionSubmittedAt)}</p>
                <div className="border rounded-lg overflow-hidden bg-gray-100 border-blue-300">
                  <img src={audit.resolutionImageUrl} alt="Resolution submission" className="w-full max-h-72 object-contain" />
                </div>
                {audit.resolutionNote && (
                  <p className="text-sm mt-2 p-2 bg-gray-50 rounded italic">"{audit.resolutionNote}"</p>
                )}
              </div>
            )}

            <div className="space-y-4 pt-4 border-t">
              <div className="p-3 bg-blue-50 rounded-lg border border-blue-200">
                <p className="text-sm text-blue-800">
                  <Eye className="w-4 h-4 inline mr-1" />
                  If the expected serial number <span className="font-mono font-bold">({audit.expectedSerial})</span> is clearly visible in the photo, you can approve this audit directly.
                </p>
              </div>

              <div>
                <Label>Review Note (Optional)</Label>
                <Textarea
                  value={reviewNote}
                  onChange={(e) => setReviewNote(e.target.value)}
                  placeholder="e.g., Serial number clearly visible, AI misread..."
                  rows={2}
                  data-testid="admin-review-note"
                />
              </div>

              <div className="flex flex-col sm:flex-row gap-3">
                {audit.status === 'resolution_submitted' && (
                  <Button variant="outline" onClick={() => handleReview('request_resubmit')} disabled={reviewing}
                    className="flex-1 border-yellow-300 text-yellow-700 hover:bg-yellow-50" data-testid="admin-request-resubmit-btn">
                    <RefreshCw className="w-4 h-4 mr-2" />Request Resubmit
                  </Button>
                )}
                <Button variant="outline" onClick={() => handleReview('reject')} disabled={reviewing}
                  className="flex-1 border-red-300 text-red-700 hover:bg-red-50" data-testid="admin-reject-btn">
                  <XCircle className="w-4 h-4 mr-2" />Reject
                </Button>
                <Button onClick={() => handleReview('approve')} disabled={reviewing}
                  className="flex-1 bg-green-600 hover:bg-green-700" data-testid="admin-approve-btn">
                  <CheckCircle className="w-4 h-4 mr-2" />
                  {reviewing ? 'Processing...' : 'Approve (Verified by Admin)'}
                </Button>
              </div>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};

export default AdminAuditReviewDialog;
