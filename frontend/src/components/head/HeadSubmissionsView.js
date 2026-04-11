import { useState } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { CheckCircle, Clock, Star, Zap } from 'lucide-react';
import { format } from 'date-fns';
import Pagination from '@/components/ui/pagination-custom';
import NewsflashBanner from '@/components/shared/NewsflashBanner';
import PromoterRequests from '@/components/head/PromoterRequests';

const ITEMS_PER_PAGE = 10;

const HeadSubmissionsView = ({
  submissions,
  analytics,
  period,
  onFetchAnalytics,
  onQuickReviewOpen,
  onSubmissionClick,
}) => {
  const [currentPage, setCurrentPage] = useState(1);
  const [searchTerm, setSearchTerm] = useState('');

  const filterSubmissions = (subs) => subs.filter(s =>
    s.taskTitle.toLowerCase().includes(searchTerm.toLowerCase()) ||
    s.storeName.toLowerCase().includes(searchTerm.toLowerCase()) ||
    s.storeManagerName.toLowerCase().includes(searchTerm.toLowerCase())
  );

  const pendingSubmissions = submissions.filter((s) => s.status === 'pending');
  const reviewedSubmissions = submissions.filter((s) => s.status !== 'pending');

  const filteredPending = filterSubmissions(pendingSubmissions);
  const filteredReviewed = filterSubmissions(reviewedSubmissions);

  const totalPendingPages = Math.ceil(filteredPending.length / ITEMS_PER_PAGE);
  const totalReviewedPages = Math.ceil(filteredReviewed.length / ITEMS_PER_PAGE);

  const paginatedPending = filteredPending.slice((currentPage - 1) * ITEMS_PER_PAGE, currentPage * ITEMS_PER_PAGE);
  const paginatedReviewed = filteredReviewed.slice((currentPage - 1) * ITEMS_PER_PAGE, currentPage * ITEMS_PER_PAGE);

  return (
    <>
      <div className="mb-6"><NewsflashBanner /></div>
      <div className="mb-6"><PromoterRequests /></div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
        <Card data-testid="analytics-total-card">
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase tracking-wider">Total Submissions</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold text-primary">{analytics?.total || 0}</div>
          </CardContent>
        </Card>
        <Card data-testid="analytics-approved-card">
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase tracking-wider flex items-center">
              <CheckCircle className="w-3 h-3 mr-1 text-green-600" />Approved
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold text-green-600">{analytics?.approved || 0}</div>
          </CardContent>
        </Card>
        <Card data-testid="analytics-pending-card">
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase tracking-wider flex items-center">
              <Clock className="w-3 h-3 mr-1 text-yellow-600" />Pending
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold text-yellow-600">{analytics?.pending || 0}</div>
          </CardContent>
        </Card>
        <Card data-testid="analytics-rating-card">
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase tracking-wider flex items-center">
              <Star className="w-3 h-3 mr-1 text-yellow-500" />Avg Rating
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold text-primary">{analytics?.averageRating || 0}</div>
          </CardContent>
        </Card>
      </div>

      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 mb-6">
        <h2 className="text-xl sm:text-2xl font-semibold">Submissions</h2>
        <div className="flex flex-wrap gap-2 items-center w-full sm:w-auto">
          {filteredPending.length > 0 && (
            <Button
              onClick={onQuickReviewOpen}
              className="bg-gradient-to-r from-yellow-500 to-orange-500 hover:from-yellow-600 hover:to-orange-600 text-white shadow-lg flex-1 sm:flex-none"
              data-testid="quick-review-button"
            >
              <Zap className="w-4 h-4 mr-2" />Quick Review ({filteredPending.length})
            </Button>
          )}
          <div className="flex gap-2">
            <Button variant={period === 'daily' ? 'default' : 'outline'} size="sm" onClick={() => onFetchAnalytics('daily')} data-testid="period-daily-button">Daily</Button>
            <Button variant={period === 'monthly' ? 'default' : 'outline'} size="sm" onClick={() => onFetchAnalytics('monthly')} data-testid="period-monthly-button">Monthly</Button>
          </div>
        </div>
      </div>

      <div className="mb-4 hidden md:block">
        <Input
          placeholder="Search by task, store or manager..."
          value={searchTerm}
          onChange={(e) => { setSearchTerm(e.target.value); setCurrentPage(1); }}
          className="max-w-sm"
          data-testid="search-submissions-input"
        />
      </div>

      <Tabs defaultValue="pending" className="w-full" onValueChange={() => setCurrentPage(1)}>
        <TabsList>
          <TabsTrigger value="pending" data-testid="tab-pending">Pending ({filteredPending.length})</TabsTrigger>
          <TabsTrigger value="reviewed" data-testid="tab-reviewed">Reviewed ({filteredReviewed.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="pending" className="mt-6">
          {filteredPending.length > 0 && (
            <div className="block md:hidden mb-6">
              <Card className="bg-gradient-to-br from-yellow-50 to-orange-50 border-orange-200">
                <CardContent className="pt-6">
                  <div className="text-center space-y-4">
                    <div className="w-16 h-16 mx-auto bg-gradient-to-r from-yellow-500 to-orange-500 rounded-full flex items-center justify-center">
                      <Zap className="w-8 h-8 text-white" />
                    </div>
                    <div>
                      <h3 className="text-lg font-semibold text-gray-900">
                        {filteredPending.length} Pending Review{filteredPending.length > 1 ? 's' : ''}
                      </h3>
                      <p className="text-sm text-muted-foreground mt-1">Use Quick Review for faster mobile experience</p>
                    </div>
                    <Button
                      onClick={onQuickReviewOpen}
                      className="w-full bg-gradient-to-r from-yellow-500 to-orange-500 hover:from-yellow-600 hover:to-orange-600 text-white shadow-lg"
                      size="lg"
                      data-testid="mobile-quick-review-cta"
                    >
                      <Zap className="w-5 h-5 mr-2" />Start Quick Review
                    </Button>
                  </div>
                </CardContent>
              </Card>
            </div>
          )}

          {filteredPending.length === 0 && (
            <div className="block md:hidden text-center py-8">
              <CheckCircle className="w-16 h-16 mx-auto text-green-500 mb-4" />
              <h3 className="text-lg font-semibold">All Caught Up!</h3>
              <p className="text-sm text-muted-foreground">No pending reviews</p>
            </div>
          )}

          <div className="hidden md:grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {paginatedPending.map((submission) => (
              <Card
                key={submission.id}
                className="card-hover cursor-pointer"
                onClick={() => onSubmissionClick(submission)}
                data-testid={`pending-submission-${submission.id}`}
              >
                <CardHeader>
                  <CardTitle className="text-base">{submission.taskTitle}</CardTitle>
                  <CardDescription className="text-xs">
                    {submission.storeName} &bull; {submission.storeManagerName}
                  </CardDescription>
                  <CardDescription className="text-xs">
                    {format(new Date(submission.submittedAt), 'MMM d, yyyy - h:mm a')}
                  </CardDescription>
                </CardHeader>
                {submission.images && submission.images.length > 0 && (
                  <CardContent>
                    <div className="grid grid-cols-3 gap-2">
                      {(submission.images || []).slice(0, 3).map((img, idx) => (
                        <div key={`sub-${submission.id}-${idx}`} className="image-preview aspect-square">
                          <img src={img} alt={`Submission ${idx + 1}`} />
                        </div>
                      ))}
                    </div>
                  </CardContent>
                )}
              </Card>
            ))}
          </div>
          <div className="hidden md:block">
            <Pagination
              currentPage={currentPage}
              totalPages={totalPendingPages}
              totalItems={filteredPending.length}
              itemsPerPage={ITEMS_PER_PAGE}
              onPageChange={setCurrentPage}
            />
          </div>
        </TabsContent>

        <TabsContent value="reviewed" className="mt-6">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {paginatedReviewed.map((submission) => (
              <Card key={submission.id} className="card-hover" data-testid={`reviewed-submission-${submission.id}`}>
                <CardHeader>
                  <div className="flex items-start justify-between">
                    <div>
                      <CardTitle className="text-base">{submission.taskTitle}</CardTitle>
                      <CardDescription className="text-xs">
                        {submission.storeName} &bull; {submission.storeManagerName}
                      </CardDescription>
                    </div>
                    <span className={`status-badge status-${submission.status}`}>
                      {submission.status}
                    </span>
                  </div>
                </CardHeader>
                <CardContent>
                  <div className="space-y-2">
                    <div className="flex items-center space-x-1">
                      {[1, 2, 3, 4, 5].map((star) => (
                        <span
                          key={star}
                          className={`text-sm ${star <= submission.rating ? 'text-yellow-500' : 'text-gray-300'}`}
                        >
                          &#9733;
                        </span>
                      ))}
                    </div>
                    <p className="text-xs text-muted-foreground">{submission.comments}</p>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
          <Pagination
            currentPage={currentPage}
            totalPages={totalReviewedPages}
            totalItems={filteredReviewed.length}
            itemsPerPage={ITEMS_PER_PAGE}
            onPageChange={setCurrentPage}
          />
        </TabsContent>
      </Tabs>
    </>
  );
};

export default HeadSubmissionsView;
