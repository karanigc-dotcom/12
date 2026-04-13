import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Star, CheckCircle, XCircle, ChevronLeft, ChevronRight, SkipForward } from 'lucide-react';

export const RatingPickerOverlay = ({ pendingAction, selectedRating, setSelectedRating, onConfirm, onCancel, reviewing }) => (
  <div className="absolute inset-0 bg-black/50 z-50 flex items-center justify-center rounded-lg">
    <Card className="w-80 shadow-xl" data-testid="rating-picker-card">
      <CardHeader className="pb-2">
        <CardTitle className="text-lg flex items-center gap-2">
          <Star className="w-5 h-5 text-yellow-500" />Select Rating
        </CardTitle>
        <CardDescription>{pendingAction === 'approved' ? 'Approve' : 'Reject'} with rating:</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex justify-center gap-2">
          {[1, 2, 3, 4, 5].map((star) => (
            <button key={star} onClick={() => setSelectedRating(star)}
              className="text-4xl focus:outline-none transition-transform hover:scale-110"
              data-testid={`quick-rating-star-${star}`}>
              <span className={star <= selectedRating ? 'text-yellow-500' : 'text-gray-300'}>★</span>
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={onCancel} className="flex-1">Cancel</Button>
          <Button onClick={onConfirm} disabled={reviewing}
            className={`flex-1 ${pendingAction === 'approved' ? 'bg-green-600 hover:bg-green-700' : 'bg-red-600 hover:bg-red-700'}`}
            data-testid="confirm-quick-review-button">
            {reviewing ? 'Saving...' : 'Confirm'}
          </Button>
        </div>
      </CardContent>
    </Card>
  </div>
);

export const ReviewActionBar = ({ currentIndex, totalPending, reviewing, onPrevious, onNext, onSkip, onApprove, onReject }) => (
  <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between pt-4 border-t gap-3">
    {/* Desktop Navigation */}
    <div className="hidden sm:flex items-center gap-2">
      <Button variant="outline" size="sm" onClick={onPrevious} disabled={currentIndex === 0} data-testid="quick-review-prev">
        <ChevronLeft className="w-4 h-4" />
      </Button>
      <Button variant="outline" size="sm" onClick={onNext} disabled={currentIndex === totalPending - 1} data-testid="quick-review-next">
        <ChevronRight className="w-4 h-4" />
      </Button>
      <Button variant="ghost" size="sm" onClick={onSkip} className="text-muted-foreground" data-testid="quick-review-skip">
        <SkipForward className="w-4 h-4 mr-1" />Skip
      </Button>
    </div>

    {/* Action Buttons */}
    <div className="flex items-center gap-2 sm:gap-3 w-full sm:w-auto">
      <Button variant="outline" size="lg" onClick={onReject} disabled={reviewing}
        className="border-red-300 text-red-600 hover:bg-red-50 hover:border-red-400 flex-1 sm:flex-none sm:min-w-[120px]"
        data-testid="quick-reject-button">
        <XCircle className="w-5 h-5 sm:mr-2" />
        <span className="hidden sm:inline">Reject (R)</span><span className="sm:hidden">Reject</span>
      </Button>
      <Button size="lg" onClick={onApprove} disabled={reviewing}
        className="bg-green-600 hover:bg-green-700 text-white flex-1 sm:flex-none sm:min-w-[120px]"
        data-testid="quick-approve-button">
        <CheckCircle className="w-5 h-5 sm:mr-2" />
        <span className="hidden sm:inline">Approve (A)</span><span className="sm:hidden">Approve</span>
      </Button>
    </div>

    {/* Mobile Navigation */}
    <div className="flex sm:hidden items-center justify-center gap-4 pt-2 border-t">
      <Button variant="ghost" size="sm" onClick={onPrevious} disabled={currentIndex === 0} data-testid="quick-review-prev-mobile">
        <ChevronLeft className="w-4 h-4 mr-1" />Prev
      </Button>
      <Button variant="ghost" size="sm" onClick={onSkip} className="text-muted-foreground" data-testid="quick-review-skip-mobile">Skip</Button>
      <Button variant="ghost" size="sm" onClick={onNext} disabled={currentIndex === totalPending - 1} data-testid="quick-review-next-mobile">
        Next<ChevronRight className="w-4 h-4 ml-1" />
      </Button>
    </div>
  </div>
);
