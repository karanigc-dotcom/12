import { useState, useEffect } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import {
  Smartphone, Upload, Download, FileSpreadsheet, CheckCircle, XCircle, Package,
  RefreshCw, AlertCircle, AlertTriangle, FileDown, Eye, Clock, Image as ImageIcon, CloudDownload, Plug
} from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const MobileInventoryManagement = () => {
  const [stats, setStats] = useState(null);
  const [auditResults, setAuditResults] = useState([]);
  const [failedAudits, setFailedAudits] = useState({ failedAudits: [], stats: {} });
  const [loading, setLoading] = useState(true);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResults, setUploadResults] = useState(null);
  const [activeTab, setActiveTab] = useState('today');

  // Review state
  const [selectedAudit, setSelectedAudit] = useState(null);
  const [reviewNote, setReviewNote] = useState('');
  const [reviewing, setReviewing] = useState(false);

  // SAP sync state
  const [sapSyncing, setSapSyncing] = useState(false);
  const [sapTesting, setSapTesting] = useState(false);

  useEffect(() => { fetchData(); }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [statsRes, auditRes, failedRes] = await Promise.all([
        axios.get(`${API}/admin/mobile-inventory-stats`),
        axios.get(`${API}/admin/mobile-audit-results`),
        axios.get(`${API}/admin/failed-audits`)
      ]);
      setStats(statsRes.data);
      setAuditResults(auditRes.data);
      setFailedAudits(failedRes.data);
    } catch (error) {
      console.error('Failed to fetch data:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleSapTest = async () => {
    setSapTesting(true);
    try {
      const res = await axios.post(`${API}/admin/sap/test-connection`);
      if (res.data.connected) {
        toast.success(`SAP connected: ${res.data.message}`);
      } else {
        toast.error(`SAP connection failed: ${res.data.error}`);
      }
    } catch (e) {
      toast.error(e.response?.data?.detail || 'SAP test failed');
    } finally { setSapTesting(false); }
  };

  const handleSapSync = async () => {
    setSapSyncing(true);
    try {
      const res = await axios.post(`${API}/admin/sap/sync`);
      if (res.data.success) {
        toast.success(`${res.data.message}`);
        fetchData();
      } else {
        toast.error(res.data.message || 'SAP sync failed');
      }
    } catch (e) {
      toast.error(e.response?.data?.detail || 'SAP sync failed');
    } finally { setSapSyncing(false); }
  };

  const handleDownloadTemplate = async () => {
    try {
      const response = await axios.get(`${API}/admin/download-inventory-template`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'mobile_inventory_template.xlsx');
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast.success('Template downloaded');
    } catch { toast.error('Failed to download template'); }
  };

  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];
    if (selectedFile) {
      if (!selectedFile.name.endsWith('.xlsx') && !selectedFile.name.endsWith('.xls')) {
        toast.error('Please select an Excel file');
        return;
      }
      setFile(selectedFile);
      setUploadResults(null);
    }
  };

  const handleUpload = async () => {
    if (!file) { toast.error('Please select a file'); return; }
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    try {
      const response = await axios.post(`${API}/admin/upload-mobile-inventory`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      setUploadResults(response.data);
      if (response.data.success.length > 0) {
        toast.success(`${response.data.success.length} phones uploaded, audit tasks generated`);
        fetchData();
      }
      if (response.data.errors.length > 0) toast.error(`${response.data.errors.length} rows had errors`);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Upload failed');
    } finally { setUploading(false); }
  };

  const handleAdminReview = async (action) => {
    if (!selectedAudit) return;
    setReviewing(true);
    try {
      await axios.post(`${API}/admin/failed-audits/review`, null, {
        params: {
          resolution_id: selectedAudit.id,
          action,
          note: reviewNote || null
        }
      });
      const actionText = action === 'approve' ? 'Approved' : action === 'reject' ? 'Rejected' : 'Requested resubmission';
      toast.success(`${actionText} successfully`);
      setSelectedAudit(null);
      setReviewNote('');
      fetchData();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to submit review');
    } finally { setReviewing(false); }
  };

  const getStatusBadge = (status) => {
    switch (status) {
      case 'completed':
        return <span className="px-2 py-1 text-xs rounded-full bg-green-100 text-green-700">Verified</span>;
      case 'review_needed':
        return <span className="px-2 py-1 text-xs rounded-full bg-yellow-100 text-yellow-700">Review Needed</span>;
      case 'partial':
        return <span className="px-2 py-1 text-xs rounded-full bg-blue-100 text-blue-700">In Progress</span>;
      default:
        return <span className="px-2 py-1 text-xs rounded-full bg-gray-100 text-gray-700">Pending</span>;
    }
  };

  const getVerificationBadge = (verification) => {
    if (!verification) return null;
    switch (verification.status) {
      case 'verified':
        if (verification.manuallyApproved) {
          return <span className="px-1.5 py-0.5 text-xs rounded bg-green-100 text-green-700">Manual</span>;
        }
        return <span className="px-1.5 py-0.5 text-xs rounded bg-green-100 text-green-700">{Math.round((verification.confidence || 0) * 100)}% match</span>;
      case 'review_needed':
        return <span className="px-1.5 py-0.5 text-xs rounded bg-yellow-100 text-yellow-700">Review</span>;
      case 'failed':
        return <span className="px-1.5 py-0.5 text-xs rounded bg-red-100 text-red-700">Not Found</span>;
      default:
        return <span className="px-1.5 py-0.5 text-xs rounded bg-gray-100 text-gray-700">Error</span>;
    }
  };

  const handleExportFailedAudits = async () => {
    try {
      const response = await axios.get(`${API}/admin/failed-audits/export`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `Unresolved_Failed_Audits_${new Date().toISOString().split('T')[0]}.xlsx`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast.success('Failed audits report downloaded');
    } catch { toast.error('Failed to export report'); }
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return 'N/A';
    try { return new Date(dateStr).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }); }
    catch { return dateStr; }
  };

  const formatDateTime = (dateStr) => {
    if (!dateStr) return 'N/A';
    try { return new Date(dateStr).toLocaleString('en-US', { year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }); }
    catch { return dateStr; }
  };

  if (loading) return <div className="text-center py-8">Loading...</div>;

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold">Mobile Inventory Audit</h2>
          <p className="text-sm text-muted-foreground">Upload daily stock sheet and track audit compliance</p>
        </div>
        <div className="flex space-x-2 flex-wrap">
          <Button variant="outline" size="sm" onClick={handleSapTest} disabled={sapTesting} data-testid="sap-test-btn">
            <Plug className="w-4 h-4 mr-1" />{sapTesting ? 'Testing...' : 'Test SAP'}
          </Button>
          <Button variant="outline" size="sm" onClick={handleSapSync} disabled={sapSyncing} data-testid="sap-sync-btn">
            <CloudDownload className="w-4 h-4 mr-1" />{sapSyncing ? 'Syncing...' : 'Sync from SAP'}
          </Button>
          <Button variant="outline" size="sm" onClick={fetchData}>
            <RefreshCw className="w-4 h-4 mr-1" />Refresh
          </Button>
          <Dialog open={uploadOpen} onOpenChange={setUploadOpen}>
            <DialogTrigger asChild>
              <Button className="btn-primary" data-testid="upload-inventory-button">
                <Upload className="w-4 h-4 mr-2" />Upload Stock Sheet
              </Button>
            </DialogTrigger>
            <DialogContent className="max-w-2xl">
              <DialogHeader>
                <DialogTitle className="flex items-center gap-2">
                  <Smartphone className="w-5 h-5" />Upload Daily Mobile Inventory
                </DialogTitle>
                <DialogDescription>
                  Upload stock sheet with StoreCode, ModelName, and SerialNumber. This will generate random audit tasks for each store.
                </DialogDescription>
              </DialogHeader>
              <div className="space-y-4">
                <div className="border rounded-lg p-4 bg-secondary">
                  <div className="flex justify-between items-start">
                    <div>
                      <h4 className="font-semibold text-sm">Step 1: Download Template</h4>
                      <p className="text-xs text-muted-foreground mt-1">Get the Excel template with correct columns</p>
                    </div>
                    <Button size="sm" variant="outline" onClick={handleDownloadTemplate}>
                      <Download className="w-4 h-4 mr-2" />Template
                    </Button>
                  </div>
                </div>
                <div className="border rounded-lg p-4">
                  <h4 className="font-semibold text-sm mb-3">Step 2: Upload Stock Sheet</h4>
                  <input type="file" accept=".xlsx,.xls" onChange={handleFileChange}
                    className="block w-full text-sm text-muted-foreground file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-primary file:text-primary-foreground" />
                  {file && (
                    <div className="flex items-center gap-2 mt-2 text-sm">
                      <FileSpreadsheet className="w-4 h-4 text-green-600" /><span>{file.name}</span>
                    </div>
                  )}
                </div>
                <Button onClick={handleUpload} disabled={!file || uploading} className="w-full">
                  {uploading ? 'Uploading...' : 'Upload & Generate Audit Tasks'}
                </Button>
                {uploadResults && (
                  <div className="border rounded-lg p-4 space-y-3">
                    <h4 className="font-semibold text-sm">Upload Results</h4>
                    <div className="grid grid-cols-3 gap-3">
                      <div className="text-center p-3 bg-secondary rounded-md">
                        <div className="text-2xl font-bold">{uploadResults.total}</div>
                        <div className="text-xs text-muted-foreground">Total Rows</div>
                      </div>
                      <div className="text-center p-3 bg-green-50 rounded-md">
                        <div className="text-2xl font-bold text-green-600">{uploadResults.success.length}</div>
                        <div className="text-xs text-muted-foreground">Uploaded</div>
                      </div>
                      <div className="text-center p-3 bg-red-50 rounded-md">
                        <div className="text-2xl font-bold text-red-600">{uploadResults.errors.length}</div>
                        <div className="text-xs text-muted-foreground">Errors</div>
                      </div>
                    </div>
                    {uploadResults.errors.length > 0 && (
                      <div className="max-h-32 overflow-y-auto">
                        {uploadResults.errors.map((err, idx) => (
                          <div key={idx} className="flex items-center gap-2 text-xs p-2 bg-red-50 rounded mb-1">
                            <XCircle className="w-3 h-3 text-red-600" />
                            <span>Row {err.row}: {err.error}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {/* Stats Cards */}
      {stats && (
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-4">
          <Card>
            <CardHeader className="pb-2"><CardDescription>Today's Inventory</CardDescription>
              <CardTitle className="text-3xl text-primary">{stats.totalInventoryItems || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-muted-foreground">Total phones in stock</p></CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2"><CardDescription>Audit Tasks</CardDescription>
              <CardTitle className="text-3xl">{stats.auditStats?.total || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-muted-foreground">Stores with audit tasks</p></CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2"><CardDescription>Completed</CardDescription>
              <CardTitle className="text-3xl text-green-600">{stats.auditStats?.completed || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-muted-foreground">All 3 photos submitted</p></CardContent>
          </Card>
          <Card className={stats.auditStats?.partial > 0 ? 'border-blue-200 bg-blue-50/50' : ''}>
            <CardHeader className="pb-2"><CardDescription className={stats.auditStats?.partial > 0 ? 'text-blue-600' : ''}>In Progress</CardDescription>
              <CardTitle className={`text-3xl ${stats.auditStats?.partial > 0 ? 'text-blue-600' : ''}`}>{stats.auditStats?.partial || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-muted-foreground">Partially submitted</p></CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2"><CardDescription>Pending</CardDescription>
              <CardTitle className="text-3xl text-yellow-600">{stats.auditStats?.pending || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-muted-foreground">Not started yet</p></CardContent>
          </Card>
          <Card className="border-red-200 bg-red-50/50">
            <CardHeader className="pb-2"><CardDescription className="text-red-600">Unresolved Failed</CardDescription>
              <CardTitle className="text-3xl text-red-600">{failedAudits.stats?.totalUnresolved || 0}</CardTitle>
            </CardHeader>
            <CardContent><p className="text-xs text-red-500">Needs action</p></CardContent>
          </Card>
        </div>
      )}

      {/* Tab Navigation */}
      <div className="flex space-x-1 border-b">
        <button onClick={() => setActiveTab('today')}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${activeTab === 'today' ? 'border-primary text-primary' : 'border-transparent text-muted-foreground hover:text-foreground'}`}
          data-testid="tab-today-audits">
          Today's Audits
        </button>
        <button onClick={() => setActiveTab('failed')}
          className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors flex items-center gap-2 ${activeTab === 'failed' ? 'border-red-600 text-red-600' : 'border-transparent text-muted-foreground hover:text-foreground'}`}
          data-testid="tab-failed-audits">
          <AlertTriangle className="w-4 h-4" />
          Unresolved Failed Audits
          {failedAudits.stats?.totalUnresolved > 0 && (
            <span className="px-2 py-0.5 text-xs rounded-full bg-red-100 text-red-700">{failedAudits.stats.totalUnresolved}</span>
          )}
        </button>
      </div>

      {/* Today's Audit Results Table */}
      {activeTab === 'today' && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Today's Audit Status</CardTitle>
            <CardDescription>Mobile audit completion by store</CardDescription>
          </CardHeader>
          <CardContent>
            {auditResults.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <Package className="w-12 h-12 mx-auto mb-3 opacity-50" />
                <p>No audit tasks for today</p>
                <p className="text-sm">Upload a stock sheet to generate audit tasks</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b">
                      <th className="text-left py-3 px-4">Store</th>
                      <th className="text-left py-3 px-4">Assigned Mobiles</th>
                      <th className="text-left py-3 px-4">Verification</th>
                      <th className="text-left py-3 px-4">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auditResults.map((task) => (
                      <tr key={task.id} className="border-b hover:bg-muted/50">
                        <td className="py-3 px-4">
                          <div className="font-medium">{task.storeName}</div>
                          <div className="text-xs text-muted-foreground">{task.storeId}</div>
                        </td>
                        <td className="py-3 px-4">
                          <div className="space-y-1">
                            {task.assignedMobiles.map((mobile, idx) => {
                              const submission = task.submittedImages?.find(s => s.mobileId === mobile.id);
                              return (
                                <div key={mobile?.id || idx} className="text-xs flex items-center gap-2">
                                  <span className="font-medium">{mobile.modelName}</span>
                                  <span className="text-muted-foreground">SN: {mobile.serialNumber}</span>
                                  {submission && getVerificationBadge(submission.verification)}
                                </div>
                              );
                            })}
                          </div>
                        </td>
                        <td className="py-3 px-4">
                          <div className="space-y-1">
                            {task.submittedImages?.map((sub, idx) => (
                              <div key={idx} className="flex items-center gap-2">
                                {sub.verification?.status === 'verified' ? (
                                  <CheckCircle className="w-4 h-4 text-green-600" />
                                ) : sub.verification?.status === 'failed' ? (
                                  <XCircle className="w-4 h-4 text-red-600" />
                                ) : (
                                  <AlertCircle className="w-4 h-4 text-yellow-600" />
                                )}
                                <span className="text-xs">
                                  {sub.verification?.manuallyApproved ? 'Manual' : `${Math.round((sub.verification?.confidence || 0) * 100)}%`}
                                </span>
                              </div>
                            )) || <span className="text-xs text-muted-foreground">No submissions</span>}
                          </div>
                        </td>
                        <td className="py-3 px-4">{getStatusBadge(task.status)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Unresolved Failed Audits Table */}
      {activeTab === 'failed' && (
        <Card className="border-red-200">
          <CardHeader>
            <div className="flex justify-between items-start">
              <div>
                <CardTitle className="text-lg flex items-center gap-2 text-red-700">
                  <AlertTriangle className="w-5 h-5" />Unresolved Failed Audits
                </CardTitle>
                <CardDescription>
                  Mobile audits that failed AI verification. Click any row to view photo and resolve.
                  {failedAudits.stats?.uniqueStores > 0 && (
                    <span className="ml-2 text-red-600">
                      ({failedAudits.stats.uniqueStores} store{failedAudits.stats.uniqueStores > 1 ? 's' : ''} affected)
                    </span>
                  )}
                </CardDescription>
              </div>
              {failedAudits.failedAudits?.length > 0 && (
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" onClick={handleExportFailedAudits} data-testid="export-failed-audits">
                    <FileDown className="w-4 h-4 mr-2" />Export
                  </Button>
                  <Button size="sm" className="bg-green-600 hover:bg-green-700" data-testid="approve-all-audits"
                    onClick={async () => {
                      if (!window.confirm(`Approve ALL ${failedAudits.failedAudits.length} unresolved audits?`)) return;
                      try {
                        const r = await axios.post(`${API}/admin/failed-audits/approve-all`);
                        toast.success(`${r.data.approved} audits approved`);
                        fetchData();
                      } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
                    }}>
                    <CheckCircle className="w-4 h-4 mr-2" />Approve All
                  </Button>
                </div>
              )}
            </div>
          </CardHeader>
          <CardContent>
            {failedAudits.failedAudits?.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <CheckCircle className="w-12 h-12 mx-auto mb-3 text-green-500 opacity-70" />
                <p className="text-green-700 font-medium">All clear!</p>
                <p className="text-sm">No unresolved failed audits at this time</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm" data-testid="failed-audits-table">
                  <thead>
                    <tr className="border-b bg-red-50">
                      <th className="text-left py-3 px-4">Date</th>
                      <th className="text-left py-3 px-4">Store</th>
                      <th className="text-left py-3 px-4">Expected IMEI</th>
                      <th className="text-left py-3 px-4">Found IMEIs</th>
                      <th className="text-left py-3 px-4">Retail Head</th>
                      <th className="text-left py-3 px-4">Status</th>
                      <th className="text-left py-3 px-4">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {failedAudits.failedAudits.map((audit) => (
                      <tr key={audit.id} className="border-b hover:bg-red-50/50 cursor-pointer" onClick={() => { setSelectedAudit(audit); setReviewNote(''); }}>
                        <td className="py-3 px-4">
                          <div className="font-medium">{formatDate(audit.auditDate)}</div>
                          <div className="text-xs text-muted-foreground">{formatDate(audit.createdAt)}</div>
                        </td>
                        <td className="py-3 px-4">
                          <div className="font-medium">{audit.storeName}</div>
                          <div className="text-xs text-muted-foreground">{audit.storeCode}</div>
                        </td>
                        <td className="py-3 px-4">
                          <div className="font-mono text-xs bg-gray-100 px-2 py-1 rounded">{audit.expectedSerial}</div>
                          {audit.modelName && <div className="text-xs text-muted-foreground mt-1">{audit.modelName}</div>}
                        </td>
                        <td className="py-3 px-4">
                          {audit.foundSerials?.length > 0 ? (
                            <div className="space-y-1">
                              {audit.foundSerials.slice(0, 3).map((serial, idx) => (
                                <div key={idx} className="font-mono text-xs bg-yellow-50 px-2 py-0.5 rounded">{serial}</div>
                              ))}
                              {audit.foundSerials.length > 3 && <div className="text-xs text-muted-foreground">+{audit.foundSerials.length - 3} more</div>}
                            </div>
                          ) : <span className="text-xs text-red-500">None found</span>}
                        </td>
                        <td className="py-3 px-4">
                          <div className="font-medium text-sm">{audit.retailHeadName}</div>
                        </td>
                        <td className="py-3 px-4">
                          {audit.status === 'pending' ? (
                            <span className="px-2 py-1 text-xs rounded-full bg-red-100 text-red-700">Awaiting Resolution</span>
                          ) : (
                            <span className="px-2 py-1 text-xs rounded-full bg-yellow-100 text-yellow-700">Review Pending</span>
                          )}
                        </td>
                        <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
                          <Button size="sm" variant="outline" onClick={() => { setSelectedAudit(audit); setReviewNote(''); }}
                            data-testid={`review-audit-${audit.id}`}>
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

      {/* ─── Admin Review Dialog ─── */}
      <Dialog open={!!selectedAudit} onOpenChange={() => setSelectedAudit(null)}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="admin-audit-review-dialog">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-red-500" />
              Failed Audit Review
            </DialogTitle>
            <DialogDescription>
              {selectedAudit?.storeName} &bull; {selectedAudit?.modelName}
            </DialogDescription>
          </DialogHeader>

          {selectedAudit && (
            <div className="space-y-5">
              {/* Status badges */}
              <div className="flex items-center gap-2 flex-wrap">
                {selectedAudit.status === 'pending' ? (
                  <Badge variant="outline" className="bg-yellow-100 text-yellow-800 border-yellow-300">Awaiting Store Response</Badge>
                ) : (
                  <Badge variant="outline" className="bg-blue-100 text-blue-800 border-blue-300">Resolution Submitted</Badge>
                )}
                {selectedAudit.aiVerifiedOnResubmit && <Badge className="bg-green-500">AI Verified on Resubmit</Badge>}
              </div>

              {/* Serial info */}
              <div className="p-4 bg-red-50 rounded-lg border border-red-200">
                <h4 className="font-semibold text-red-800 mb-2">Serial Number Mismatch</h4>
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <span className="text-muted-foreground">Expected:</span>
                    <p className="font-mono font-bold text-red-600">{selectedAudit.expectedSerial}</p>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Found in Image:</span>
                    <p className="font-mono">{selectedAudit.foundSerials?.join(', ') || 'None detected'}</p>
                  </div>
                </div>
                <p className="text-xs text-muted-foreground mt-2">
                  AI Confidence: {Math.round((selectedAudit.aiConfidence || 0) * 100)}%
                </p>
              </div>

              {/* Original Image */}
              <div>
                <Label className="text-sm font-medium flex items-center gap-2">
                  <ImageIcon className="w-4 h-4" /> Original Submission
                </Label>
                <p className="text-xs text-muted-foreground mb-2">{formatDateTime(selectedAudit.originalSubmittedAt)}</p>
                {selectedAudit.originalImageUrl ? (
                  <div className="border rounded-lg overflow-hidden bg-gray-100">
                    <img src={selectedAudit.originalImageUrl} alt="Original submission" className="w-full max-h-72 object-contain" />
                  </div>
                ) : (
                  <div className="border rounded-lg p-6 bg-gray-50 text-center text-muted-foreground text-sm">
                    <ImageIcon className="w-8 h-8 mx-auto mb-2 opacity-40" />
                    Image deleted after AI verification / retention policy
                  </div>
                )}
              </div>

              {/* Resolution Image (if manager resubmitted) */}
              {selectedAudit.resolutionImageUrl && (
                <div>
                  <Label className="text-sm font-medium flex items-center gap-2">
                    <ImageIcon className="w-4 h-4 text-blue-600" /> Resolution Submission
                    {selectedAudit.aiVerifiedOnResubmit && <CheckCircle className="w-4 h-4 text-green-500" />}
                  </Label>
                  <p className="text-xs text-muted-foreground mb-2">{formatDateTime(selectedAudit.resolutionSubmittedAt)}</p>
                  <div className="border rounded-lg overflow-hidden bg-gray-100 border-blue-300">
                    <img src={selectedAudit.resolutionImageUrl} alt="Resolution submission" className="w-full max-h-72 object-contain" />
                  </div>
                  {selectedAudit.resolutionNote && (
                    <p className="text-sm mt-2 p-2 bg-gray-50 rounded italic">"{selectedAudit.resolutionNote}"</p>
                  )}
                </div>
              )}

              {/* ─── Admin action section ─── */}
              <div className="space-y-4 pt-4 border-t">
                {/* Context hint */}
                <div className="p-3 bg-blue-50 rounded-lg border border-blue-200">
                  <p className="text-sm text-blue-800">
                    <Eye className="w-4 h-4 inline mr-1" />
                    If the expected serial number <span className="font-mono font-bold">({selectedAudit.expectedSerial})</span> is clearly visible in the photo, you can approve this audit directly.
                  </p>
                </div>

                <div>
                  <Label>Review Note (Optional)</Label>
                  <Textarea
                    value={reviewNote}
                    onChange={(e) => setReviewNote(e.target.value)}
                    placeholder="e.g., Serial number clearly visible, AI misread..."
                    rows={2}
                    data-testid="admin-review-note"
                  />
                </div>

                <div className="flex flex-col sm:flex-row gap-3">
                  {selectedAudit.status === 'resolution_submitted' && (
                    <Button variant="outline" onClick={() => handleAdminReview('request_resubmit')} disabled={reviewing}
                      className="flex-1 border-yellow-300 text-yellow-700 hover:bg-yellow-50" data-testid="admin-request-resubmit-btn">
                      <RefreshCw className="w-4 h-4 mr-2" />Request Resubmit
                    </Button>
                  )}
                  <Button variant="outline" onClick={() => handleAdminReview('reject')} disabled={reviewing}
                    className="flex-1 border-red-300 text-red-700 hover:bg-red-50" data-testid="admin-reject-btn">
                    <XCircle className="w-4 h-4 mr-2" />Reject
                  </Button>
                  <Button onClick={() => handleAdminReview('approve')} disabled={reviewing}
                    className="flex-1 bg-green-600 hover:bg-green-700" data-testid="admin-approve-btn">
                    <CheckCircle className="w-4 h-4 mr-2" />
                    {reviewing ? 'Processing...' : 'Approve (Verified by Admin)'}
                  </Button>
                </div>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default MobileInventoryManagement;
