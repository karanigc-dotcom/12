import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { format } from 'date-fns';
import { AlertTriangle, CheckCircle, XCircle, Clock, RefreshCw, Eye, MessageSquare } from 'lucide-react';

const STATUS_BADGES = {
  pending: { className: 'bg-yellow-100 text-yellow-800 border-yellow-300', label: 'Awaiting Store Response' },
  resolution_submitted: { className: 'bg-blue-100 text-blue-800 border-blue-300', label: 'Ready for Review' },
  approved: { className: 'bg-green-100 text-green-800 border-green-300', label: 'Approved' },
  rejected: { className: 'bg-red-100 text-red-800 border-red-300', label: 'Rejected' },
};

const StatusBadge = ({ status }) => {
  const cfg = STATUS_BADGES[status];
  if (!cfg) return <Badge variant="outline">{status}</Badge>;
  return <Badge variant="outline" className={cfg.className}>{cfg.label}</Badge>;
};

const AuditReviewDialog = ({ audit, onClose, reviewNote, setReviewNote, onReview, reviewing }) => (
  <Dialog open={!!audit} onOpenChange={onClose}>
    <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="failed-audit-review-dialog">
      <DialogHeader>
        <DialogTitle className="flex items-center gap-2">
          <AlertTriangle className="w-5 h-5 text-red-500" />Failed Audit Resolution
        </DialogTitle>
        <DialogDescription>{audit?.storeName} - {audit?.modelName}</DialogDescription>
      </DialogHeader>

      {audit && (
        <div className="space-y-6">
          <div className="flex items-center gap-2">
            <StatusBadge status={audit.status} />
            {audit.aiVerifiedOnResubmit && <Badge className="bg-green-500">AI Verified on Resubmit</Badge>}
          </div>

          {/* Serial Info */}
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
            <p className="text-xs text-muted-foreground mt-2">AI Confidence: {Math.round((audit.aiConfidence || 0) * 100)}%</p>
          </div>

          {/* Original Image */}
          <div>
            <Label className="text-sm font-medium">Original Submission</Label>
            <p className="text-xs text-muted-foreground mb-2">{format(new Date(audit.originalSubmittedAt), 'MMM d, yyyy h:mm a')}</p>
            <div className="border rounded-lg overflow-hidden bg-gray-100">
              <img src={audit.originalImageUrl} alt="Original submission" className="w-full max-h-64 object-contain" />
            </div>
          </div>

          {/* Resolution Image */}
          {audit.resolutionImageUrl && (
            <div>
              <Label className="text-sm font-medium flex items-center gap-2">
                Resolution Submission
                {audit.aiVerifiedOnResubmit && <CheckCircle className="w-4 h-4 text-green-500" />}
              </Label>
              <p className="text-xs text-muted-foreground mb-2">
                {audit.resolutionSubmittedAt && format(new Date(audit.resolutionSubmittedAt), 'MMM d, yyyy h:mm a')}
              </p>
              <div className="border rounded-lg overflow-hidden bg-gray-100 border-blue-300">
                <img src={audit.resolutionImageUrl} alt="Resolution submission" className="w-full max-h-64 object-contain" />
              </div>
              {audit.resolutionNote && (
                <p className="text-sm mt-2 p-2 bg-gray-50 rounded"><MessageSquare className="w-3 h-3 inline mr-1" />{audit.resolutionNote}</p>
              )}
            </div>
          )}

          {/* Review Section — resolution_submitted */}
          {audit.status === 'resolution_submitted' && (
            <div className="space-y-4 pt-4 border-t">
              <div>
                <Label>Review Note (Optional)</Label>
                <Textarea value={reviewNote} onChange={(e) => setReviewNote(e.target.value)} placeholder="Add a note for the store manager..." rows={3} />
              </div>
              <div className="flex flex-col sm:flex-row gap-3">
                <Button variant="outline" onClick={() => onReview('request_resubmit')} disabled={reviewing} className="flex-1 border-yellow-300 text-yellow-700 hover:bg-yellow-50">
                  <RefreshCw className="w-4 h-4 mr-2" />Request Resubmit
                </Button>
                <Button variant="outline" onClick={() => onReview('reject')} disabled={reviewing} className="flex-1 border-red-300 text-red-700 hover:bg-red-50">
                  <XCircle className="w-4 h-4 mr-2" />Reject
                </Button>
                <Button onClick={() => onReview('approve')} disabled={reviewing} className="flex-1 bg-green-600 hover:bg-green-700" data-testid="approve-resolution-btn">
                  <CheckCircle className="w-4 h-4 mr-2" />Approve
                </Button>
              </div>
            </div>
          )}

          {/* Pending — manual review */}
          {audit.status === 'pending' && (
            <div className="space-y-4 pt-4 border-t">
              <div className="p-4 bg-yellow-50 rounded-lg border border-yellow-200">
                <div className="flex items-start gap-3">
                  <Clock className="w-5 h-5 text-yellow-500 mt-0.5" />
                  <div>
                    <p className="font-medium text-yellow-800">AI Verification Failed</p>
                    <p className="text-sm text-yellow-700 mt-1">The AI could not match the serial number. Review the image above - if the correct serial number is visible, you can manually approve this audit.</p>
                  </div>
                </div>
              </div>
              <div className="p-4 bg-blue-50 rounded-lg border border-blue-200">
                <h4 className="font-semibold text-blue-800 flex items-center gap-2 mb-3"><Eye className="w-4 h-4" />Manual Review Option</h4>
                <p className="text-sm text-blue-700 mb-4">
                  If you can see the expected serial number <span className="font-mono font-bold">({audit.expectedSerial})</span> clearly in the original image, you can approve this audit directly.
                </p>
                <div>
                  <Label>Review Note (Optional)</Label>
                  <Textarea value={reviewNote} onChange={(e) => setReviewNote(e.target.value)}
                    placeholder="e.g., Serial number clearly visible in image, AI misread..." rows={2} className="mt-1" />
                </div>
              </div>
              <div className="flex flex-col sm:flex-row gap-3">
                <Button variant="outline" onClick={onClose} className="flex-1">Wait for Store Response</Button>
                <Button onClick={() => onReview('approve')} disabled={reviewing} className="flex-1 bg-green-600 hover:bg-green-700" data-testid="direct-approve-btn">
                  <CheckCircle className="w-4 h-4 mr-2" />{reviewing ? 'Approving...' : 'Approve (Verified by RM)'}
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </DialogContent>
  </Dialog>
);

export { AuditReviewDialog, StatusBadge };
export default AuditReviewDialog;
