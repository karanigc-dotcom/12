import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Progress } from '@/components/ui/progress';
import { toast } from 'sonner';
import { 
  CheckCircle, 
  XCircle, 
  ChevronLeft, 
  ChevronRight, 
  Zap, 
  Star,
  Clock,
  ImageIcon,
  X,
  SkipForward
} from 'lucide-react';
import { format } from 'date-fns';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const QuickReview = ({ isOpen, onClose, submissions, onReviewComplete }) => {
  const [currentIndex, setCurrentIndex] = useState(0);
  const [reviewing, setReviewing] = useState(false);
  const [reviewedCount, setReviewedCount] = useState(0);
  const [selectedRating, setSelectedRating] = useState(5);
  const [showRatingPicker, setShowRatingPicker] = useState(false);
  const [pendingAction, setPendingAction] = useState(null);
  const [loadedImages, setLoadedImages] = useState({});

  // Filter only pending submissions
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
  }, [currentIndex, currentSubmission]);

  const currentImages = currentSubmission ? (loadedImages[currentSubmission.id] || currentSubmission.images || []) : [];

  // Reset state when dialog opens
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
      if (e.key === 'ArrowLeft' && currentIndex > 0) {
        setCurrentIndex(prev => prev - 1);
      } else if (e.key === 'ArrowRight' && currentIndex < totalPending - 1) {
        setCurrentIndex(prev => prev + 1);
      } else if (e.key === 'a' || e.key === 'A') {
        handleQuickAction('approved');
      } else if (e.key === 'r' || e.key === 'R') {
        handleQuickAction('rejected');
      } else if (e.key === 's' || e.key === 'S') {
        handleSkip();
      } else if (e.key === 'Escape') {
        onClose();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, currentIndex, totalPending, showRatingPicker]);

  const handleQuickAction = (status) => {
    setPendingAction(status);
    setShowRatingPicker(true);
  };

  const handleConfirmWithRating = async () => {
    if (!currentSubmission || !pendingAction) return;

    setReviewing(true);
    try {
      await axios.post(`${API}/head/review`, {
        submissionId: currentSubmission.id,
        status: pendingAction,
        rating: selectedRating,
        comments: null,
      });

      const actionText = pendingAction === 'approved' ? 'Approved' : 'Rejected';
      toast.success(`${actionText} with ${selectedRating} stars!`, {
        duration: 1500,
        icon: pendingAction === 'approved' ? '✅' : '❌'
      });

      setReviewedCount(prev => prev + 1);
      setShowRatingPicker(false);
      setPendingAction(null);
      setSelectedRating(5);

      // Move to next or close if done
      if (currentIndex < totalPending - 1) {
        setCurrentIndex(prev => prev + 1);
      } else {
        // All done
        toast.success(`Quick Review complete! Reviewed ${reviewedCount + 1} submissions.`, {
          duration: 3000
        });
        onReviewComplete();
        onClose();
      }
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to submit review');
    } finally {
      setReviewing(false);
    }
  };

  const handleSkip = () => {
    if (currentIndex < totalPending - 1) {
      setCurrentIndex(prev => prev + 1);
      toast.info('Skipped', { duration: 1000 });
    } else {
      toast.info('No more submissions to review');
    }
  };

  const handlePrevious = () => {
    if (currentIndex > 0) {
      setCurrentIndex(prev => prev - 1);
    }
  };

  const handleNext = () => {
    if (currentIndex < totalPending - 1) {
      setCurrentIndex(prev => prev + 1);
    }
  };

  if (!isOpen) return null;

  if (totalPending === 0) {
    return (
      <Dialog open={isOpen} onOpenChange={onClose}>
        <DialogContent className="max-w-md" data-testid="quick-review-empty-dialog">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Zap className="w-5 h-5 text-yellow-500" />
              Quick Review
            </DialogTitle>
          </DialogHeader>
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
            <DialogTitle className="flex items-center gap-2 text-base sm:text-lg">
              <Zap className="w-5 h-5 text-yellow-500" />
              Quick Review
            </DialogTitle>
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <span>{currentIndex + 1} of {totalPending}</span>
              <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">
                {reviewedCount} reviewed
              </span>
            </div>
          </div>
          <DialogDescription className="text-xs sm:text-sm hidden sm:block">
            Press A to approve, R to reject, S to skip • Arrow keys to navigate
          </DialogDescription>
        </DialogHeader>

        {/* Progress Bar */}
        <div className="mb-4">
          <Progress value={progress} className="h-2" />
          <p className="text-xs text-muted-foreground mt-1 text-right">
            {reviewedCount}/{totalPending} reviewed ({Math.round(progress)}%)
          </p>
        </div>

        {/* Rating Picker Overlay */}
        {showRatingPicker && (
          <div className="absolute inset-0 bg-black/50 z-50 flex items-center justify-center rounded-lg">
            <Card className="w-80 shadow-xl" data-testid="rating-picker-card">
              <CardHeader className="pb-2">
                <CardTitle className="text-lg flex items-center gap-2">
                  <Star className="w-5 h-5 text-yellow-500" />
                  Select Rating
                </CardTitle>
                <CardDescription>
                  {pendingAction === 'approved' ? 'Approve' : 'Reject'} with rating:
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex justify-center gap-2">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <button
                      key={star}
                      onClick={() => setSelectedRating(star)}
                      className="text-4xl focus:outline-none transition-transform hover:scale-110"
                      data-testid={`quick-rating-star-${star}`}
                    >
                      <span className={star <= selectedRating ? 'text-yellow-500' : 'text-gray-300'}>
                        ★
                      </span>
                    </button>
                  ))}
                </div>
                <div className="flex gap-2">
                  <Button 
                    variant="outline" 
                    onClick={() => {
                      setShowRatingPicker(false);
                      setPendingAction(null);
                    }}
                    className="flex-1"
                  >
                    Cancel
                  </Button>
                  <Button 
                    onClick={handleConfirmWithRating}
                    disabled={reviewing}
                    className={`flex-1 ${pendingAction === 'approved' ? 'bg-green-600 hover:bg-green-700' : 'bg-red-600 hover:bg-red-700'}`}
                    data-testid="confirm-quick-review-button"
                  >
                    {reviewing ? 'Saving...' : 'Confirm'}
                  </Button>
                </div>
              </CardContent>
            </Card>
          </div>
        )}

        {/* Main Content */}
        <div className="space-y-4 overflow-y-auto max-h-[50vh]">
          {/* Submission Info */}
          <Card className="border-2">
            <CardHeader className="pb-2">
              <div className="flex items-start justify-between">
                <div>
                  <CardTitle className="text-lg">{currentSubmission?.taskTitle}</CardTitle>
                  <CardDescription className="flex items-center gap-2 mt-1">
                    <span>{currentSubmission?.storeName}</span>
                    <span>•</span>
                    <span>{currentSubmission?.storeManagerName}</span>
                  </CardDescription>
                </div>
                <div className="flex items-center gap-1 text-xs text-muted-foreground bg-yellow-100 text-yellow-700 px-2 py-1 rounded-full">
                  <Clock className="w-3 h-3" />
                  {currentSubmission?.submittedAt && format(new Date(currentSubmission.submittedAt), 'MMM d, h:mm a')}
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground mb-4">
                {currentSubmission?.taskDescription}
              </p>

              {/* Images */}
              {currentImages.length > 0 ? (
                <div className="grid grid-cols-3 gap-3">
                  {currentImages.map((img, idx) => (
                    <div 
                      key={`review-${idx}`} 
                      className="aspect-square rounded-lg overflow-hidden border bg-gray-100 cursor-pointer hover:ring-2 hover:ring-primary transition-all"
                      onClick={() => window.open(img, '_blank')}
                    >
                      <img 
                        src={img} 
                        alt={`Submission ${idx + 1}`} 
                        className="w-full h-full object-cover"
                      />
                    </div>
                  ))}
                </div>
              ) : (
                <div className="flex items-center justify-center p-8 bg-gray-50 rounded-lg">
                  <div className="text-center text-muted-foreground">
                    <ImageIcon className="w-8 h-8 mx-auto mb-2 opacity-50" />
                    <p className="text-sm">No images submitted</p>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Action Buttons */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between pt-4 border-t gap-3">
          {/* Navigation - Hidden on very small screens, shown on larger */}
          <div className="hidden sm:flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={handlePrevious}
              disabled={currentIndex === 0}
              data-testid="quick-review-prev"
            >
              <ChevronLeft className="w-4 h-4" />
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={handleNext}
              disabled={currentIndex === totalPending - 1}
              data-testid="quick-review-next"
            >
              <ChevronRight className="w-4 h-4" />
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleSkip}
              className="text-muted-foreground"
              data-testid="quick-review-skip"
            >
              <SkipForward className="w-4 h-4 mr-1" />
              Skip
            </Button>
          </div>

          {/* Quick Action Buttons - Full width on mobile */}
          <div className="flex items-center gap-2 sm:gap-3 w-full sm:w-auto">
            <Button
              variant="outline"
              size="lg"
              onClick={() => handleQuickAction('rejected')}
              disabled={reviewing}
              className="border-red-300 text-red-600 hover:bg-red-50 hover:border-red-400 flex-1 sm:flex-none sm:min-w-[120px]"
              data-testid="quick-reject-button"
            >
              <XCircle className="w-5 h-5 sm:mr-2" />
              <span className="hidden sm:inline">Reject (R)</span>
              <span className="sm:hidden">Reject</span>
            </Button>
            <Button
              size="lg"
              onClick={() => handleQuickAction('approved')}
              disabled={reviewing}
              className="bg-green-600 hover:bg-green-700 text-white flex-1 sm:flex-none sm:min-w-[120px]"
              data-testid="quick-approve-button"
            >
              <CheckCircle className="w-5 h-5 sm:mr-2" />
              <span className="hidden sm:inline">Approve (A)</span>
              <span className="sm:hidden">Approve</span>
            </Button>
          </div>

          {/* Mobile Navigation Row */}
          <div className="flex sm:hidden items-center justify-center gap-4 pt-2 border-t">
            <Button
              variant="ghost"
              size="sm"
              onClick={handlePrevious}
              disabled={currentIndex === 0}
              data-testid="quick-review-prev-mobile"
            >
              <ChevronLeft className="w-4 h-4 mr-1" />
              Prev
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleSkip}
              className="text-muted-foreground"
              data-testid="quick-review-skip-mobile"
            >
              Skip
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleNext}
              disabled={currentIndex === totalPending - 1}
              data-testid="quick-review-next-mobile"
            >
              Next
              <ChevronRight className="w-4 h-4 ml-1" />
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default QuickReview;
