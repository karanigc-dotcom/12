import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Progress } from '@/components/ui/progress';
import { toast } from 'sonner';
import { CheckCircle, Zap, Clock, ImageIcon } from 'lucide-react';
import { format } from 'date-fns';
import { RatingPickerOverlay, ReviewActionBar } from './QuickReviewParts';
import { useOptimisticReview } from '@/hooks/useOptimistic';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const QuickReview = ({ isOpen, onClose, submissions, onReviewComplete, submissionsQueryKey }) => {
  const [currentIndex, setCurrentIndex] = useState(0);
  const [reviewedCount, setReviewedCount] = useState(0);
  const [selectedRating, setSelectedRating] = useState(5);
  const [showRatingPicker, setShowRatingPicker] = useState(false);
  const [pendingAction, setPendingAction] = useState(null);
  const [loadedImages, setLoadedImages] = useState({});

  const reviewMutation = useOptimisticReview(submissionsQueryKey || ['head', 'submissions']);

  const pendingSubmissions = submissions.filter(s => s.status === 'pending');
  const currentSubmission = pendingSubmissions[currentIndex];
  const totalPending = pendingSubmissions.length;
  const progress = totalPending > 0 ? ((reviewedCount / totalPending) * 100) : 0;

  // Load images for current submission
  useEffect(() => {
    if (currentSubmission && !loadedImages[currentSubmission.id]) {
      axios.get(`${API}/head/submission/${currentSubmission.id}`)
        .then(r => setLoadedImages(prev => ({ ...prev, [currentSubmission.id]: r.data.images || [] })))
        .catch(() => setLoadedImages(prev => ({ ...prev, [currentSubmission.id]: [] })));
    }
  }, [currentIndex, currentSubmission, loadedImages]);

  const currentImages = currentSubmission ? (loadedImages[currentSubmission.id] || currentSubmission.images || []) : [];

  // Reset on open
  useEffect(() => {
    if (isOpen) {
      setCurrentIndex(0);
      setReviewedCount(0);
      setSelectedRating(5);
      setShowRatingPicker(false);
      setPendingAction(null);
    }
  }, [isOpen]);

  // Keyboard shortcuts
  useEffect(() => {
    if (!isOpen || showRatingPicker) return;
    const handleKeyDown = (e) => {
      if (e.key === 'ArrowLeft' && currentIndex > 0) setCurrentIndex(prev => prev - 1);
      else if (e.key === 'ArrowRight' && currentIndex < totalPending - 1) setCurrentIndex(prev => prev + 1);
      else if (e.key === 'a' || e.key === 'A') handleQuickAction('approved');
      else if (e.key === 'r' || e.key === 'R') handleQuickAction('rejected');
      else if (e.key === 's' || e.key === 'S') handleSkip();
      else if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, currentIndex, totalPending, showRatingPicker]);

  const handleQuickAction = (status) => { setPendingAction(status); setShowRatingPicker(true); };

  const handleConfirmWithRating = () => {
    if (!currentSubmission || !pendingAction) return;

    const action = pendingAction;
    const rating = selectedRating;
    const isLast = currentIndex >= totalPending - 1;
    const count = reviewedCount + 1;

    // Optimistic: update UI immediately
    reviewMutation.mutate(
      { submissionId: currentSubmission.id, status: action, rating, comments: null },
      {
        onSuccess: () => {
          toast.success(`${action === 'approved' ? 'Approved' : 'Rejected'} with ${rating} stars!`, { duration: 1500 });
        },
        onError: () => {
          toast.error('Review failed \u2014 reverted');
        },
      }
    );

    // Advance UI without waiting for network
    setReviewedCount(count);
    setShowRatingPicker(false);
    setPendingAction(null);
    setSelectedRating(5);

    if (!isLast) {
      setCurrentIndex(prev => prev + 1);
    } else {
      toast.success(`Quick Review complete! Reviewed ${count} submissions.`, { duration: 3000 });
      onReviewComplete();
      onClose();
    }
  };

  const handleSkip = () => {
    if (currentIndex < totalPending - 1) { setCurrentIndex(prev => prev + 1); toast.info('Skipped', { duration: 1000 }); }
    else toast.info('No more submissions to review');
  };

  if (!isOpen) return null;

  if (totalPending === 0) {
    return (
      <Dialog open={isOpen} onOpenChange={onClose}>
        <DialogContent className="max-w-md" data-testid="quick-review-empty-dialog">
          <DialogHeader><DialogTitle className="flex items-center gap-2"><Zap className="w-5 h-5 text-yellow-500" />Quick Review</DialogTitle></DialogHeader>
          <div className="text-center py-8">
            <CheckCircle className="w-16 h-16 mx-auto text-green-500 mb-4" />
            <p className="text-lg font-medium">All caught up!</p>
            <p className="text-muted-foreground mt-2">No pending submissions to review.</p>
          </div>
          <Button onClick={onClose} className="w-full">Close</Button>
        </DialogContent>
      </Dialog>
    );
  }

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="max-w-4xl max-h-[90vh] overflow-hidden w-[95vw] sm:w-auto" data-testid="quick-review-dialog">
        <DialogHeader>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <DialogTitle className="flex items-center gap-2 text-base sm:text-lg"><Zap className="w-5 h-5 text-yellow-500" />Quick Review</DialogTitle>
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <span>{currentIndex + 1} of {totalPending}</span>
              <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">{reviewedCount} reviewed</span>
            </div>
          </div>
          <DialogDescription className="text-xs sm:text-sm hidden sm:block">Press A to approve, R to reject, S to skip</DialogDescription>
        </DialogHeader>

        <div className="mb-4">
          <Progress value={progress} className="h-2" />
          <p className="text-xs text-muted-foreground mt-1 text-right">{reviewedCount}/{totalPending} reviewed ({Math.round(progress)}%)</p>
        </div>

        {showRatingPicker && (
          <RatingPickerOverlay pendingAction={pendingAction} selectedRating={selectedRating} setSelectedRating={setSelectedRating}
            onConfirm={handleConfirmWithRating} onCancel={() => { setShowRatingPicker(false); setPendingAction(null); }} reviewing={reviewMutation.isPending} />
        )}

        {/* Submission Preview */}
        <div className="space-y-4 overflow-y-auto max-h-[50vh]">
          <Card className="border-2">
            <CardHeader className="pb-2">
              <div className="flex items-start justify-between">
                <div>
                  <CardTitle className="text-lg">{currentSubmission?.taskTitle}</CardTitle>
                  <CardDescription className="flex items-center gap-2 mt-1">
                    <span>{currentSubmission?.storeName}</span><span>-</span><span>{currentSubmission?.storeManagerName}</span>
                  </CardDescription>
                </div>
                <div className="flex items-center gap-1 text-xs text-muted-foreground bg-yellow-100 text-yellow-700 px-2 py-1 rounded-full">
                  <Clock className="w-3 h-3" />
                  {currentSubmission?.submittedAt && format(new Date(currentSubmission.submittedAt), 'MMM d, h:mm a')}
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground mb-4">{currentSubmission?.taskDescription}</p>
              {currentImages.length > 0 ? (
                <div className="grid grid-cols-3 gap-3">
                  {currentImages.map((img, idx) => (
                    <div key={`review-${currentSubmission?.id}-${idx}`}
                      className="aspect-square rounded-lg overflow-hidden border bg-gray-100 cursor-pointer hover:ring-2 hover:ring-primary transition-all"
                      onClick={() => window.open(img, '_blank')}>
                      <img src={img} alt={`Submission ${idx + 1}`} className="w-full h-full object-cover" />
                    </div>
                  ))}
                </div>
              ) : (
                <div className="flex items-center justify-center p-8 bg-gray-50 rounded-lg">
                  <div className="text-center text-muted-foreground"><ImageIcon className="w-8 h-8 mx-auto mb-2 opacity-50" /><p className="text-sm">No images submitted</p></div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        <ReviewActionBar currentIndex={currentIndex} totalPending={totalPending} reviewing={reviewMutation.isPending}
          onPrevious={() => currentIndex > 0 && setCurrentIndex(prev => prev - 1)}
          onNext={() => currentIndex < totalPending - 1 && setCurrentIndex(prev => prev + 1)}
          onSkip={handleSkip}
          onApprove={() => handleQuickAction('approved')}
          onReject={() => handleQuickAction('rejected')} />
      </DialogContent>
    </Dialog>
  );
};

export default QuickReview;
