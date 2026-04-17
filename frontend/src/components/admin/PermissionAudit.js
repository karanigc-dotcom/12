import { useQuery } from '@tanstack/react-query';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { useState, useMemo } from 'react';
import { Users, Shield, Store, AlertTriangle, Search } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const ROLE_LABELS = {
  admin: 'Admin', power_user: 'Power User', head: 'Retail Head',
  head_mobile: 'Head (Mobile)', head_marketing: 'Head (Marketing)', head_accounts: 'Head (Accounts)',
  manager: 'Manager', manager_mobile: 'Manager (Mobile)', manager_accounts: 'Manager (Accounts)',
  promoter_incharge: 'Promoter Incharge', crm: 'CRM',
};

const ROLE_COLORS = {
  admin: 'bg-red-100 text-red-700', power_user: 'bg-purple-100 text-purple-700',
  head: 'bg-blue-100 text-blue-700', manager: 'bg-green-100 text-green-700',
  promoter_incharge: 'bg-yellow-100 text-yellow-700', crm: 'bg-gray-100 text-gray-700',
};

const UserRow = ({ user }) => {
  const color = ROLE_COLORS[user.role] || ROLE_COLORS[user.role?.split('_')[0]] || 'bg-gray-100 text-gray-700';
  return (
    <tr className="border-b hover:bg-muted/30" data-testid={`user-row-${user.id}`}>
      <td className="py-2.5 px-3 text-sm font-medium">{user.email}</td>
      <td className="py-2.5 px-3"><Badge variant="secondary" className={`text-[10px] ${color}`}>{ROLE_LABELS[user.role] || user.role}</Badge></td>
      <td className="py-2.5 px-3 text-sm font-mono">{user.storeCount ?? 0}</td>
      <td className="py-2.5 px-3 text-xs text-muted-foreground max-w-xs truncate">
        {user.access || user.stores?.map(s => s.storeName || s.storeId).join(', ') || '\u2014'}
      </td>
    </tr>
  );
};

const PermissionAudit = () => {
  const [search, setSearch] = useState('');
  const [tab, setTab] = useState('overview');

  const { data, isLoading } = useQuery({
    queryKey: ['admin', 'permission-audit'],
    queryFn: async () => {
      const { data } = await axios.get(`${API}/admin/permission-audit`);
      return data;
    },
    staleTime: 60_000,
  });

  const allUsers = useMemo(() => {
    if (!data?.roleGroups) return [];
    return [
      ...data.roleGroups.admins,
      ...data.roleGroups.power_users,
      ...data.roleGroups.heads,
      ...data.roleGroups.managers,
      ...data.roleGroups.promoter_incharges,
      ...data.roleGroups.crm,
    ].filter(u => !search || u.email?.toLowerCase().includes(search.toLowerCase()));
  }, [data, search]);

  if (isLoading) return <div className="text-center py-12 text-muted-foreground">Loading permission audit...</div>;
  if (!data) return <div className="text-center py-12 text-muted-foreground">Failed to load data</div>;

  const { summary, anomalies = [], totalUsers, totalStores } = data;

  return (
    <div className="space-y-5" data-testid="permission-audit">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold">Permission Audit</h2>
          <p className="text-sm text-muted-foreground">{totalUsers} users across {totalStores} stores</p>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3" data-testid="audit-summary-cards">
        {[
          { label: 'Admins', count: summary.admins, icon: Shield, color: 'text-red-600' },
          { label: 'Power Users', count: summary.powerUsers, icon: Users, color: 'text-purple-600' },
          { label: 'Retail Heads', count: summary.heads, icon: Users, color: 'text-blue-600' },
          { label: 'Managers', count: summary.managers, icon: Store, color: 'text-green-600' },
          { label: 'Incharges', count: summary.promoterIncharges, icon: Users, color: 'text-yellow-600' },
          { label: 'CRM', count: summary.crm, icon: Users, color: 'text-gray-600' },
        ].map(c => {
          const Icon = c.icon;
          return (
            <Card key={c.label}>
              <CardContent className="pt-3 pb-3">
                <div className="flex items-center gap-1.5 mb-1"><Icon className={`w-3.5 h-3.5 ${c.color}`} />
                  <span className="text-[10px] uppercase font-semibold text-muted-foreground">{c.label}</span></div>
                <p className="text-2xl font-bold">{c.count}</p>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Anomalies */}
      {anomalies.length > 0 && (
        <Card className="border-yellow-200 bg-yellow-50/30" data-testid="anomalies-card">
          <CardHeader className="pb-2">
            <CardTitle className="text-base flex items-center gap-2"><AlertTriangle className="w-4 h-4 text-yellow-600" />Access Anomalies ({anomalies.length})</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {anomalies.map((a, i) => (
                <div key={i} className="text-sm p-2 bg-white rounded border border-yellow-100">
                  <Badge variant="outline" className="mr-2 text-[9px]">{a.type}</Badge>
                  {a.message}
                  {a.stores && <span className="text-xs text-muted-foreground ml-2">({a.stores.map(s => s.storeName || s.storeId).join(', ')})</span>}
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Tabs: Overview / By Role */}
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="grid w-full grid-cols-2 max-w-xs" data-testid="audit-tabs">
          <TabsTrigger value="overview">All Users</TabsTrigger>
          <TabsTrigger value="stores">Store Map</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="mt-4">
          <Card>
            <CardHeader className="pb-2">
              <div className="flex justify-between items-center">
                <CardTitle className="text-base">User Access Matrix</CardTitle>
                <div className="relative w-64">
                  <Search className="absolute left-2.5 top-2.5 w-4 h-4 text-muted-foreground" />
                  <Input placeholder="Search by email..." className="pl-9 h-9" value={search}
                    onChange={e => setSearch(e.target.value)} data-testid="audit-search" />
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="border-b bg-muted/50">
                    <th className="text-left py-2 px-3 text-xs font-semibold">Email</th>
                    <th className="text-left py-2 px-3 text-xs font-semibold">Role</th>
                    <th className="text-left py-2 px-3 text-xs font-semibold">Stores</th>
                    <th className="text-left py-2 px-3 text-xs font-semibold">Access Details</th>
                  </tr></thead>
                  <tbody>
                    {allUsers.map(u => <UserRow key={u.id} user={u} />)}
                    {allUsers.length === 0 && (
                      <tr><td colSpan={4} className="text-center py-8 text-muted-foreground">No users found</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="stores" className="mt-4">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Head-to-Store Mapping</CardTitle>
              <CardDescription className="text-xs">Shows which retail heads control which stores, with their managers</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                {data.roleGroups.heads.map(h => (
                  <div key={h.id} className="border rounded-lg p-3">
                    <div className="flex justify-between items-center mb-2">
                      <div>
                        <span className="font-medium text-sm">{h.email}</span>
                        <Badge variant="secondary" className="ml-2 text-[9px] bg-blue-100 text-blue-700">{ROLE_LABELS[h.role] || h.role}</Badge>
                      </div>
                      <span className="text-sm font-mono">{h.storeCount} stores</span>
                    </div>
                    {h.stores?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {h.stores.map(s => (
                          <span key={s.storeId} className="px-2 py-0.5 bg-muted rounded text-xs">{s.storeName || s.storeId}</span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                {data.roleGroups.heads.length === 0 && (
                  <div className="text-center py-8 text-muted-foreground text-sm">No retail heads found</div>
                )}
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
};

export default PermissionAudit;
