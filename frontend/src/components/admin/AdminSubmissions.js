import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { toast } from 'sonner';
import { format } from 'date-fns';
import { Image as ImageIcon, Filter, ZoomIn } from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const AdminSubmissions = ({ apiPrefix }) => {
  const base = apiPrefix ? `${BACKEND_URL}${apiPrefix}` : `${API}/admin`;
  const [submissions, setSubmissions] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [selectedSubmission, setSelectedSubmission] = useState(null);
  const [selectedImage, setSelectedImage] = useState(null);
  const [filters, setFilters] = useState({
    status: 'all',
    storeId: 'all',
    dateFrom: '',
    dateTo: ''
  });
  const [stores, setStores] = useState([]);

  useEffect(() => {
    fetchStores();
  }, []);

  // Fetch submissions whenever filters change
  useEffect(() => {
    fetchSubmissions();
  }, [filters.status, filters.storeId, filters.dateFrom, filters.dateTo]);

  const fetchStores = async () => {
    try {
      const response = await axios.get(`${base}/stores`);
      setStores(response.data);
    } catch (error) {
      console.error('Failed to fetch stores:', error);
    }
  };

  const fetchSubmissions = async () => {
    try {
      const params = new URLSearchParams();
      params.append('page_size', '500');
      if (filters.dateFrom) params.append('date_from', filters.dateFrom);
      if (filters.dateTo) params.append('date_to', filters.dateTo);
      if (filters.status !== 'all') params.append('status', filters.status);
      if (filters.storeId !== 'all') params.append('store_id', filters.storeId);

      const response = await axios.get(`${base}/all-submissions?${params.toString()}`);
      const data = response.data;
      // Handle both old (array) and new (object) response formats
      if (Array.isArray(data)) {
        setSubmissions(data);
        setTotalCount(data.length);
      } else {
        setSubmissions(data.submissions || []);
        setTotalCount(data.total || 0);
      }
    } catch (error) {
      console.error('Failed to fetch submissions:', error);
      toast.error('Failed to load submissions');
    }
  };

  const applyFilters = () => {
    toast.success('Filters applied');
  };

  const resetFilters = () => {
    setFilters({ status: 'all', storeId: 'all', dateFrom: '', dateTo: '' });
    toast.success('Filters reset');
  };

  const filteredSubmissions = submissions.filter(sub => {
    if (filters.status !== 'all' && sub.status !== filters.status) return false;
    if (filters.storeId !== 'all' && sub.storeId !== filters.storeId) return false;
    if (filters.dateFrom && sub.date < filters.dateFrom) return false;
    if (filters.dateTo && sub.date > filters.dateTo) return false;
    return true;
  });

  const pendingSubmissions = filteredSubmissions.filter(s => s.status === 'pending');
  const reviewedSubmissions = filteredSubmissions.filter(s => s.status !== 'pending');
  const submissionsWithPhotos = filteredSubmissions.filter(s => s.images && s.images.length > 0);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">All Submissions</h2>
        <p className="text-sm text-muted-foreground mt-1">
          View all task submissions with photos from all stores
        </p>
      </div>

      {/* Filters */}
      <Card data-testid="admin-submissions-filters">
        <CardHeader>
          <CardTitle className="text-base flex items-center">
            <Filter className="w-4 h-4 mr-2" />
            Filter Submissions
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
            <div>
              <Label className="text-sm">Status</Label>
              <Select value={filters.status} onValueChange={(value) => setFilters({ ...filters, status: value })}>
                <SelectTrigger className="mt-1" data-testid="filter-status">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Status</SelectItem>
                  <SelectItem value="pending">Pending</SelectItem>
                  <SelectItem value="approved">Approved</SelectItem>
                  <SelectItem value="rejected">Rejected</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label className="text-sm">Store</Label>
              <Select value={filters.storeId} onValueChange={(value) => setFilters({ ...filters, storeId: value })}>
                <SelectTrigger className="mt-1" data-testid="filter-store">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Stores</SelectItem>
                  {stores.map((store) => (
                    <SelectItem key={store.id} value={store.storeId}>
                      {store.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label className="text-sm">Date From</Label>
              <Input
                type="date"
                value={filters.dateFrom}
                onChange={(e) => setFilters({ ...filters, dateFrom: e.target.value })}
                className="mt-1"
                data-testid="filter-date-from"
              />
            </div>
            <div>
              <Label className="text-sm">Date To</Label>
              <Input
                type="date"
                value={filters.dateTo}
                onChange={(e) => setFilters({ ...filters, dateTo: e.target.value })}
                className="mt-1"
                data-testid="filter-date-to"
              />
            </div>
            <div className="flex items-end space-x-2">
              <Button onClick={applyFilters} className="btn-primary" data-testid="apply-filters">
                Apply
              </Button>
              <Button variant="outline" onClick={resetFilters} data-testid="reset-filters">
                Reset
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Summary Stats */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase">Total Submissions</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{filteredSubmissions.length}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase">With Photos</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-blue-600">{submissionsWithPhotos.length}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase">Total Photos</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-green-600">
              {filteredSubmissions.reduce((sum, s) => sum + (s.images?.length || 0), 0)}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-3">
            <CardDescription className="text-xs uppercase">Pending Review</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-yellow-600">{pendingSubmissions.length}</div>
          </CardContent>
        </Card>
      </div>

      {/* Tabs */}
      <Tabs defaultValue="all" className="w-full">
        <TabsList>
          <TabsTrigger value="all" data-testid="tab-all">
            All ({filteredSubmissions.length})
          </TabsTrigger>
          <TabsTrigger value="with-photos" data-testid="tab-with-photos">
            With Photos ({submissionsWithPhotos.length})
          </TabsTrigger>
          <TabsTrigger value="pending" data-testid="tab-pending">
            Pending ({pendingSubmissions.length})
          </TabsTrigger>
          <TabsTrigger value="reviewed" data-testid="tab-reviewed">
            Reviewed ({reviewedSubmissions.length})
          </TabsTrigger>
        </TabsList>

        <TabsContent value="all" className="mt-6">
          <SubmissionGrid submissions={filteredSubmissions} onSelect={setSelectedSubmission} />
        </TabsContent>

        <TabsContent value="with-photos" className="mt-6">
          <SubmissionGrid submissions={submissionsWithPhotos} onSelect={setSelectedSubmission} />
        </TabsContent>

        <TabsContent value="pending" className="mt-6">
          <SubmissionGrid submissions={pendingSubmissions} onSelect={setSelectedSubmission} />
        </TabsContent>

        <TabsContent value="reviewed" className="mt-6">
          <SubmissionGrid submissions={reviewedSubmissions} onSelect={setSelectedSubmission} />
        </TabsContent>
      </Tabs>

      {/* Submission Detail Dialog */}
      <Dialog open={!!selectedSubmission} onOpenChange={() => setSelectedSubmission(null)}>
        <DialogContent className="max-w-4xl" data-testid="submission-detail-dialog">
          <DialogHeader>
            <DialogTitle className="text-xl">{selectedSubmission?.taskTitle}</DialogTitle>
            <DialogDescription>
              {selectedSubmission?.storeName} • {selectedSubmission?.storeManagerName} • {selectedSubmission?.date}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 max-h-[600px] overflow-y-auto">
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <Label className="text-xs text-muted-foreground">Status</Label>
                <p className="mt-1">
                  <span className={`status-badge status-${selectedSubmission?.status}`}>
                    {selectedSubmission?.status}
                  </span>
                </p>
              </div>
              <div>
                <Label className="text-xs text-muted-foreground">Submitted At</Label>
                <p className="mt-1">{selectedSubmission && format(new Date(selectedSubmission.submittedAt), 'MMM d, yyyy - h:mm a')}</p>
              </div>
              {selectedSubmission?.rating && (
                <div>
                  <Label className="text-xs text-muted-foreground">Rating</Label>
                  <div className="flex items-center space-x-1 mt-1">
                    {[1, 2, 3, 4, 5].map((star) => (
                      <span key={star} className={`text-lg ${star <= selectedSubmission.rating ? 'text-yellow-500' : 'text-gray-300'}`}>
                        ★
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {selectedSubmission?.reviewedBy && (
                <div>
                  <Label className="text-xs text-muted-foreground">Reviewed By</Label>
                  <p className="mt-1">{selectedSubmission.reviewedBy}</p>
                </div>
              )}
            </div>

            <div>
              <Label className="text-xs text-muted-foreground">Task Description</Label>
              <p className="mt-1 text-sm">{selectedSubmission?.taskDescription}</p>
            </div>

            {selectedSubmission?.comments && (
              <div>
                <Label className="text-xs text-muted-foreground">Review Comments</Label>
                <p className="mt-1 text-sm">{selectedSubmission.comments}</p>
              </div>
            )}

            {selectedSubmission?.images && selectedSubmission.images.length > 0 && (
              <div>
                <Label className="text-xs text-muted-foreground">Submitted Photos ({selectedSubmission.images.length})</Label>
                <div className="grid grid-cols-3 gap-3 mt-2">
                  {selectedSubmission.images.map((img, idx) => (
                    <div 
                      key={idx} 
                      className="image-preview aspect-square cursor-pointer hover:ring-2 hover:ring-primary transition-all"
                      onClick={() => setSelectedImage(img)}
                      data-testid={`submission-image-${idx}`}
                    >
                      <img src={img} alt={`Photo ${idx + 1}`} />
                      <div className="absolute inset-0 bg-black bg-opacity-0 hover:bg-opacity-20 transition-opacity flex items-center justify-center">
                        <ZoomIn className="w-6 h-6 text-white opacity-0 hover:opacity-100" />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>

      {/* Image Lightbox */}
      <Dialog open={!!selectedImage} onOpenChange={() => setSelectedImage(null)}>
        <DialogContent className="max-w-6xl" data-testid="image-lightbox">
          <img src={selectedImage} alt="Full size" className="w-full h-auto rounded-lg" />
        </DialogContent>
      </Dialog>
    </div>
  );
};

const SubmissionGrid = ({ submissions, onSelect }) => {
  if (submissions.length === 0) {
    return (
      <div className="text-center py-12 text-muted-foreground">
        No submissions found
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
      {submissions.map((submission) => (
        <Card
          key={submission.id}
          className="card-hover cursor-pointer"
          onClick={() => onSelect(submission)}
          data-testid={`submission-card-${submission.id}`}
        >
          <CardHeader>
            <div className="flex items-start justify-between">
              <div className="flex-1">
                <CardTitle className="text-base">{submission.taskTitle}</CardTitle>
                <CardDescription className="text-xs mt-1">
                  {submission.storeName} • {submission.storeManagerName}
                </CardDescription>
                <CardDescription className="text-xs">
                  {format(new Date(submission.submittedAt), 'MMM d, yyyy')}
                </CardDescription>
              </div>
              <span className={`status-badge status-${submission.status}`}>
                {submission.status}
              </span>
            </div>
          </CardHeader>
          {submission.images && submission.images.length > 0 ? (
            <CardContent>
              <div className="grid grid-cols-3 gap-2">
                {submission.images.slice(0, 3).map((img, idx) => (
                  <div key={idx} className="image-preview aspect-square">
                    <img src={img} alt={`Photo ${idx + 1}`} />
                  </div>
                ))}
              </div>
              <div className="flex items-center justify-center mt-2 text-xs text-muted-foreground">
                <ImageIcon className="w-3 h-3 mr-1" />
                {submission.images.length} photo{submission.images.length !== 1 ? 's' : ''}
              </div>
            </CardContent>
          ) : (
            <CardContent>
              <div className="text-center py-4 text-xs text-muted-foreground">
                No photos submitted
              </div>
            </CardContent>
          )}
        </Card>
      ))}
    </div>
  );
};

export default AdminSubmissions;
