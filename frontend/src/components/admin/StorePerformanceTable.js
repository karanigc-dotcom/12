import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';

const StorePerformanceTable = ({ filteredStoreSummary }) => (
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
              <th className="text-left py-3 px-4 font-semibold text-sm">Retail Head</th>
              <th className="text-center py-3 px-4 font-semibold text-sm">Completed</th>
              <th className="text-center py-3 px-4 font-semibold text-sm">Total</th>
              <th className="text-center py-3 px-4 font-semibold text-sm">Completion Rate</th>
              <th className="text-center py-3 px-4 font-semibold text-sm">Approved</th>
              <th className="text-center py-3 px-4 font-semibold text-sm">Rejected</th>
              <th className="text-center py-3 px-4 font-semibold text-sm">Pending</th>
            </tr>
          </thead>
          <tbody>
            {filteredStoreSummary.map(([storeId, data]) => (
              <tr key={storeId} className="border-b border-border hover:bg-secondary" data-testid={`store-row-${storeId}`}>
                <td className="py-3 px-4">
                  <div className="font-medium">{data.storeName}</div>
                  <div className="text-xs text-muted-foreground">{storeId}</div>
                </td>
                <td className="py-3 px-4 text-sm text-muted-foreground">{data.retailHeadName}</td>
                <td className="text-center py-3 px-4">{data.completedTasks}</td>
                <td className="text-center py-3 px-4">{data.totalTasks}</td>
                <td className="text-center py-3 px-4">
                  <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                    data.completionRate >= 80 ? 'bg-green-100 text-green-800' :
                    data.completionRate >= 50 ? 'bg-yellow-100 text-yellow-800' :
                    'bg-red-100 text-red-800'
                  }`}>
                    {data.completionRate}%
                  </span>
                </td>
                <td className="text-center py-3 px-4">
                  <span className="text-green-600 font-medium">{data.approvedTasks}</span>
                </td>
                <td className="text-center py-3 px-4">
                  <span className="text-red-600 font-medium">{data.rejectedTasks}</span>
                </td>
                <td className="text-center py-3 px-4">
                  {data.pendingTasks > 0 ? (
                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-yellow-100 text-yellow-800">
                      {data.pendingTasks}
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

export default StorePerformanceTable;
