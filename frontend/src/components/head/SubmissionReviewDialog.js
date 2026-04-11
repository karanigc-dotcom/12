import { useState } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const SubmissionReviewDialog = ({ submission, onClose, onReviewComplete }) => {
  const [reviewStatus, setReviewStatus] = useState('approved');
  const [rating, setRating] = useState(5);
  const [comments, setComments] = useState('');
  const [reviewing, setReviewing] = useState(false);

  const handleReview = async () => {
    setReviewing(true);
    try {
      await axios.post(`${API}/head/review`, {
        submissionId: submission.id,
        status: reviewStatus,
        rating,
        comments,
      });
      toast.success('Review submitted successfully');
      setComments('');
      setRating(5);
      setReviewStatus('approved');
      onClose();
      onReviewComplete?.();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to submit review');
    } finally {
      setReviewing(false);
    }
  };

  return (
    <Dialog open={!!submission} onOpenChange={() => onClose()}>
      <DialogContent className="max-w-2xl" data-testid="review-dialog">
        <DialogHeader>
          <DialogTitle>{submission?.taskTitle}</DialogTitle>
          <DialogDescription>
            {submission?.storeName} &bull; {submission?.storeManagerName}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div>
            <Label className="text-sm font-medium">Task Description</Label>
            <p className="text-sm text-muted-foreground mt-1">
              {submission?.taskDescription}
            </p>
          </div>

          {submission?.images && submission.images.length > 0 && (
            <div>
              <Label className="text-sm font-medium">Submitted Images</Label>
              <div className="grid grid-cols-3 gap-3 mt-2">
                {submission.images.map((img, idx) => (
                  <div key={`img-${idx}-${img.slice(-8)}`} className="image-preview aspect-square">
                    <img src={img} alt={`Submission ${idx + 1}`} />
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-3">
            <div>
              <Label className="text-sm font-medium">Status</Label>
              <Select value={reviewStatus} onValueChange={setReviewStatus}>
                <SelectTrigger className="mt-1" data-testid="review-status-select">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="approved">Approved</SelectItem>
                  <SelectItem value="rejected">Rejected</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div>
              <Label className="text-sm font-medium">Rating (1-5)</Label>
              <div className="flex items-center space-x-2 mt-2">
                {[1, 2, 3, 4, 5].map((star) => (
                  <button
                    key={star}
                    onClick={() => setRating(star)}
                    className="text-2xl focus:outline-none"
                    data-testid={`rating-star-${star}`}
                  >
                    <span className={star <= rating ? 'text-yellow-500' : 'text-gray-300'}>
                      &#9733;
                    </span>
                  </button>
                ))}
              </div>
            </div>

            <div>
              <Label className="text-sm font-medium">Comments (Optional)</Label>
              <Textarea
                value={comments}
                onChange={(e) => setComments(e.target.value)}
                placeholder="Add your feedback..."
                rows={4}
                className="mt-1"
                data-testid="review-comments-textarea"
              />
            </div>
          </div>

          <div className="flex space-x-3">
            <Button
              variant="outline"
              onClick={onClose}
              className="flex-1"
              data-testid="cancel-review-button"
            >
              Cancel
            </Button>
            <Button
              onClick={handleReview}
              disabled={reviewing}
              className="flex-1 btn-primary"
              data-testid="submit-review-button"
            >
              {reviewing ? 'Submitting...' : 'Submit Review'}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default SubmissionReviewDialog;
