import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Smartphone, ShieldCheck, AlertTriangle, XCircle } from 'lucide-react';

const PeriodBlock = ({ title, data, bgClass, borderClass, titleColor, testId }) => (
  <div className={`p-4 ${bgClass} rounded-lg border ${borderClass}`}>
    <div className="flex items-center justify-between mb-3">
      <h3 className={`font-semibold ${titleColor}`}>{title}</h3>
      <span className={`text-2xl font-bold ${
        data.correctPercentage >= 80 ? 'text-green-600' :
        data.correctPercentage >= 50 ? 'text-yellow-600' : 'text-red-600'
      }`} data-testid={testId}>
        {data.correctPercentage}%
      </span>
    </div>
    <div className="space-y-2 text-sm">
      <div className="flex justify-between items-center">
        <span className="flex items-center text-gray-600"><ShieldCheck className="w-4 h-4 mr-1 text-green-600" />Verified</span>
        <span className="font-medium text-green-700">{data.verifiedAudits}</span>
      </div>
      <div className="flex justify-between items-center">
        <span className="flex items-center text-gray-600"><AlertTriangle className="w-4 h-4 mr-1 text-yellow-600" />Needs Review</span>
        <span className="font-medium text-yellow-700">{data.needsReviewAudits}</span>
      </div>
      <div className="flex justify-between items-center">
        <span className="flex items-center text-gray-600"><XCircle className="w-4 h-4 mr-1 text-red-600" />Failed</span>
        <span className="font-medium text-red-700">{data.failedAudits}</span>
      </div>
      <div className={`pt-2 border-t ${borderClass}`}>
        <div className="flex justify-between items-center">
          <span className="text-gray-600">Total Audits</span>
          <span className={`font-semibold ${titleColor}`}>{data.totalAudits}</span>
        </div>
      </div>
    </div>
  </div>
);

const MobileAuditAnalyticsCard = ({ mobileAuditAnalytics }) => {
  if (!mobileAuditAnalytics) return null;

  return (
    <Card data-testid="mobile-audit-analytics-card">
      <CardHeader>
        <CardTitle className="text-lg flex items-center">
          <Smartphone className="w-5 h-5 mr-2 text-indigo-600" />
          Mobile Audit Analytics
        </CardTitle>
        <CardDescription>AI-verified serial number audit performance</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <PeriodBlock
            title="Weekly (Last 7 Days)"
            data={mobileAuditAnalytics.weekly}
            bgClass="bg-gradient-to-br from-indigo-50 to-purple-50"
            borderClass="border-indigo-100"
            titleColor="text-indigo-900"
            testId="weekly-audit-percentage"
          />
          <PeriodBlock
            title="Monthly (Last 30 Days)"
            data={mobileAuditAnalytics.monthly}
            bgClass="bg-gradient-to-br from-emerald-50 to-teal-50"
            borderClass="border-emerald-100"
            titleColor="text-emerald-900"
            testId="monthly-audit-percentage"
          />
        </div>
      </CardContent>
    </Card>
  );
};

export default MobileAuditAnalyticsCard;
