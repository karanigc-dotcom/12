import { useState, useEffect, useCallback } from 'react';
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
import Pagination from '@/components/ui/pagination-custom';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;
const PAGE_SIZE = 12;

const AdminSubmissions = ({ apiPrefix }) => {
  const base = apiPrefix ? `${BACKEND_URL}${apiPrefix}` : `${API}/admin`;
  const [submissions, setSubmissions] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loadError, setLoadError] = useState(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [selectedSubmission, setSelectedSubmission] = useState(null);
  const [selectedImage, setSelectedImage] = useState(null);
  const [stores, setStores] = useState([]);
  const [retailHeads, setRetailHeads] = useState([]);
  const [filters, setFilters] = useState({
    status: 'all',
    storeId: 'all',
    retailHeadId: 'all',
    dateFrom: '',
    dateTo: '',
  });

  const fetchStores = useCallback(async () => {
    try {
      const res = await axios.get(`${base}/stores`);
      setStores(res.data);
    } catch (err) { devLog('Failed to load stores:', err.message); }
  }, [base]);

  const fetchRetailHeads = useCallback(async () => {
    try {
      const res = await axios.get(`${base}/users`);
      const heads = Array.isArray(res.data) ? res.data.filter(u => u.role === 'head') : res.data;
      setRetailHeads(heads);
    } catch (err) { devLog('Failed to load heads:', err.message); }
  }, [base]);

  useEffect(() => {
    fetchStores();
    fetchRetailHeads();
  }, [fetchStores, fetchRetailHeads]);

  // Reset to page 1 when filters change, then fetch
  useEffect(() => {
    setCurrentPage(1);
  }, [filters.status, filters.storeId, filters.retailHeadId, filters.dateFrom, filters.dateTo]);

  // Fetch when page or filters change
  const fetchSubmissions = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      params.append('page', currentPage);
      params.append('page_size', PAGE_SIZE);
      if (filters.dateFrom) params.append('date_from', filters.dateFrom);
      if (filters.dateTo) params.append('date_to', filters.dateTo);
      if (filters.status !== 'all') params.append('status', filters.status);
      if (filters.storeId !== 'all') params.append('store_id', filters.storeId);
      if (filters.retailHeadId !== 'all') params.append('retail_head_id', filters.retailHeadId);

      const res = await axios.get(`${base}/all-submissions?${params.toString()}`);
      const data = res.data;
      if (Array.isArray(data)) {
        setSubmissions(data);
        setTotalCount(data.length);
      } else {
        setSubmissions(data.submissions || []);
        setTotalCount(data.total || 0);
      }
    } catch (e) {
      setLoadError(e.response?.data?.detail || e.message || 'Failed to load'); toast.error('Failed to load submissions');
    }
  }, [base, currentPage, filters]);

  useEffect(() => {
    fetchSubmissions();
  }, [fetchSubmissions]);

  const resetFilters = () => {
    setFilters({ status: 'all', storeId: 'all', retailHeadId: 'all', dateFrom: '', dateTo: '' });
  };

  // Stores filtered by selected retail head (for store dropdown)
  const filteredStoreOptions = filters.retailHeadId !== 'all'
    ? stores.filter(s => s.retailHeadId === filters.retailHeadId)
    : stores;

  const totalPages = Math.ceil(totalCount / PAGE_SIZE);

  // Client-side tab counts (within current page)
  const pendingSubmissions = submissions.filter(s => s.status === 'pending');
  const reviewedSubmissions = submissions.filter(s => s.status !== 'pending');
  const submissionsWithPhotos = submissions.filter(s => s.images && s.images.length > 0);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">All Submissions</h2>
        <p className="text-sm text-muted-foreground mt-1">
          {filters.dateFrom || filters.dateTo
            ? `${totalCount} submissions for selected dates`
            : `Showing today's submissions (${totalCount} total). Use date filters for older data.`}
        </p>
      </div>

      {/* Filters */}
      <Card data-testid="admin-submissions-filters">
        <CardHeader>
          <CardTitle className="text-base flex items-center"><Filter className="w-4 h-4 mr-2" />Filter Submissions</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
            <div>
              <Label className="text-sm">Retail Head</Label>
              <Select value={filters.retailHeadId} onValueChange={(v) => setFilters({ ...filters, retailHeadId: v, storeId: 'all' })}>
                <SelectTrigger className="mt-1" data-testid="filter-retail-head">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Retail Heads</SelectItem>
                  {retailHeads.map(h => (
                    <SelectItem key={h.id} value={h.id}>{h.name || h.email}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label className="text-sm">Store</Label>
              <Select value={filters.storeId} onValueChange={(v) => setFilters({ ...filters, storeId: v })}>
                <SelectTrigger className="mt-1" data-testid="filter-store">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Stores</SelectItem>
                  {filteredStoreOptions.map(s => (
                    <SelectItem key={s.id} value={s.storeId}>{s.name} ({s.storeId})</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label className="text-sm">Status</Label>
              <Select value={filters.status} onValueChange={(v) => setFilters({ ...filters, status: v })}>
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
              <Label className="text-sm">Date From</Label>
              <Input type="date" value={filters.dateFrom}
                onChange={(e) => setFilters({ ...filters, dateFrom: e.target.value })}
                className="mt-1" data-testid="filter-date-from" />
            </div>
            <div>
              <Label className="text-sm">Date To</Label>
              <Input type="date" value={filters.dateTo}
                onChange={(e) => setFilters({ ...filters, dateTo: e.target.value })}
                className="mt-1" data-testid="filter-date-to" />
            </div>
            <div className="flex items-end">
              <Button variant="outline" onClick={resetFilters} className="w-full" data-testid="reset-filters">Reset</Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card><CardHeader className="pb-3"><CardDescription className="text-xs uppercase">Total</CardDescription></CardHeader>
          <CardContent><div className="text-2xl font-bold">{totalCount}</div></CardContent></Card>
        <Card><CardHeader className="pb-3"><CardDescription className="text-xs uppercase">This Page</CardDescription></CardHeader>
          <CardContent><div className="text-2xl font-bold text-blue-600">{submissions.length}</div></CardContent></Card>
        <Card><CardHeader className="pb-3"><CardDescription className="text-xs uppercase">With Photos</CardDescription></CardHeader>
          <CardContent><div className="text-2xl font-bold text-green-600">{submissionsWithPhotos.length}</div></CardContent></Card>
        <Card><CardHeader className="pb-3"><CardDescription className="text-xs uppercase">Pending Review</CardDescription></CardHeader>
          <CardContent><div className="text-2xl font-bold text-yellow-600">{pendingSubmissions.length}</div></CardContent></Card>
      </div>

      {/* Submissions Grid */}
      <SubmissionGrid submissions={submissions} onSelect={async (sub) => {
        try {
          const r = await axios.get(`${base}/submission/${sub.id}`);
          setSelectedSubmission(r.data);
        } catch (err) {
          setSelectedSubmission(sub);
        }
      }} />

      {/* Pagination */}
      <Pagination
        currentPage={currentPage}
        totalPages={totalPages}
        totalItems={totalCount}
        itemsPerPage={PAGE_SIZE}
        onPageChange={setCurrentPage}
      />

      {/* Detail Dialog */}
      <Dialog open={!!selectedSubmission} onOpenChange={() => setSelectedSubmission(null)}>
        <DialogContent className="max-w-4xl" data-testid="submission-detail-dialog">
          <DialogHeader>
            <DialogTitle className="text-xl">{selectedSubmission?.taskTitle}</DialogTitle>
            <DialogDescription>
              {selectedSubmission?.storeName} &bull; {selectedSubmission?.storeManagerName} &bull; {selectedSubmission?.date}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 max-h-[600px] overflow-y-auto">
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <Label className="text-xs text-muted-foreground">Status</Label>
                <p className="mt-1"><span className={`status-badge status-${selectedSubmission?.status}`}>{selectedSubmission?.status}</span></p>
              </div>
              <div>
                <Label className="text-xs text-muted-foreground">Submitted At</Label>
                <p className="mt-1">{selectedSubmission && format(new Date(selectedSubmission.submittedAt), 'MMM d, yyyy - h:mm a')}</p>
              </div>
              {selectedSubmission?.rating && (
                <div>
                  <Label className="text-xs text-muted-foreground">Rating</Label>
                  <div className="flex items-center space-x-1 mt-1">
                    {[1, 2, 3, 4, 5].map(star => (
                      <span key={star} className={`text-lg ${star <= selectedSubmission.rating ? 'text-yellow-500' : 'text-gray-300'}`}>★</span>
                    ))}
                  </div>
                </div>
              )}
              {selectedSubmission?.reviewedBy && (
                <div><Label className="text-xs text-muted-foreground">Reviewed By</Label><p className="mt-1">{selectedSubmission.reviewedBy}</p></div>
              )}
            </div>
            <div><Label className="text-xs text-muted-foreground">Task Description</Label><p className="mt-1 text-sm">{selectedSubmission?.taskDescription}</p></div>
            {selectedSubmission?.textPrompt && (
              <div className="p-3 bg-blue-50 rounded-lg border border-blue-200">
                <Label className="text-xs text-blue-600 font-medium">Question</Label>
                <p className="text-sm mt-1 font-medium">{selectedSubmission.textPrompt}</p>
                <Label className="text-xs text-muted-foreground mt-2 block">Answer</Label>
                <p className="text-sm mt-1 bg-white p-2 rounded border">{selectedSubmission.textResponse || 'No response'}</p>
              </div>
            )}
            {!selectedSubmission?.textPrompt && selectedSubmission?.textResponse && (
              <div>
                <Label className="text-xs text-muted-foreground">Text Response</Label>
                <p className="mt-1 text-sm bg-gray-50 p-2 rounded">{selectedSubmission.textResponse}</p>
              </div>
            )}
            {selectedSubmission?.comments && (
              <div><Label className="text-xs text-muted-foreground">Review Comments</Label><p className="mt-1 text-sm">{selectedSubmission.comments}</p></div>
            )}
            {selectedSubmission?.images?.length > 0 && (
              <div>
                <Label className="text-xs text-muted-foreground">Submitted Photos ({selectedSubmission.images.length})</Label>
                <div className="grid grid-cols-3 gap-3 mt-2">
                  {selectedSubmission.images.map((img, idx) => (
                    <div key={`detail-${selectedSubmission.id}-${idx}`} className="image-preview aspect-square cursor-pointer hover:ring-2 hover:ring-primary transition-all"
                      onClick={() => setSelectedImage(img)} data-testid={`submission-image-${idx}`}>
                      <img src={img} alt={`Photo ${idx + 1}`} />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>

      {/* Lightbox */}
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
    return <div className="text-center py-12 text-muted-foreground">No submissions found</div>;
  }
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
      {submissions.map(sub => (
        <Card key={sub.id} className="card-hover cursor-pointer" onClick={() => onSelect(sub)} data-testid={`submission-card-${sub.id}`}>
          <CardHeader>
            <div className="flex items-start justify-between">
              <div className="flex-1">
                <CardTitle className="text-base">{sub.taskTitle}</CardTitle>
                <CardDescription className="text-xs mt-1">{sub.storeName} &bull; {sub.storeManagerName}</CardDescription>
                <CardDescription className="text-xs">{format(new Date(sub.submittedAt), 'MMM d, yyyy')}</CardDescription>
              </div>
              <span className={`status-badge status-${sub.status}`}>{sub.status}</span>
            </div>
          </CardHeader>
          {sub.images?.length > 0 ? (
            <CardContent>
              <div className="grid grid-cols-3 gap-2">
                {(sub.images || []).slice(0, 3).map((img, idx) => (
                  <div key={`grid-${sub.id}-${idx}`} className="image-preview aspect-square"><img src={img} alt={`Photo ${idx + 1}`} /></div>
                ))}
              </div>
              <div className="flex items-center justify-center mt-2 text-xs text-muted-foreground">
                <ImageIcon className="w-3 h-3 mr-1" />{(sub.images || []).length} photo{(sub.images || []).length !== 1 ? 's' : ''}
              </div>
            </CardContent>
          ) : (
            <CardContent><div className="text-center py-4 text-xs text-muted-foreground">No photos submitted</div></CardContent>
          )}
        </Card>
      ))}
    </div>
  );
};

export default AdminSubmissions;
