import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { CheckCircle, XCircle, AlertTriangle, Eye, Store } from 'lucide-react';
import { format } from 'date-fns';

const formatConfidence = (c) => c <= 1 ? Math.round(c * 100) : Math.round(c || 0);
const VERIFICATION_BG = { failed: 'bg-red-100', review_needed: 'bg-yellow-100' };
const CONFIDENCE_COLOR = (c) => c >= 70 ? 'text-green-700' : c >= 40 ? 'text-yellow-700' : 'text-red-700';

const MOBILE_ROW_STYLES = {
  failed: 'bg-red-100 border-red-300',
  review_needed: 'bg-yellow-100 border-yellow-300',
  needs_review: 'bg-yellow-100 border-yellow-300',
  verified: 'bg-green-50 border-green-200',
};

const getVerificationStatus = (submission) =>
  submission?.verification?.status || submission?.verificationResult?.status || submission?.verificationStatus;

export const AuditStoreCard = ({ task, onViewPhoto }) => {
  const submissions = task.submittedImages || [];
  const verified = submissions.filter(s => getVerificationStatus(s) === 'verified').length;
  const failed = submissions.filter(s => getVerificationStatus(s) === 'failed').length;
  const review = submissions.filter(s => {
    const st = getVerificationStatus(s);
    return st === 'needs_review' || st === 'review_needed';
  }).length;

  const needsAttention = failed > 0 || review > 0;

  return (
    <Card className={`transition-all ${
      needsAttention ? 'border-red-300 bg-red-50 shadow-md'
        : task.status === 'completed' ? 'border-green-200 bg-green-50' : ''
    }`}>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Store className="w-5 h-5 text-muted-foreground" />
            <div><CardTitle className="text-lg">{task.storeName}</CardTitle><CardDescription>{task.storeId}</CardDescription></div>
          </div>
          <div className="flex items-center gap-2">
            {needsAttention && (
              <span className="flex items-center gap-1 px-3 py-1 rounded-full bg-red-100 text-red-700 text-sm font-medium animate-pulse">
                <AlertTriangle className="w-4 h-4" />Review Required
              </span>
            )}
            {task.status === 'completed' && !needsAttention && (
              <span className="flex items-center gap-1 px-3 py-1 rounded-full bg-green-100 text-green-700 text-sm font-medium">
                <CheckCircle className="w-4 h-4" />Verified
              </span>
            )}
            {task.status === 'pending' && <span className="px-3 py-1 rounded-full bg-gray-100 text-gray-700 text-sm">Pending</span>}
            {task.status === 'partial' && !needsAttention && (
              <span className="px-3 py-1 rounded-full bg-yellow-100 text-yellow-700 text-sm">In Progress ({submissions.length}/3)</span>
            )}
          </div>
        </div>
      </CardHeader>
      <CardContent>
        <div className="space-y-3">
          {task.assignedMobiles.map((mobile, idx) => {
            const submission = submissions.find(s => s.mobileId === mobile.id);
            const verification = submission?.verification || submission?.verificationResult;
            const vStatus = verification?.status || submission?.verificationStatus;
            const isFailed = vStatus === 'failed';
            const isReview = vStatus === 'needs_review' || vStatus === 'review_needed';
            const isVerified = vStatus === 'verified';

            return (
              <div key={mobile.id} className={`flex items-center justify-between p-3 rounded-lg border ${MOBILE_ROW_STYLES[vStatus] || 'bg-secondary'}`}>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold px-2 py-0.5 rounded bg-primary/10 text-primary">#{idx + 1}</span>
                    <span className="font-medium truncate">{mobile.modelName}</span>
                  </div>
                  <div className="mt-1 font-mono text-sm text-muted-foreground">SN: {mobile.serialNumber}</div>
                  {(verification || vStatus) && (
                    <div className="mt-1 flex items-center gap-2 flex-wrap">
                      {isVerified && <span className="flex items-center gap-1 text-xs text-green-700"><CheckCircle className="w-3 h-3" />Verified ({formatConfidence(verification?.confidence)}%)</span>}
                      {isFailed && <span className="flex items-center gap-1 text-xs text-red-700 font-semibold"><XCircle className="w-3 h-3" />Serial NOT Found ({formatConfidence(verification?.confidence)}%)</span>}
                      {isReview && <span className="flex items-center gap-1 text-xs text-yellow-700 font-semibold"><AlertTriangle className="w-3 h-3" />Needs Review ({formatConfidence(verification?.confidence)}%)</span>}
                      {(verification?.found_serials?.length > 0 || verification?.extracted_serial) && (
                        <span className="text-xs text-muted-foreground">Found: {verification.found_serials?.join(', ') || verification.extracted_serial || 'N/A'}</span>
                      )}
                    </div>
                  )}
                </div>
                {submission?.imageUrl && (
                  <Button size="sm" variant={isFailed || isReview ? 'destructive' : 'outline'}
                    onClick={() => onViewPhoto(submission.imageUrl, { mobile, submission, task })}>
                    <Eye className="w-4 h-4 mr-2" />View Photo
                  </Button>
                )}
                {!submission && <span className="text-xs text-muted-foreground px-3 py-1 bg-gray-100 rounded">Not Submitted</span>}
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
};

export const AuditImageDialog = ({ selectedImage, selectedAudit, onClose }) => (
  <Dialog open={!!selectedImage} onOpenChange={onClose}>
    <DialogContent className="max-w-4xl">
      <DialogHeader>
        <DialogTitle className="flex items-center gap-2">
          {selectedAudit?.submission?.verification?.status === 'failed' && <XCircle className="w-5 h-5 text-red-600" />}
          {selectedAudit?.submission?.verification?.status === 'review_needed' && <AlertTriangle className="w-5 h-5 text-yellow-600" />}
          {selectedAudit?.submission?.verification?.status === 'verified' && <CheckCircle className="w-5 h-5 text-green-600" />}
          Audit Photo - {selectedAudit?.mobile?.modelName}
        </DialogTitle>
      </DialogHeader>
      {selectedAudit && (
        <div className="space-y-4">
          <div className={`p-4 rounded-lg ${VERIFICATION_BG[selectedAudit.submission?.verification?.status] || 'bg-green-100'}`}>
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div><span className="text-muted-foreground">Store:</span><span className="ml-2 font-medium">{selectedAudit.task?.storeName}</span></div>
              <div><span className="text-muted-foreground">Model:</span><span className="ml-2 font-medium">{selectedAudit.mobile?.modelName}</span></div>
              <div><span className="text-muted-foreground">Expected Serial:</span><span className="ml-2 font-mono font-bold">{selectedAudit.mobile?.serialNumber}</span></div>
              <div><span className="text-muted-foreground">AI Confidence:</span>
                <span className={`ml-2 font-bold ${CONFIDENCE_COLOR(selectedAudit.submission?.verification?.confidence || 0)}`}>
                  {selectedAudit.submission?.verification?.confidence || 0}%
                </span>
              </div>
            </div>
            {selectedAudit.submission?.verification?.found_serials?.length > 0 && (
              <div className="mt-3 pt-3 border-t">
                <span className="text-sm text-muted-foreground">Serials found in image:</span>
                <div className="mt-1 font-mono text-sm">{selectedAudit.submission.verification.found_serials.join(', ') || 'None detected'}</div>
              </div>
            )}
            {selectedAudit.submission?.verification?.notes && (
              <div className="mt-2 text-sm text-muted-foreground"><span className="font-medium">AI Notes:</span> {selectedAudit.submission.verification.notes}</div>
            )}
          </div>
          <div className="flex justify-center bg-gray-100 rounded-lg p-4">
            <img src={selectedImage} alt="Audit submission" className="max-h-[60vh] rounded-lg shadow-lg" />
          </div>
          <div className="text-xs text-muted-foreground text-center">
            Submitted: {selectedAudit.submission?.submittedAt ? format(new Date(selectedAudit.submission.submittedAt), 'PPpp') : 'N/A'}
          </div>
        </div>
      )}
    </DialogContent>
  </Dialog>
);
