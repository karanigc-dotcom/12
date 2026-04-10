import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';

const AuditStatsCards = ({ stats, unresolvedCount }) => {
  if (!stats) return null;
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-4">
      <Card>
        <CardHeader className="pb-2"><CardDescription>Today's Inventory</CardDescription>
          <CardTitle className="text-3xl text-primary">{stats.totalInventoryItems || 0}</CardTitle>
        </CardHeader>
        <CardContent><p className="text-xs text-muted-foreground">Total phones in stock</p></CardContent>
      </Card>
      <Card>
        <CardHeader className="pb-2"><CardDescription>Audit Tasks</CardDescription>
          <CardTitle className="text-3xl">{stats.auditStats?.total || 0}</CardTitle>
        </CardHeader>
        <CardContent><p className="text-xs text-muted-foreground">Stores with audit tasks</p></CardContent>
      </Card>
      <Card>
        <CardHeader className="pb-2"><CardDescription>Completed</CardDescription>
          <CardTitle className="text-3xl text-green-600">{stats.auditStats?.completed || 0}</CardTitle>
        </CardHeader>
        <CardContent><p className="text-xs text-muted-foreground">All 3 photos submitted</p></CardContent>
      </Card>
      <Card className={stats.auditStats?.partial > 0 ? 'border-blue-200 bg-blue-50/50' : ''}>
        <CardHeader className="pb-2">
          <CardDescription className={stats.auditStats?.partial > 0 ? 'text-blue-600' : ''}>In Progress</CardDescription>
          <CardTitle className={`text-3xl ${stats.auditStats?.partial > 0 ? 'text-blue-600' : ''}`}>{stats.auditStats?.partial || 0}</CardTitle>
        </CardHeader>
        <CardContent><p className="text-xs text-muted-foreground">Partially submitted</p></CardContent>
      </Card>
      <Card>
        <CardHeader className="pb-2"><CardDescription>Pending</CardDescription>
          <CardTitle className="text-3xl text-yellow-600">{stats.auditStats?.pending || 0}</CardTitle>
        </CardHeader>
        <CardContent><p className="text-xs text-muted-foreground">Not started yet</p></CardContent>
      </Card>
      <Card className="border-red-200 bg-red-50/50">
        <CardHeader className="pb-2"><CardDescription className="text-red-600">Unresolved Failed</CardDescription>
          <CardTitle className="text-3xl text-red-600">{unresolvedCount || 0}</CardTitle>
        </CardHeader>
        <CardContent><p className="text-xs text-red-500">Needs action</p></CardContent>
      </Card>
    </div>
  );
};

export default AuditStatsCards;
