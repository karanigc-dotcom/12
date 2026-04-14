import { useState, useEffect } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { Upload, RefreshCw, AlertTriangle, CloudDownload, Plug } from 'lucide-react';
import AuditUploadDialog from './AuditUploadDialog';
import AuditStatsCards from './AuditStatsCards';
import TodayAuditTable from './TodayAuditTable';
import FailedAuditsTable from './FailedAuditsTable';
import AdminAuditReviewDialog from './AdminAuditReviewDialog';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const MobileInventoryManagement = () => {
  const [stats, setStats] = useState(null);
  const [auditResults, setAuditResults] = useState([]);
  const [failedAudits, setFailedAudits] = useState({ failedAudits: [], stats: {} });
  const [loading, setLoading] = useState(true);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [activeTab, setActiveTab] = useState('today');
  const [selectedAudit, setSelectedAudit] = useState(null);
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
      devLog('Failed to load mobile inventory data:', error.message);
    } finally { setLoading(false); }
  };

  const handleSapTest = async () => {
    setSapTesting(true);
    try {
      const res = await axios.post(`${API}/admin/sap/test-connection`);
      if (res.data.connected) toast.success(`SAP connected: ${res.data.message}`);
      else toast.error(`SAP connection failed: ${res.data.error}`);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'SAP test failed');
    } finally { setSapTesting(false); }
  };

  const handleSapSync = async () => {
    setSapSyncing(true);
    try {
      const res = await axios.post(`${API}/admin/sap/sync`);
      if (res.data.success) { toast.success(`${res.data.message}`); fetchData(); }
      else toast.error(res.data.message || 'SAP sync failed');
    } catch (e) {
      toast.error(e.response?.data?.detail || 'SAP sync failed');
    } finally { setSapSyncing(false); }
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
          <PdfDownloadButton
            endpoint="/admin/export-audit-pdf"
            filename={`ValuePlus_AuditReport_${new Date().toISOString().split('T')[0]}.pdf`}
            label="PDF Report"
            testId="audit-pdf-btn"
          />
          <Button className="btn-primary" onClick={() => setUploadOpen(true)} data-testid="upload-inventory-button">
            <Upload className="w-4 h-4 mr-2" />Upload Stock Sheet
          </Button>
        </div>
      </div>

      <AuditStatsCards stats={stats} unresolvedCount={failedAudits.stats?.totalUnresolved} />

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

      {activeTab === 'today' && <TodayAuditTable auditResults={auditResults} />}
      {activeTab === 'failed' && (
        <FailedAuditsTable failedAudits={failedAudits} onReview={setSelectedAudit} onRefresh={fetchData} />
      )}

      <AdminAuditReviewDialog audit={selectedAudit} onClose={() => setSelectedAudit(null)} onReviewComplete={fetchData} />
      <AuditUploadDialog open={uploadOpen} onOpenChange={setUploadOpen} onUploadComplete={fetchData} />
    </div>
  );
};

export default MobileInventoryManagement;
