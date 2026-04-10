import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { CheckCircle, XCircle, AlertCircle, Package } from 'lucide-react';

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

const TodayAuditTable = ({ auditResults }) => (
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
);

export default TodayAuditTable;
