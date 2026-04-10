import { Card, CardContent, CardDescription, CardHeader } from '@/components/ui/card';
import { Store, CheckCircle, XCircle, Clock } from 'lucide-react';

const AnalyticsSummaryCards = ({ analytics }) => (
  <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
    <Card data-testid="total-submissions-card">
      <CardHeader className="pb-3">
        <CardDescription className="text-xs uppercase tracking-wider flex items-center">
          <Store className="w-4 h-4 mr-1 text-blue-600" /> Total Submissions
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="text-4xl font-bold text-blue-600">{analytics.totalSubmissions}</div>
      </CardContent>
    </Card>
    <Card data-testid="approved-submissions-card">
      <CardHeader className="pb-3">
        <CardDescription className="text-xs uppercase tracking-wider flex items-center">
          <CheckCircle className="w-4 h-4 mr-1 text-green-600" /> Approved
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="text-4xl font-bold text-green-600">{analytics.approvedSubmissions}</div>
      </CardContent>
    </Card>
    <Card data-testid="rejected-submissions-card">
      <CardHeader className="pb-3">
        <CardDescription className="text-xs uppercase tracking-wider flex items-center">
          <XCircle className="w-4 h-4 mr-1 text-red-600" /> Rejected
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="text-4xl font-bold text-red-600">{analytics.rejectedSubmissions}</div>
      </CardContent>
    </Card>
    <Card data-testid="pending-submissions-card">
      <CardHeader className="pb-3">
        <CardDescription className="text-xs uppercase tracking-wider flex items-center">
          <Clock className="w-4 h-4 mr-1 text-yellow-600" /> Pending
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="text-4xl font-bold text-yellow-600">{analytics.pendingSubmissions}</div>
      </CardContent>
    </Card>
  </div>
);

export default AnalyticsSummaryCards;
