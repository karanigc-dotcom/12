import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { ShieldCheck, AlertTriangle, XCircle, Smartphone } from 'lucide-react';

const PERCENTAGE_COLOR = (pct) =>
  pct >= 80 ? 'text-green-600' : pct >= 50 ? 'text-yellow-600' : 'text-red-600';

const StatRow = ({ icon: Icon, iconColor, label, value, valueColor }) => (
  <div className="flex justify-between items-center">
    <span className="flex items-center text-gray-600">
      <Icon className={`w-4 h-4 mr-1 ${iconColor}`} />{label}
    </span>
    <span className={`font-medium ${valueColor}`}>{value}</span>
  </div>
);

const AuditPeriodCard = ({ title, data, bgClass, borderClass, titleColor, testId }) => (
  <div className={`p-4 ${bgClass} rounded-lg border ${borderClass}`}>
    <div className="flex items-center justify-between mb-3">
      <h3 className={`font-semibold ${titleColor}`}>{title}</h3>
      <span className={`text-2xl font-bold ${PERCENTAGE_COLOR(data.correctPercentage)}`} data-testid={testId}>
        {data.correctPercentage}%
      </span>
    </div>
    <div className="space-y-2 text-sm">
      <StatRow icon={ShieldCheck} iconColor="text-green-600" label="Verified" value={data.verifiedAudits} valueColor="text-green-700" />
      <StatRow icon={AlertTriangle} iconColor="text-yellow-600" label="Needs Review" value={data.needsReviewAudits} valueColor="text-yellow-700" />
      <StatRow icon={XCircle} iconColor="text-red-600" label="Failed" value={data.failedAudits} valueColor="text-red-700" />
      <div className={`pt-2 border-t ${borderClass}`}>
        <div className="flex justify-between items-center">
          <span className="text-gray-600">Total Audits</span>
          <span className={`font-semibold ${titleColor}`}>{data.totalAudits}</span>
        </div>
      </div>
    </div>
  </div>
);

export const AuditStatsPanel = ({ analytics }) => {
  if (!analytics) return null;
  return (
    <Card data-testid="mobile-audit-analytics-card">
      <CardHeader>
        <CardTitle className="text-lg flex items-center">
          <Smartphone className="w-5 h-5 mr-2 text-indigo-600" />Mobile Audit Analytics
        </CardTitle>
        <CardDescription>AI-verified serial number audit performance for your stores</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <AuditPeriodCard title="Weekly (Last 7 Days)" data={analytics.weekly}
            bgClass="bg-gradient-to-br from-indigo-50 to-purple-50" borderClass="border-indigo-100"
            titleColor="text-indigo-900" testId="weekly-audit-percentage" />
          <AuditPeriodCard title="Monthly (Last 30 Days)" data={analytics.monthly}
            bgClass="bg-gradient-to-br from-emerald-50 to-teal-50" borderClass="border-emerald-100"
            titleColor="text-emerald-900" testId="monthly-audit-percentage" />
        </div>
      </CardContent>
    </Card>
  );
};

const RATE_STYLE = (rate) =>
  rate >= 80 ? 'bg-green-100 text-green-800' : rate >= 50 ? 'bg-yellow-100 text-yellow-800' : 'bg-red-100 text-red-800';

export const StoreSummaryTable = ({ storeSummary, storeFilter }) => {
  const entries = storeFilter === 'all'
    ? Object.entries(storeSummary)
    : Object.entries(storeSummary).filter(([sid]) => sid === storeFilter);

  return (
    <Card data-testid="store-summary-card">
      <CardHeader>
        <CardTitle className="text-lg">Store-wise Performance Summary</CardTitle>
        <CardDescription>Detailed breakdown by store</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-3 px-4 font-semibold text-sm">Store</th>
                <th className="text-center py-3 px-4 font-semibold text-sm">Completed</th>
                <th className="text-center py-3 px-4 font-semibold text-sm">Total</th>
                <th className="text-center py-3 px-4 font-semibold text-sm">Completion Rate</th>
                <th className="text-center py-3 px-4 font-semibold text-sm">On Time</th>
                <th className="text-center py-3 px-4 font-semibold text-sm">Pending Reviews</th>
              </tr>
            </thead>
            <tbody>
              {entries.map(([storeId, data]) => (
                <tr key={storeId} className="border-b border-border hover:bg-secondary" data-testid={`store-row-${storeId}`}>
                  <td className="py-3 px-4">
                    <div className="font-medium">{data.storeName}</div>
                    <div className="text-xs text-muted-foreground">{storeId}</div>
                  </td>
                  <td className="text-center py-3 px-4">{data.completedTasks}</td>
                  <td className="text-center py-3 px-4">{data.totalTasks}</td>
                  <td className="text-center py-3 px-4">
                    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${RATE_STYLE(data.completionRate)}`}>
                      {data.completionRate}%
                    </span>
                  </td>
                  <td className="text-center py-3 px-4">{data.onTimeSubmissions}</td>
                  <td className="text-center py-3 px-4">
                    {data.pendingReviews > 0 ? (
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-yellow-100 text-yellow-800">
                        {data.pendingReviews}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">0</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
};
