import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Smartphone, CheckCircle, XCircle, AlertTriangle, Eye, RefreshCw, Calendar, Store } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { format } from 'date-fns';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const HeadMobileAudit = () => {
  const [auditResults, setAuditResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedDate, setSelectedDate] = useState(format(new Date(), 'yyyy-MM-dd'));
  const [selectedImage, setSelectedImage] = useState(null);
  const [selectedAudit, setSelectedAudit] = useState(null);

  useEffect(() => {
    fetchAuditResults();
  }, [selectedDate]);

  const fetchAuditResults = async () => {
    try {
      setLoading(true);
      const response = await axios.get(`${API}/head/mobile-audit-results?date=${selectedDate}`);
      setAuditResults(response.data);
    } catch (error) {
      console.error('Failed to fetch audit results:', error);
      toast.error('Failed to load audit data');
    } finally {
      setLoading(false);
    }
  };

  const getVerificationStatus = (submission) => {
    return submission?.verification?.status || 
           submission?.verificationResult?.status || 
           submission?.verificationStatus;
  };

  const getStatusInfo = (task) => {
    const submissions = task.submittedImages || [];
    const verified = submissions.filter(s => getVerificationStatus(s) === 'verified').length;
    const failed = submissions.filter(s => getVerificationStatus(s) === 'failed').length;
    const review = submissions.filter(s => {
      const status = getVerificationStatus(s);
      return status === 'needs_review' || status === 'review_needed';
    }).length;
    
    return { verified, failed, review, total: submissions.length };
  };

  const hasIssues = (task) => {
    const submissions = task.submittedImages || [];
    return submissions.some(s => {
      const status = getVerificationStatus(s);
      return status === 'failed' || status === 'needs_review' || status === 'review_needed';
    });
  };

  const getOverallStats = () => {
    let totalTasks = auditResults.length;
    let completed = 0;
    let reviewNeeded = 0;
    let pending = 0;

    auditResults.forEach(task => {
      if (task.status === 'completed') completed++;
      else if (task.status === 'review_needed' || hasIssues(task)) reviewNeeded++;
      else pending++;
    });

    return { totalTasks, completed, reviewNeeded, pending };
  };

  const stats = getOverallStats();

  // Sort results - review needed first, then by store name
  const sortedResults = [...auditResults].sort((a, b) => {
    const aHasIssues = hasIssues(a) || a.status === 'review_needed';
    const bHasIssues = hasIssues(b) || b.status === 'review_needed';
    if (aHasIssues && !bHasIssues) return -1;
    if (!aHasIssues && bHasIssues) return 1;
    return (a.storeName || '').localeCompare(b.storeName || '');
  });

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <RefreshCw className="w-6 h-6 animate-spin text-muted-foreground" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h2 className="text-2xl font-semibold flex items-center gap-2">
            <Smartphone className="w-6 h-6" />
            Mobile Audit Reports
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            Review audit submissions from your stores
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <Calendar className="w-4 h-4 text-muted-foreground" />
            <Input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              className="w-auto"
            />
          </div>
          <Button variant="outline" size="sm" onClick={fetchAuditResults}>
            <RefreshCw className="w-4 h-4 mr-2" />
            Refresh
          </Button>
          <PdfDownloadButton
            endpoint="/head/export-audit-pdf"
            filename={`ValuePlus_AuditReport_${selectedDate}.pdf`}
            label="PDF"
            testId="head-audit-pdf-btn"
          />
        </div>
      </div>

      {/* Stats Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Total Stores</CardDescription>
            <CardTitle className="text-2xl">{stats.totalTasks}</CardTitle>
          </CardHeader>
        </Card>
        <Card className="border-green-200 bg-green-50">
          <CardHeader className="pb-2">
            <CardDescription className="text-green-700">Verified</CardDescription>
            <CardTitle className="text-2xl text-green-700">{stats.completed}</CardTitle>
          </CardHeader>
        </Card>
        <Card className={stats.reviewNeeded > 0 ? "border-red-300 bg-red-50 animate-pulse" : ""}>
          <CardHeader className="pb-2">
            <CardDescription className={stats.reviewNeeded > 0 ? "text-red-700 font-semibold" : ""}>
              Needs Review
            </CardDescription>
            <CardTitle className={`text-2xl ${stats.reviewNeeded > 0 ? "text-red-700" : ""}`}>
              {stats.reviewNeeded}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Pending</CardDescription>
            <CardTitle className="text-2xl text-yellow-600">{stats.pending}</CardTitle>
          </CardHeader>
        </Card>
      </div>

      {/* Audit Results */}
      {auditResults.length === 0 ? (
        <Card className="border-dashed">
          <CardContent className="py-12 text-center">
            <Smartphone className="w-12 h-12 mx-auto text-muted-foreground mb-3" />
            <p className="text-muted-foreground">No mobile audit data for this date</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {sortedResults.map((task) => {
            const statusInfo = getStatusInfo(task);
            const needsAttention = hasIssues(task);
            
            return (
              <Card 
                key={task.id} 
                className={`transition-all ${
                  needsAttention 
                    ? 'border-red-300 bg-red-50 shadow-md' 
                    : task.status === 'completed' 
                      ? 'border-green-200 bg-green-50' 
                      : ''
                }`}
              >
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <Store className="w-5 h-5 text-muted-foreground" />
                      <div>
                        <CardTitle className="text-lg">{task.storeName}</CardTitle>
                        <CardDescription>{task.storeId}</CardDescription>
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {needsAttention && (
                        <span className="flex items-center gap-1 px-3 py-1 rounded-full bg-red-100 text-red-700 text-sm font-medium animate-pulse">
                          <AlertTriangle className="w-4 h-4" />
                          Review Required
                        </span>
                      )}
                      {task.status === 'completed' && !needsAttention && (
                        <span className="flex items-center gap-1 px-3 py-1 rounded-full bg-green-100 text-green-700 text-sm font-medium">
                          <CheckCircle className="w-4 h-4" />
                          Verified
                        </span>
                      )}
                      {task.status === 'pending' && (
                        <span className="px-3 py-1 rounded-full bg-gray-100 text-gray-700 text-sm">
                          Pending
                        </span>
                      )}
                      {task.status === 'partial' && !needsAttention && (
                        <span className="px-3 py-1 rounded-full bg-yellow-100 text-yellow-700 text-sm">
                          In Progress ({statusInfo.total}/3)
                        </span>
                      )}
                    </div>
                  </div>
                </CardHeader>
                <CardContent>
                  <div className="space-y-3">
                    {task.assignedMobiles.map((mobile, idx) => {
                      const submission = task.submittedImages?.find(s => s.mobileId === mobile.id);
                      const verification = submission?.verification || submission?.verificationResult;
                      const verificationStatus = verification?.status || submission?.verificationStatus;
                      const isFailed = verificationStatus === 'failed';
                      const isReview = verificationStatus === 'needs_review' || verificationStatus === 'review_needed';
                      const isVerified = verificationStatus === 'verified';
                      
                      return (
                        <div 
                          key={mobile.id}
                          className={`flex items-center justify-between p-3 rounded-lg border ${
                            isFailed ? 'bg-red-100 border-red-300' :
                            isReview ? 'bg-yellow-100 border-yellow-300' :
                            isVerified ? 'bg-green-50 border-green-200' :
                            'bg-secondary'
                          }`}
                        >
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-semibold px-2 py-0.5 rounded bg-primary/10 text-primary">
                                #{idx + 1}
                              </span>
                              <span className="font-medium truncate">{mobile.modelName}</span>
                            </div>
                            <div className="mt-1 font-mono text-sm text-muted-foreground">
                              SN: {mobile.serialNumber}
                            </div>
                            {(verification || verificationStatus) && (
                              <div className="mt-1 flex items-center gap-2 flex-wrap">
                                {isVerified && (
                                  <span className="flex items-center gap-1 text-xs text-green-700">
                                    <CheckCircle className="w-3 h-3" />
                                    Verified ({verification?.confidence <= 1 ? Math.round(verification?.confidence * 100) : Math.round(verification?.confidence || 0)}%)
                                  </span>
                                )}
                                {isFailed && (
                                  <span className="flex items-center gap-1 text-xs text-red-700 font-semibold">
                                    <XCircle className="w-3 h-3" />
                                    Serial NOT Found ({verification?.confidence <= 1 ? Math.round(verification?.confidence * 100) : Math.round(verification?.confidence || 0)}%)
                                  </span>
                                )}
                                {isReview && (
                                  <span className="flex items-center gap-1 text-xs text-yellow-700 font-semibold">
                                    <AlertTriangle className="w-3 h-3" />
                                    Needs Review ({verification?.confidence <= 1 ? Math.round(verification?.confidence * 100) : Math.round(verification?.confidence || 0)}%)
                                  </span>
                                )}
                                {(verification?.found_serials?.length > 0 || verification?.extracted_serial) && (
                                  <span className="text-xs text-muted-foreground">
                                    Found: {verification.found_serials?.join(', ') || verification.extracted_serial || 'N/A'}
                                  </span>
                                )}
                              </div>
                            )}
                          </div>
                          {submission?.imageUrl && (
                            <Button
                              size="sm"
                              variant={isFailed || isReview ? "destructive" : "outline"}
                              onClick={() => {
                                setSelectedImage(submission.imageUrl);
                                setSelectedAudit({ mobile, submission, task });
                              }}
                            >
                              <Eye className="w-4 h-4 mr-2" />
                              View Photo
                            </Button>
                          )}
                          {!submission && (
                            <span className="text-xs text-muted-foreground px-3 py-1 bg-gray-100 rounded">
                              Not Submitted
                            </span>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {/* Image View Dialog */}
      <Dialog open={!!selectedImage} onOpenChange={() => { setSelectedImage(null); setSelectedAudit(null); }}>
        <DialogContent className="max-w-4xl">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              {selectedAudit?.submission?.verification?.status === 'failed' && (
                <XCircle className="w-5 h-5 text-red-600" />
              )}
              {selectedAudit?.submission?.verification?.status === 'review_needed' && (
                <AlertTriangle className="w-5 h-5 text-yellow-600" />
              )}
              {selectedAudit?.submission?.verification?.status === 'verified' && (
                <CheckCircle className="w-5 h-5 text-green-600" />
              )}
              Audit Photo - {selectedAudit?.mobile?.modelName}
            </DialogTitle>
          </DialogHeader>
          
          {selectedAudit && (
            <div className="space-y-4">
              {/* Mobile Info */}
              <div className={`p-4 rounded-lg ${
                selectedAudit.submission?.verification?.status === 'failed' ? 'bg-red-100' :
                selectedAudit.submission?.verification?.status === 'review_needed' ? 'bg-yellow-100' :
                'bg-green-100'
              }`}>
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <span className="text-muted-foreground">Store:</span>
                    <span className="ml-2 font-medium">{selectedAudit.task?.storeName}</span>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Model:</span>
                    <span className="ml-2 font-medium">{selectedAudit.mobile?.modelName}</span>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Expected Serial:</span>
                    <span className="ml-2 font-mono font-bold">{selectedAudit.mobile?.serialNumber}</span>
                  </div>
                  <div>
                    <span className="text-muted-foreground">AI Confidence:</span>
                    <span className={`ml-2 font-bold ${
                      selectedAudit.submission?.verification?.confidence >= 70 ? 'text-green-700' :
                      selectedAudit.submission?.verification?.confidence >= 40 ? 'text-yellow-700' :
                      'text-red-700'
                    }`}>
                      {selectedAudit.submission?.verification?.confidence || 0}%
                    </span>
                  </div>
                </div>
                {selectedAudit.submission?.verification?.found_serials?.length > 0 && (
                  <div className="mt-3 pt-3 border-t">
                    <span className="text-sm text-muted-foreground">Serials found in image:</span>
                    <div className="mt-1 font-mono text-sm">
                      {selectedAudit.submission.verification.found_serials.join(', ') || 'None detected'}
                    </div>
                  </div>
                )}
                {selectedAudit.submission?.verification?.notes && (
                  <div className="mt-2 text-sm text-muted-foreground">
                    <span className="font-medium">AI Notes:</span> {selectedAudit.submission.verification.notes}
                  </div>
                )}
              </div>

              {/* Image */}
              <div className="flex justify-center bg-gray-100 rounded-lg p-4">
                <img
                  src={selectedImage}
                  alt="Audit submission"
                  className="max-h-[60vh] rounded-lg shadow-lg"
                />
              </div>

              {/* Submission Info */}
              <div className="text-xs text-muted-foreground text-center">
                Submitted: {selectedAudit.submission?.submittedAt ? 
                  format(new Date(selectedAudit.submission.submittedAt), 'PPpp') : 'N/A'}
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default HeadMobileAudit;
