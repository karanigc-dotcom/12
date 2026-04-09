import { useState, useEffect } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { toast } from 'sonner';
import { LogOut, CheckCircle, XCircle, Clock, Star, List, BarChart3, Smartphone, Zap, AlertTriangle, MapPin, UserCheck, Bot } from 'lucide-react';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Input } from '@/components/ui/input';
import { format } from 'date-fns';
import DetailedAnalytics from '@/components/head/DetailedAnalytics';
import HeadMobileAudit from '@/components/head/HeadMobileAudit';
import QuickReview from '@/components/head/QuickReview';
import FailedAuditResolutions from '@/components/head/FailedAuditResolutions';
import StoreVisitFlow from '@/components/head/StoreVisitFlow';
import PromoterRequests from '@/components/head/PromoterRequests';
import HeadPromoterMaster from '@/components/head/HeadPromoterMaster';
import PromoterAuditLog from '@/components/admin/PromoterAuditLog';
import AIAssistant from '@/components/admin/AIAssistant';
import NewsflashBanner from '@/components/shared/NewsflashBanner';
import Pagination from '@/components/ui/pagination-custom';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;
const ITEMS_PER_PAGE = 10;

const HeadDashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [submissions, setSubmissions] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [period, setPeriod] = useState('daily');
  const [selectedSubmission, setSelectedSubmission] = useState(null);
  const [reviewStatus, setReviewStatus] = useState('approved');
  const [rating, setRating] = useState(5);
  const [comments, setComments] = useState('');
  const [reviewing, setReviewing] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [quickReviewOpen, setQuickReviewOpen] = useState(false);
  const [storeVisitMode, setStoreVisitMode] = useState(false);

  useEffect(() => {
    if (location.pathname === '/head' || location.pathname === '/head/submissions') {
      fetchSubmissions();
      fetchAnalytics('daily');
    }
  }, [location]);

  const navItems = [
    { path: '/head', label: 'Submissions', icon: List },
    { path: '/head/mobile-audit', label: 'Mobile Audit', icon: Smartphone },
    { path: '/head/failed-audits', label: 'Failed Audits', icon: AlertTriangle },
    { path: '/head/promoters', label: 'Promoters', icon: UserCheck },
    { path: '/head/promoter-log', label: 'Promoter Log', icon: UserCheck },
    { path: '/head/ai-assistant', label: 'AI Assistant', icon: Bot },
    { path: '/head/analytics', label: 'Analytics', icon: BarChart3 },
  ];

  const fetchSubmissions = async () => {
    try {
      const response = await axios.get(`${API}/head/submissions`);
      setSubmissions(response.data);
    } catch (error) {
      console.error('Failed to fetch submissions:', error);
    }
  };

  const fetchAnalytics = async (selectedPeriod) => {
    try {
      const response = await axios.get(`${API}/head/analytics?period=${selectedPeriod}`);
      setAnalytics(response.data);
      setPeriod(selectedPeriod);
    } catch (error) {
      console.error('Failed to fetch analytics:', error);
    }
  };

  const handleReview = async () => {
    setReviewing(true);
    try {
      await axios.post(`${API}/head/review`, {
        submissionId: selectedSubmission.id,
        status: reviewStatus,
        rating,
        comments,
      });
      toast.success('Review submitted successfully');
      setSelectedSubmission(null);
      setComments('');
      setRating(5);
      setReviewStatus('approved');
      fetchSubmissions();
      fetchAnalytics(period);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to submit review');
    } finally {
      setReviewing(false);
    }
  };

  const handleLogout = () => {
    logout();
    toast.success('Logged out successfully');
  };

  // Filter and paginate submissions
  const filterSubmissions = (subs) => {
    return subs.filter(s => 
      s.taskTitle.toLowerCase().includes(searchTerm.toLowerCase()) ||
      s.storeName.toLowerCase().includes(searchTerm.toLowerCase()) ||
      s.storeManagerName.toLowerCase().includes(searchTerm.toLowerCase())
    );
  };

  const pendingSubmissions = submissions.filter((s) => s.status === 'pending');
  const reviewedSubmissions = submissions.filter((s) => s.status !== 'pending');
  
  const filteredPending = filterSubmissions(pendingSubmissions);
  const filteredReviewed = filterSubmissions(reviewedSubmissions);
  
  const totalPendingPages = Math.ceil(filteredPending.length / ITEMS_PER_PAGE);
  const totalReviewedPages = Math.ceil(filteredReviewed.length / ITEMS_PER_PAGE);
  
  const paginatedPending = filteredPending.slice(
    (currentPage - 1) * ITEMS_PER_PAGE,
    currentPage * ITEMS_PER_PAGE
  );
  const paginatedReviewed = filteredReviewed.slice(
    (currentPage - 1) * ITEMS_PER_PAGE,
    currentPage * ITEMS_PER_PAGE
  );

  const SubmissionsView = () => (
    <>
      {/* Promoter Requests */}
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
              <CheckCircle className="w-3 h-3 mr-1 text-green-600" />
              Approved
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold text-green-600">{analytics?.approved || 0}</div>
          </CardContent>
        </Card>
        <Card data-testid="analytics-pending-card">
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase tracking-wider flex items-center">
              <Clock className="w-3 h-3 mr-1 text-yellow-600" />
              Pending
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold text-yellow-600">{analytics?.pending || 0}</div>
          </CardContent>
        </Card>
        <Card data-testid="analytics-rating-card">
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase tracking-wider flex items-center">
              <Star className="w-3 h-3 mr-1 text-yellow-500" />
              Avg Rating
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
          {/* Quick Review Button */}
          {filteredPending.length > 0 && (
            <Button
              onClick={() => setQuickReviewOpen(true)}
              className="bg-gradient-to-r from-yellow-500 to-orange-500 hover:from-yellow-600 hover:to-orange-600 text-white shadow-lg flex-1 sm:flex-none"
              data-testid="quick-review-button"
            >
              <Zap className="w-4 h-4 mr-2" />
              Quick Review ({filteredPending.length})
            </Button>
          )}
          <div className="flex gap-2">
            <Button
              variant={period === 'daily' ? 'default' : 'outline'}
              size="sm"
              onClick={() => fetchAnalytics('daily')}
              data-testid="period-daily-button"
            >
              Daily
            </Button>
            <Button
              variant={period === 'monthly' ? 'default' : 'outline'}
              size="sm"
              onClick={() => fetchAnalytics('monthly')}
              data-testid="period-monthly-button"
            >
              Monthly
            </Button>
          </div>
        </div>
      </div>

      {/* Search - Hidden on mobile for Quick Review focused experience */}
      <div className="mb-4 hidden md:block">
        <Input
          placeholder="Search by task, store or manager..."
          value={searchTerm}
          onChange={(e) => {
            setSearchTerm(e.target.value);
            setCurrentPage(1);
          }}
          className="max-w-sm"
          data-testid="search-submissions-input"
        />
      </div>

      <Tabs defaultValue="pending" className="w-full" onValueChange={() => setCurrentPage(1)}>
        <TabsList>
          <TabsTrigger value="pending" data-testid="tab-pending">
            Pending ({filteredPending.length})
          </TabsTrigger>
          <TabsTrigger value="reviewed" data-testid="tab-reviewed">
            Reviewed ({filteredReviewed.length})
          </TabsTrigger>
        </TabsList>

        <TabsContent value="pending" className="mt-6">
          {/* Mobile Quick Review Only View - Visible ONLY on screens below 768px */}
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
                      <p className="text-sm text-muted-foreground mt-1">
                        Use Quick Review for faster mobile experience
                      </p>
                    </div>
                    <Button
                      onClick={() => setQuickReviewOpen(true)}
                      className="w-full bg-gradient-to-r from-yellow-500 to-orange-500 hover:from-yellow-600 hover:to-orange-600 text-white shadow-lg"
                      size="lg"
                      data-testid="mobile-quick-review-cta"
                    >
                      <Zap className="w-5 h-5 mr-2" />
                      Start Quick Review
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

          {/* Desktop Grid View - Visible ONLY on screens 768px and above */}
          <div className="hidden md:grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {paginatedPending.map((submission) => (
              <Card
                key={submission.id}
                className="card-hover cursor-pointer"
                onClick={async () => {
                  try {
                    const r = await axios.get(`${API}/head/submission/${submission.id}`);
                    setSelectedSubmission(r.data);
                  } catch {
                    setSelectedSubmission(submission);
                  }
                }}
                data-testid={`pending-submission-${submission.id}`}
              >
                <CardHeader>
                  <CardTitle className="text-base">{submission.taskTitle}</CardTitle>
                  <CardDescription className="text-xs">
                    {submission.storeName} • {submission.storeManagerName}
                  </CardDescription>
                  <CardDescription className="text-xs">
                    {format(new Date(submission.submittedAt), 'MMM d, yyyy - h:mm a')}
                  </CardDescription>
                </CardHeader>
                {submission.images && submission.images.length > 0 && (
                  <CardContent>
                    <div className="grid grid-cols-3 gap-2">
                      {(submission.images || []).slice(0, 3).map((img, idx) => (
                        <div key={idx} className="image-preview aspect-square">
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
                        {submission.storeName} • {submission.storeManagerName}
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
                          className={`text-sm ${
                            star <= submission.rating ? 'text-yellow-500' : 'text-gray-300'
                          }`}
                        >
                          ★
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

  return (
    <div className="min-h-screen bg-surface">
      <nav className="bg-white border-b border-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <div className="flex items-center space-x-8">
              <div>
                <h1 className="text-lg sm:text-2xl font-bold text-primary">VALUE PLUS</h1>
                <p className="text-xs text-muted-foreground">{user?.email}</p>
              </div>
              {/* Desktop Navigation */}
              <div className="hidden md:flex space-x-1">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname === item.path;
                  return (
                    <Link key={item.path} to={item.path}>
                      <Button
                        variant={isActive ? 'secondary' : 'ghost'}
                        className="flex items-center space-x-2"
                        data-testid={`nav-${item.label.toLowerCase()}`}
                      >
                        <Icon className="w-4 h-4" />
                        <span>{item.label}</span>
                      </Button>
                    </Link>
                  );
                })}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Button onClick={() => setStoreVisitMode(true)} className="btn-primary" size="sm" data-testid="store-visit-btn">
                <MapPin className="w-4 h-4 sm:mr-2" />
                <span className="hidden sm:inline">Store Visit</span>
              </Button>
              <Button variant="outline" size="sm" onClick={handleLogout} data-testid="logout-button">
                <LogOut className="w-4 h-4 sm:mr-2" />
                <span className="hidden sm:inline">Logout</span>
              </Button>
            </div>
          </div>
        </div>
        
        {/* Mobile Navigation Bar */}
        <div className="md:hidden border-t border-border">
          <div className="flex justify-around py-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path;
              return (
                <Link key={item.path} to={item.path} className="flex-1">
                  <button
                    className={`w-full flex flex-col items-center py-2 px-1 rounded-lg transition-colors ${
                      isActive 
                        ? 'bg-primary/10 text-primary' 
                        : 'text-muted-foreground hover:bg-gray-100'
                    }`}
                    data-testid={`nav-mobile-${item.label.toLowerCase()}`}
                  >
                    <Icon className="w-5 h-5" />
                    <span className="text-xs mt-1 font-medium">{item.label}</span>
                  </button>
                </Link>
              );
            })}
          </div>
        </div>
      </nav>

      {storeVisitMode ? (
        <main className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <StoreVisitFlow onClose={() => setStoreVisitMode(false)} />
        </main>
      ) : (
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <Routes>
          <Route path="/" element={<SubmissionsView />} />
          <Route path="/submissions" element={<SubmissionsView />} />
          <Route path="/mobile-audit" element={<HeadMobileAudit />} />
          <Route path="/failed-audits" element={<FailedAuditResolutions />} />
          <Route path="/promoters" element={<HeadPromoterMaster />} />
          <Route path="/promoter-log" element={<PromoterAuditLog apiPrefix="/api/head" />} />
          <Route path="/ai-assistant" element={<AIAssistant />} />
          <Route path="/analytics" element={<DetailedAnalytics />} />
        </Routes>
      </main>
      )}

      <Dialog open={!!selectedSubmission} onOpenChange={() => setSelectedSubmission(null)}>
        <DialogContent className="max-w-2xl" data-testid="review-dialog">
          <DialogHeader>
            <DialogTitle>{selectedSubmission?.taskTitle}</DialogTitle>
            <DialogDescription>
              {selectedSubmission?.storeName} • {selectedSubmission?.storeManagerName}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div>
              <Label className="text-sm font-medium">Task Description</Label>
              <p className="text-sm text-muted-foreground mt-1">
                {selectedSubmission?.taskDescription}
              </p>
            </div>

            {selectedSubmission?.images && selectedSubmission.images.length > 0 && (
              <div>
                <Label className="text-sm font-medium">Submitted Images</Label>
                <div className="grid grid-cols-3 gap-3 mt-2">
                  {selectedSubmission.images.map((img, idx) => (
                    <div key={idx} className="image-preview aspect-square">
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
                        ★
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
                onClick={() => setSelectedSubmission(null)}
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

      {/* Quick Review Mode */}
      <QuickReview
        isOpen={quickReviewOpen}
        onClose={() => setQuickReviewOpen(false)}
        submissions={submissions}
        onReviewComplete={() => {
          fetchSubmissions();
          fetchAnalytics(period);
        }}
      />

      {/* Mobile Floating Action Button for Quick Review */}
      {pendingSubmissions.length > 0 && !quickReviewOpen && (
        <button
          onClick={() => setQuickReviewOpen(true)}
          className="fixed bottom-20 right-4 md:hidden z-50 flex items-center gap-2 px-4 py-3 bg-gradient-to-r from-yellow-500 to-orange-500 text-white rounded-full shadow-lg hover:shadow-xl transition-all active:scale-95"
          data-testid="quick-review-fab"
        >
          <Zap className="w-5 h-5" />
          <span className="font-semibold">{pendingSubmissions.length}</span>
        </button>
      )}
    </div>
  );
};

export default HeadDashboard;
