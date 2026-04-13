import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { format } from 'date-fns';

const SubmissionDetailDialog = ({ submission, onClose, onImageClick }) => (
  <Dialog open={!!submission} onOpenChange={onClose}>
    <DialogContent className="max-w-4xl" data-testid="submission-detail-dialog">
      <DialogHeader>
        <DialogTitle className="text-xl">{submission?.taskTitle}</DialogTitle>
        <DialogDescription>
          {submission?.storeName} &bull; {submission?.storeManagerName} &bull; {submission?.date}
        </DialogDescription>
      </DialogHeader>
      {submission && (
        <div className="space-y-4 max-h-[600px] overflow-y-auto">
          <div className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <Label className="text-xs text-muted-foreground">Status</Label>
              <p className="mt-1"><span className={`status-badge status-${submission.status}`}>{submission.status}</span></p>
            </div>
            <div>
              <Label className="text-xs text-muted-foreground">Submitted At</Label>
              <p className="mt-1">{format(new Date(submission.submittedAt), 'MMM d, yyyy - h:mm a')}</p>
            </div>
            {submission.rating && (
              <div>
                <Label className="text-xs text-muted-foreground">Rating</Label>
                <div className="flex items-center space-x-1 mt-1">
                  {[1, 2, 3, 4, 5].map(star => (
                    <span key={star} className={`text-lg ${star <= submission.rating ? 'text-yellow-500' : 'text-gray-300'}`}>★</span>
                  ))}
                </div>
              </div>
            )}
            {submission.reviewedBy && (
              <div><Label className="text-xs text-muted-foreground">Reviewed By</Label><p className="mt-1">{submission.reviewedBy}</p></div>
            )}
          </div>
          <div><Label className="text-xs text-muted-foreground">Task Description</Label><p className="mt-1 text-sm">{submission.taskDescription}</p></div>
          {submission.textPrompt && (
            <div className="p-3 bg-blue-50 rounded-lg border border-blue-200">
              <Label className="text-xs text-blue-600 font-medium">Question</Label>
              <p className="text-sm mt-1 font-medium">{submission.textPrompt}</p>
              <Label className="text-xs text-muted-foreground mt-2 block">Answer</Label>
              <p className="text-sm mt-1 bg-white p-2 rounded border">{submission.textResponse || 'No response'}</p>
            </div>
          )}
          {!submission.textPrompt && submission.textResponse && (
            <div>
              <Label className="text-xs text-muted-foreground">Text Response</Label>
              <p className="mt-1 text-sm bg-gray-50 p-2 rounded">{submission.textResponse}</p>
            </div>
          )}
          {submission.comments && (
            <div><Label className="text-xs text-muted-foreground">Review Comments</Label><p className="mt-1 text-sm">{submission.comments}</p></div>
          )}
          {submission.images?.length > 0 && (
            <div>
              <Label className="text-xs text-muted-foreground">Submitted Photos ({submission.images.length})</Label>
              <div className="grid grid-cols-3 gap-3 mt-2">
                {submission.images.map((img, idx) => (
                  <div key={`detail-${submission.id}-${idx}`} className="image-preview aspect-square cursor-pointer hover:ring-2 hover:ring-primary transition-all"
                    onClick={() => onImageClick(img)} data-testid={`submission-image-${idx}`}>
                    <img src={img} alt={`Photo ${idx + 1}`} />
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </DialogContent>
  </Dialog>
);

export default SubmissionDetailDialog;
