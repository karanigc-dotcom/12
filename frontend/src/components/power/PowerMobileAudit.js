import { useState, useEffect } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import {
  Smartphone, CheckCircle, XCircle, Package, RefreshCw, AlertCircle,
  AlertTriangle, FileDown, Eye, Image as ImageIcon
} from 'lucide-react';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const VerificationIcon = ({ status }) => {
  if (status === 'verified') return <CheckCircle className="w-4 h-4 text-green-600" />;
  if (status === 'failed') return <XCircle className="w-4 h-4 text-red-600" />;
  return <AlertCircle className="w-4 h-4 text-yellow-600" />;
};

const getTaskStatusStyle = (status) => {
  if (status === 'completed') return 'bg-green-100 text-green-700';
  if (status === 'partial') return 'bg-blue-100 text-blue-700';
  return 'bg-gray-100 text-gray-700';
};

const getTaskStatusLabel = (status) => {
  if (status === 'completed') return 'Verified';
  if (status === 'partial') return 'In Progress';
  return 'Pending';
};

const PowerMobileAudit = () => {
  const [stats, setStats] = useState(null);
  const [auditResults, setAuditResults] = useState([]);
  const [failedAudits, setFailedAudits] = useState({ failedAudits: [], stats: {} });
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('today');
  const [selectedAudit, setSelectedAudit] = useState(null);
  const [reviewNote, setReviewNote] = useState('');
  const [reviewing, setReviewing] = useState(false);

  useEffect(() => { fetchData(); }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [statsRes, auditRes, failedRes] = await Promise.all([
        axios.get(`${API}/power/mobile-inventory-stats`),
        axios.get(`${API}/power/mobile-audit-results`),
        axios.get(`${API}/power/failed-audits`)
      ]);
      setStats(statsRes.data);
      setAuditResults(auditRes.data);
      setFailedAudits(failedRes.data);
    } catch (error) {
      devLog('Failed to fetch power mobile audit data:', error.message);
    } finally { setLoading(false); }
  };

  const handleReview = async (action) => {
    if (!selectedAudit) return;
    setReviewing(true);
    try {
      await axios.post(`${API}/power/failed-audits/review`, null, {
        params: { resolution_id: selectedAudit.id, action, note: reviewNote || null }
      });
      toast.success(`${action === 'approve' ? 'Approved' : action === 'reject' ? 'Rejected' : 'Requested resubmission'} successfully`);
      setSelectedAudit(null);
      setReviewNote('');
      fetchData();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to submit review');
    } finally { setReviewing(false); }
  };

  const formatDate = (d) => {
    if (!d) return 'N/A';
    try { return new Date(d).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }); }
    catch (err) { return d; }
  };

  const formatDateTime = (d) => {
    if (!d) return 'N/A';
    try { return new Date(d).toLocaleString('en-US', { year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }); }
    catch (err) { return d; }
  };

  if (loading) return <div className="text-center py-8">Loading...</div>;

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold">Mobile Audit</h2>
          <p className="text-sm text-muted-foreground">View audit results for your assigned stores</p>
        </div>
        <Button variant="outline" onClick={fetchData}><RefreshCw className="w-4 h-4 mr-2" />Refresh</Button>
      </div>

      {stats && (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <Card>
            <CardHeader className="pb-2"><CardDescription>Audit Tasks</CardDescription>
              <CardTitle className="text-3xl">{stats.auditStats?.total || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-muted-foreground">Stores with audit tasks today</p></CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2"><CardDescription>Completed</CardDescription>
              <CardTitle className="text-3xl text-green-600">{stats.auditStats?.completed || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-muted-foreground">Audits completed today</p></CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2"><CardDescription>Pending</CardDescription>
              <CardTitle className="text-3xl text-yellow-600">{stats.auditStats?.pending || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-muted-foreground">Audits pending</p></CardContent>
          </Card>
          <Card className="border-red-200 bg-red-50/50">
            <CardHeader className="pb-2"><CardDescription className="text-red-600">Unresolved Failed</CardDescription>
              <CardTitle className="text-3xl text-red-600">{failedAudits.stats?.totalUnresolved || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-red-500">Needs action</p></CardContent>
          </Card>
        </div>
      )}

      {/* Tabs */}
      <div className="flex space-x-1 border-b">
        <button onClick={() => setActiveTab('today')}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${activeTab === 'today' ? 'border-primary text-primary' : 'border-transparent text-muted-foreground hover:text-foreground'}`}
          data-testid="tab-today-audits">Today's Audits</button>
        <button onClick={() => setActiveTab('failed')}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors flex items-center gap-2 ${activeTab === 'failed' ? 'border-red-600 text-red-600' : 'border-transparent text-muted-foreground hover:text-foreground'}`}
          data-testid="tab-failed-audits">
          <AlertTriangle className="w-4 h-4" />Unresolved Failed Audits
          {failedAudits.stats?.totalUnresolved > 0 && (
            <span className="px-2 py-0.5 text-xs rounded-full bg-red-100 text-red-700">{failedAudits.stats.totalUnresolved}</span>
          )}
        </button>
      </div>

      {/* Today's Audits */}
      {activeTab === 'today' && (
        <Card>
          <CardHeader><CardTitle className="text-lg">Today's Audit Status</CardTitle></CardHeader>
          <CardContent>
            {auditResults.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <Package className="w-12 h-12 mx-auto mb-3 opacity-50" />
                <p>No audit tasks for today</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="border-b">
                    <th className="text-left py-3 px-4">Store</th>
                    <th className="text-left py-3 px-4">Assigned Mobiles</th>
                    <th className="text-left py-3 px-4">Verification</th>
                    <th className="text-left py-3 px-4">Status</th>
                  </tr></thead>
                  <tbody>
                    {auditResults.map((task) => (
                      <tr key={task.id} className="border-b hover:bg-muted/50">
                        <td className="py-3 px-4"><div className="font-medium">{task.storeName}</div><div className="text-xs text-muted-foreground">{task.storeId}</div></td>
                        <td className="py-3 px-4">
                          <div className="space-y-1">
                            {task.assignedMobiles?.map((m) => (
                              <div key={m.id || m.serialNumber} className="text-xs flex items-center gap-2">
                                <span className="font-medium">{m.modelName}</span>
                                <span className="text-muted-foreground">SN: {m.serialNumber}</span>
                              </div>
                            ))}
                          </div>
                        </td>
                        <td className="py-3 px-4">
                          {task.submittedImages?.map((s) => (
                            <div key={s.mobileId || s.imageUrl} className="flex items-center gap-2">
                              <VerificationIcon status={s.verification?.status} />
                              <span className="text-xs">{Math.round((s.verification?.confidence || 0) * 100)}%</span>
                            </div>
                          )) || <span className="text-xs text-muted-foreground">No submissions</span>}
                        </td>
                        <td className="py-3 px-4">
                          <span className={`px-2 py-1 text-xs rounded-full ${getTaskStatusStyle(task.status)}`}>
                            {getTaskStatusLabel(task.status)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Failed Audits */}
      {activeTab === 'failed' && (
        <Card className="border-red-200">
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2 text-red-700"><AlertTriangle className="w-5 h-5" />Unresolved Failed Audits</CardTitle>
            <CardDescription>Click any row to view photo and resolve.</CardDescription>
          </CardHeader>
          <CardContent>
            {failedAudits.failedAudits?.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <CheckCircle className="w-12 h-12 mx-auto mb-3 text-green-500 opacity-70" />
                <p className="text-green-700 font-medium">All clear!</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm" data-testid="failed-audits-table">
                  <thead><tr className="border-b bg-red-50">
                    <th className="text-left py-3 px-4">Date</th><th className="text-left py-3 px-4">Store</th>
                    <th className="text-left py-3 px-4">Expected IMEI</th><th className="text-left py-3 px-4">Status</th>
                    <th className="text-left py-3 px-4">Action</th>
                  </tr></thead>
                  <tbody>
                    {failedAudits.failedAudits.map((a) => (
                      <tr key={a.id} className="border-b hover:bg-red-50/50 cursor-pointer" onClick={() => { setSelectedAudit(a); setReviewNote(''); }}>
                        <td className="py-3 px-4">{formatDate(a.auditDate)}</td>
                        <td className="py-3 px-4"><div className="font-medium">{a.storeName}</div><div className="text-xs text-muted-foreground">{a.storeCode}</div></td>
                        <td className="py-3 px-4"><div className="font-mono text-xs bg-gray-100 px-2 py-1 rounded">{a.expectedSerial}</div></td>
                        <td className="py-3 px-4">
                          <span className={`px-2 py-1 text-xs rounded-full ${a.status === 'pending' ? 'bg-red-100 text-red-700' : 'bg-yellow-100 text-yellow-700'}`}>
                            {a.status === 'pending' ? 'Awaiting Resolution' : 'Review Pending'}
                          </span>
                        </td>
                        <td className="py-3 px-4" onClick={e => e.stopPropagation()}>
                          <Button size="sm" variant="outline" onClick={() => { setSelectedAudit(a); setReviewNote(''); }}>
                            <Eye className="w-4 h-4 mr-1" />Review
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Review Dialog */}
      <Dialog open={!!selectedAudit} onOpenChange={() => setSelectedAudit(null)}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="power-audit-review-dialog">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2"><AlertTriangle className="w-5 h-5 text-red-500" />Failed Audit Review</DialogTitle>
            <DialogDescription>{selectedAudit?.storeName} &bull; {selectedAudit?.modelName}</DialogDescription>
          </DialogHeader>
          {selectedAudit && (
            <div className="space-y-5">
              <div className="p-4 bg-red-50 rounded-lg border border-red-200">
                <h4 className="font-semibold text-red-800 mb-2">Serial Number Mismatch</h4>
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div><span className="text-muted-foreground">Expected:</span><p className="font-mono font-bold text-red-600">{selectedAudit.expectedSerial}</p></div>
                  <div><span className="text-muted-foreground">Found:</span><p className="font-mono">{selectedAudit.foundSerials?.join(', ') || 'None'}</p></div>
                </div>
              </div>
              <div>
                <Label className="flex items-center gap-2"><ImageIcon className="w-4 h-4" />Original Submission</Label>
                <p className="text-xs text-muted-foreground mb-2">{formatDateTime(selectedAudit.originalSubmittedAt)}</p>
                {selectedAudit.originalImageUrl ? (
                  <div className="border rounded-lg overflow-hidden bg-gray-100"><img src={selectedAudit.originalImageUrl} alt="Original" className="w-full max-h-72 object-contain" /></div>
                ) : (
                  <div className="border rounded-lg p-6 bg-gray-50 text-center text-muted-foreground text-sm"><ImageIcon className="w-8 h-8 mx-auto mb-2 opacity-40" />Image not available</div>
                )}
              </div>
              {selectedAudit.resolutionImageUrl && (
                <div>
                  <Label className="flex items-center gap-2"><ImageIcon className="w-4 h-4 text-blue-600" />Resolution Submission</Label>
                  <p className="text-xs text-muted-foreground mb-2">{formatDateTime(selectedAudit.resolutionSubmittedAt)}</p>
                  <div className="border rounded-lg overflow-hidden bg-gray-100 border-blue-300"><img src={selectedAudit.resolutionImageUrl} alt="Resolution" className="w-full max-h-72 object-contain" /></div>
                </div>
              )}
              <div className="space-y-4 pt-4 border-t">
                <div className="p-3 bg-blue-50 rounded-lg border border-blue-200">
                  <p className="text-sm text-blue-800"><Eye className="w-4 h-4 inline mr-1" />If the serial number <span className="font-mono font-bold">({selectedAudit.expectedSerial})</span> is visible, you can approve directly.</p>
                </div>
                <div><Label>Review Note (Optional)</Label>
                  <Textarea value={reviewNote} onChange={e => setReviewNote(e.target.value)} placeholder="Optional note..." rows={2} /></div>
                <div className="flex flex-col sm:flex-row gap-3">
                  {selectedAudit.status === 'resolution_submitted' && (
                    <Button variant="outline" onClick={() => handleReview('request_resubmit')} disabled={reviewing}
                      className="flex-1 border-yellow-300 text-yellow-700 hover:bg-yellow-50"><RefreshCw className="w-4 h-4 mr-2" />Request Resubmit</Button>
                  )}
                  <Button variant="outline" onClick={() => handleReview('reject')} disabled={reviewing}
                    className="flex-1 border-red-300 text-red-700 hover:bg-red-50"><XCircle className="w-4 h-4 mr-2" />Reject</Button>
                  <Button onClick={() => handleReview('approve')} disabled={reviewing}
                    className="flex-1 bg-green-600 hover:bg-green-700"><CheckCircle className="w-4 h-4 mr-2" />{reviewing ? 'Processing...' : 'Approve'}</Button>
                </div>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default PowerMobileAudit;
