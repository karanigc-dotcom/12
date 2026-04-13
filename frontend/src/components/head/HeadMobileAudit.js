import { useState, useEffect, useMemo } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { Smartphone, CheckCircle, RefreshCw, Calendar } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { format } from 'date-fns';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';
import { AuditStoreCard, AuditImageDialog } from './AuditSubComponents';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const getVerificationStatus = (s) =>
  s?.verification?.status || s?.verificationResult?.status || s?.verificationStatus;

const hasIssues = (task) =>
  (task.submittedImages || []).some(s => {
    const st = getVerificationStatus(s);
    return st === 'failed' || st === 'needs_review' || st === 'review_needed';
  });

const HeadMobileAudit = () => {
  const [auditResults, setAuditResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedDate, setSelectedDate] = useState(format(new Date(), 'yyyy-MM-dd'));
  const [selectedImage, setSelectedImage] = useState(null);
  const [selectedAudit, setSelectedAudit] = useState(null);

  useEffect(() => { fetchAuditResults(); }, [selectedDate]);

  const fetchAuditResults = async () => {
    try {
      setLoading(true);
      const response = await axios.get(`${API}/head/mobile-audit-results?date=${selectedDate}`);
      setAuditResults(response.data);
    } catch { toast.error('Failed to load audit data'); }
    finally { setLoading(false); }
  };

  const stats = useMemo(() => {
    let completed = 0, reviewNeeded = 0, pending = 0;
    auditResults.forEach(task => {
      if (task.status === 'completed') completed++;
      else if (task.status === 'review_needed' || hasIssues(task)) reviewNeeded++;
      else pending++;
    });
    return { totalTasks: auditResults.length, completed, reviewNeeded, pending };
  }, [auditResults]);

  const sortedResults = useMemo(() =>
    [...auditResults].sort((a, b) => {
      const ai = hasIssues(a) || a.status === 'review_needed';
      const bi = hasIssues(b) || b.status === 'review_needed';
      if (ai && !bi) return -1;
      if (!ai && bi) return 1;
      return (a.storeName || '').localeCompare(b.storeName || '');
    }), [auditResults]);

  const handleViewPhoto = (imageUrl, auditData) => {
    setSelectedImage(imageUrl);
    setSelectedAudit(auditData);
  };

  if (loading) return <div className="flex items-center justify-center py-12"><RefreshCw className="w-6 h-6 animate-spin text-muted-foreground" /></div>;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h2 className="text-2xl font-semibold flex items-center gap-2"><Smartphone className="w-6 h-6" />Mobile Audit Reports</h2>
          <p className="text-sm text-muted-foreground mt-1">Review audit submissions from your stores</p>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <Calendar className="w-4 h-4 text-muted-foreground" />
            <Input type="date" value={selectedDate} onChange={(e) => setSelectedDate(e.target.value)} className="w-auto" />
          </div>
          <Button variant="outline" size="sm" onClick={fetchAuditResults}><RefreshCw className="w-4 h-4 mr-2" />Refresh</Button>
          <PdfDownloadButton endpoint="/head/export-audit-pdf" filename={`ValuePlus_AuditReport_${selectedDate}.pdf`} label="PDF" testId="head-audit-pdf-btn" />
        </div>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card><CardHeader className="pb-2"><CardDescription>Total Stores</CardDescription><CardTitle className="text-2xl">{stats.totalTasks}</CardTitle></CardHeader></Card>
        <Card className="border-green-200 bg-green-50"><CardHeader className="pb-2"><CardDescription className="text-green-700">Verified</CardDescription><CardTitle className="text-2xl text-green-700">{stats.completed}</CardTitle></CardHeader></Card>
        <Card className={stats.reviewNeeded > 0 ? 'border-red-300 bg-red-50 animate-pulse' : ''}>
          <CardHeader className="pb-2">
            <CardDescription className={stats.reviewNeeded > 0 ? 'text-red-700 font-semibold' : ''}>Needs Review</CardDescription>
            <CardTitle className={`text-2xl ${stats.reviewNeeded > 0 ? 'text-red-700' : ''}`}>{stats.reviewNeeded}</CardTitle>
          </CardHeader>
        </Card>
        <Card><CardHeader className="pb-2"><CardDescription>Pending</CardDescription><CardTitle className="text-2xl text-yellow-600">{stats.pending}</CardTitle></CardHeader></Card>
      </div>

      {/* Results */}
      {auditResults.length === 0 ? (
        <Card className="border-dashed">
          <CardContent className="py-12 text-center">
            <Smartphone className="w-12 h-12 mx-auto text-muted-foreground mb-3" />
            <p className="text-muted-foreground">No mobile audit data for this date</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {sortedResults.map(task => <AuditStoreCard key={task.id} task={task} onViewPhoto={handleViewPhoto} />)}
        </div>
      )}

      <AuditImageDialog selectedImage={selectedImage} selectedAudit={selectedAudit}
        onClose={() => { setSelectedImage(null); setSelectedAudit(null); }} />
    </div>
  );
};

export default HeadMobileAudit;
