import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { CheckCircle, Clock, Star, Store, AlertCircle } from 'lucide-react';

export const SubmissionAnalyticsCards = ({ analytics }) => (
  <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
    <Card data-testid="analytics-total-card">
      <CardHeader className="pb-2 pt-4 px-4">
        <CardDescription className="text-xs uppercase tracking-wider">Total Submissions</CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        <div className="text-2xl sm:text-3xl font-bold text-primary">{analytics?.total || 0}</div>
      </CardContent>
    </Card>
    <Card data-testid="analytics-approved-card">
      <CardHeader className="pb-2 pt-4 px-4">
        <CardDescription className="text-xs uppercase tracking-wider flex items-center">
          <CheckCircle className="w-3 h-3 mr-1 text-green-600" />Approved
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        <div className="text-2xl sm:text-3xl font-bold text-green-600">{analytics?.approved || 0}</div>
      </CardContent>
    </Card>
    <Card data-testid="analytics-pending-card">
      <CardHeader className="pb-2 pt-4 px-4">
        <CardDescription className="text-xs uppercase tracking-wider flex items-center">
          <Clock className="w-3 h-3 mr-1 text-yellow-600" />Pending
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        <div className="text-2xl sm:text-3xl font-bold text-yellow-600">{analytics?.pending || 0}</div>
      </CardContent>
    </Card>
    <Card data-testid="analytics-rating-card">
      <CardHeader className="pb-2 pt-4 px-4">
        <CardDescription className="text-xs uppercase tracking-wider flex items-center">
          <Star className="w-3 h-3 mr-1 text-yellow-500" />Avg Rating
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        <div className="text-2xl sm:text-3xl font-bold text-primary">{analytics?.averageRating || 0}</div>
      </CardContent>
    </Card>
  </div>
);

export const PendingStoresSection = ({ pendingStores, loadingStores, submissions, period }) => (
  <>
    {pendingStores.length > 0 && (
      <Card className="mb-6 border-orange-200 bg-orange-50/50" data-testid="pending-stores-card">
        <CardHeader className="pb-2 pt-4 px-4">
          <CardTitle className="text-sm font-semibold flex items-center gap-2 text-orange-700">
            <AlertCircle className="w-4 h-4" />
            Stores Pending Submission ({pendingStores.length})
            <span className="text-xs font-normal text-orange-600 ml-1">
              ({period === 'daily' ? 'Today' : 'Last 30 days'})
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent className="px-4 pb-4">
          <div className="flex flex-wrap gap-2">
            {pendingStores.map((store) => (
              <span
                key={store.storeId}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium bg-white border border-orange-200 text-orange-800 rounded-full"
                data-testid={`pending-store-${store.storeId}`}
              >
                <Store className="w-3 h-3" />
                {store.name || store.storeId}
              </span>
            ))}
          </div>
        </CardContent>
      </Card>
    )}
    {!loadingStores && pendingStores.length === 0 && submissions.length > 0 && (
      <Card className="mb-6 border-green-200 bg-green-50/50" data-testid="all-stores-submitted-card">
        <CardContent className="py-3 px-4">
          <p className="text-sm text-green-700 flex items-center gap-2">
            <CheckCircle className="w-4 h-4" />
            All assigned stores have submitted for {period === 'daily' ? 'today' : 'this month'}.
          </p>
        </CardContent>
      </Card>
    )}
  </>
);
