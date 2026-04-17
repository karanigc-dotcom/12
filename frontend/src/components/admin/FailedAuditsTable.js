import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { toast } from 'sonner';
import { CheckCircle, AlertTriangle, FileDown, Eye } from 'lucide-react';
import { useConfirm } from '@/hooks/useConfirm';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const formatDate = (dateStr) => {
  if (!dateStr) return 'N/A';
  try { return new Date(dateStr).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }); }
  catch (err) { return dateStr; }
};

const FailedAuditsTable = ({ failedAudits, onReview, onRefresh }) => {
  const { confirm, ConfirmDialog } = useConfirm();
  const handleExport = async () => {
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
    } catch (err) { toast.error('Failed to export report'); }
  };

  const handleApproveAll = async () => {
    const ok = await confirm(`Approve all ${failedAudits.failedAudits.length} audits?`, 'This will mark all unresolved audits as approved.');
    if (!ok) return;
    try {
      const r = await axios.post(`${API}/admin/failed-audits/approve-all`);
      toast.success(`${r.data.approved} audits approved`);
      onRefresh?.();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
  };

  return (
  <>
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
              <Button variant="outline" size="sm" onClick={handleExport} data-testid="export-failed-audits">
                <FileDown className="w-4 h-4 mr-2" />Export
              </Button>
              <Button size="sm" className="bg-green-600 hover:bg-green-700" data-testid="approve-all-audits" onClick={handleApproveAll}>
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
                  <tr key={audit.id} className="border-b hover:bg-red-50/50 cursor-pointer" onClick={() => onReview(audit)}>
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
                          {audit.foundSerials.slice(0, 3).map((serial) => (
                            <div key={serial} className="font-mono text-xs bg-yellow-50 px-2 py-0.5 rounded">{serial}</div>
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
                      <Button size="sm" variant="outline" onClick={() => onReview(audit)}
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
    <ConfirmDialog />
  </>
  );
};

export default FailedAuditsTable;
