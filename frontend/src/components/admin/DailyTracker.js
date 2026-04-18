import { useState, Fragment } from 'react';
import axios from 'axios';
import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import {
  Users, CheckCircle, XCircle, Clock, ChevronDown, ChevronUp,
  Smartphone, ShieldCheck, RefreshCw, Calendar
} from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const StatusDot = ({ ok }) => (
  <span className={`inline-block w-2.5 h-2.5 rounded-full ${ok ? 'bg-green-500' : 'bg-red-400'}`} />
);

const CompletionBar = ({ done, total }) => {
  const pct = total > 0 ? Math.round((done / total) * 100) : 0;
  const color = pct === 100 ? 'bg-green-500' : pct >= 50 ? 'bg-yellow-500' : 'bg-red-500';
  return (
    <div className="flex items-center gap-2">
      <div className="w-16 bg-gray-200 rounded-full h-2">
        <div className={`${color} h-2 rounded-full transition-all`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs font-medium">{done}/{total}</span>
    </div>
  );
};

const DailyTracker = ({ apiPrefix = '/api/admin' }) => {
  const [selectedDate, setSelectedDate] = useState('');
  const [expandedHead, setExpandedHead] = useState(null);

  const base = apiPrefix;
  const { data, isLoading: loading, error, refetch: fetchData } = useQuery({
    queryKey: ['daily-tracker', apiPrefix, selectedDate],
    queryFn: async () => {
      const params = selectedDate ? `?date=${selectedDate}` : '';
      const { data } = await axios.get(`${base}/daily-tracker${params}`);
      return data;
    },
    staleTime: 20_000,
    retry: 2,
  });

  if (loading && !data) return <div className="text-center py-12 text-muted-foreground">Loading tracker...</div>;
  if (error || !data) return (
    <div className="text-center py-12">
      <p className="text-red-500 mb-2">Failed to load daily tracker</p>
      <p className="text-xs text-muted-foreground mb-3">{error?.response?.data?.detail || error?.message || 'Server may be busy'}</p>
      <Button variant="outline" size="sm" onClick={() => fetchData()}>Retry</Button>
    </div>
  );

  const heads = data.heads || [];
  const totals = data.totals || {};
  const totalStores = totals.totalStores ?? 0;
  const totalManagers = totals.totalManagers ?? 0;
  const totalSubmitted = totals.submittedStores ?? 0;
  const totalAuditDone = totals.auditDone ?? 0;
  const totalAttDone = totals.attendanceDone ?? 0;
  const mgrBreakdown = [
    totals.retailManagers ? `${totals.retailManagers} retail` : null,
    totals.mobileManagers ? `${totals.mobileManagers} mobile` : null,
    totals.accountsManagers ? `${totals.accountsManagers} accounts` : null,
  ].filter(Boolean).join(' · ');

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h2 className="text-xl font-bold" data-testid="tracker-title">Daily Task Tracker</h2>
          <p className="text-sm text-muted-foreground">{data.date} &middot; {data.expectedTasks} tasks expected per store</p>
        </div>
        <div className="flex items-center gap-2">
          <Input type="date" value={selectedDate} onChange={e => setSelectedDate(e.target.value)}
            className="w-40 h-8 text-xs" data-testid="tracker-date-picker" />
          <Button variant="outline" size="sm" onClick={fetchData} data-testid="tracker-refresh">
            <RefreshCw className="w-3.5 h-3.5" />
          </Button>
        </div>
      </div>

      {/* Global Summary */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
        <Card className="border-none bg-blue-50">
          <CardContent className="p-3 text-center">
            <div className="text-2xl font-bold text-blue-600">{totalStores}</div>
            <div className="text-[9px] uppercase text-muted-foreground">Total Stores</div>
          </CardContent>
        </Card>
        <Card className="border-none bg-indigo-50">
          <CardContent className="p-3 text-center">
            <div className="text-2xl font-bold text-indigo-600">{totalManagers}</div>
            <div className="text-[9px] uppercase text-muted-foreground">Total Managers</div>
            {mgrBreakdown && <div className="text-[9px] text-muted-foreground mt-0.5" data-testid="mgr-breakdown">{mgrBreakdown}</div>}
          </CardContent>
        </Card>
        <Card className={`border-none ${totalSubmitted === totalStores ? 'bg-green-50' : 'bg-yellow-50'}`}>
          <CardContent className="p-3 text-center">
            <div className={`text-2xl font-bold ${totalSubmitted === totalStores ? 'text-green-600' : 'text-yellow-600'}`}>
              {totalSubmitted}/{totalStores}
            </div>
            <div className="text-[9px] uppercase text-muted-foreground">Stores Submitted</div>
          </CardContent>
        </Card>
        <Card className={`border-none ${totalAuditDone === totalStores ? 'bg-green-50' : 'bg-orange-50'}`}>
          <CardContent className="p-3 text-center">
            <div className={`text-2xl font-bold ${totalAuditDone === totalStores ? 'text-green-600' : 'text-orange-600'}`}>
              {totalAuditDone}/{totalStores}
            </div>
            <div className="text-[9px] uppercase text-muted-foreground">Audits Done</div>
          </CardContent>
        </Card>
        <Card className={`border-none ${totalAttDone === totalStores ? 'bg-green-50' : 'bg-purple-50'}`}>
          <CardContent className="p-3 text-center">
            <div className={`text-2xl font-bold ${totalAttDone === totalStores ? 'text-green-600' : 'text-purple-600'}`}>
              {totalAttDone}/{totalStores}
            </div>
            <div className="text-[9px] uppercase text-muted-foreground">Attendance</div>
          </CardContent>
        </Card>
      </div>

      {/* Head-wise Table */}
      {heads.length === 0 ? (
        <Card><CardContent className="py-8 text-center text-muted-foreground">No retail heads found</CardContent></Card>
      ) : (
        <Card data-testid="tracker-table">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Head-wise Breakdown</CardTitle>
            <CardDescription>Click a row to see store-level details</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b bg-muted/40">
                    <th className="text-left py-2.5 px-4 font-medium">Head</th>
                    <th className="text-center py-2.5 px-3 font-medium">Stores</th>
                    <th className="text-center py-2.5 px-3 font-medium">Submissions</th>
                    <th className="text-center py-2.5 px-3 font-medium">Audit</th>
                    <th className="text-center py-2.5 px-3 font-medium">Attendance</th>
                    <th className="text-left py-2.5 px-3 font-medium">Pending</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {heads.map((head) => {
                    const isExpanded = expandedHead === head.retailHeadId;
                    const allDone = head.pendingStores === 0 && head.auditDone === head.totalStores && head.attendanceDone === head.totalStores;
                    return (
                      <Fragment key={head.retailHeadId}>
                        <tr className={`cursor-pointer hover:bg-muted/30 transition-colors ${allDone ? 'bg-green-50/50' : ''}`}
                          onClick={() => setExpandedHead(isExpanded ? null : head.retailHeadId)}
                          data-testid={`tracker-head-${head.retailHeadId}`}>
                          <td className="py-2.5 px-4">
                            <div className="flex items-center gap-2">
                              {isExpanded ? <ChevronUp className="w-4 h-4 text-muted-foreground" /> : <ChevronDown className="w-4 h-4 text-muted-foreground" />}
                              <div>
                                <div className="font-medium">{head.retailHeadEmail}</div>
                                <div className="text-[10px] text-muted-foreground">
                                  <span className="inline-block px-1.5 py-0.5 rounded bg-primary/10 text-primary font-medium mr-1">{head.headType || 'Retail Head'}</span>
                                  {head.totalStores} stores, {head.totalManagers} managers
                                </div>
                              </div>
                            </div>
                          </td>
                          <td className="text-center py-2.5 px-3">{head.totalStores}</td>
                          <td className="text-center py-2.5 px-3">
                            <CompletionBar done={head.submittedStores} total={head.totalStores} />
                          </td>
                          <td className="text-center py-2.5 px-3">
                            <CompletionBar done={head.auditDone} total={head.totalStores} />
                          </td>
                          <td className="text-center py-2.5 px-3">
                            <CompletionBar done={head.attendanceDone} total={head.totalStores} />
                          </td>
                          <td className="py-2.5 px-3">
                            {head.pendingStores > 0 ? (
                              <div className="flex flex-wrap gap-1">
                                {head.pendingNames.slice(0, 3).map(name => (
                                  <Badge key={name} variant="outline" className="text-[10px] bg-red-50 text-red-700 border-red-200">
                                    {name.split('@')[0]}
                                  </Badge>
                                ))}
                                {head.pendingNames.length > 3 && (
                                  <Badge variant="outline" className="text-[10px]">+{head.pendingNames.length - 3}</Badge>
                                )}
                              </div>
                            ) : (
                              <span className="text-green-600 text-xs flex items-center gap-1"><CheckCircle className="w-3 h-3" />All done</span>
                            )}
                          </td>
                        </tr>
                        {/* Expanded Store Details */}
                        {isExpanded && (
                          <tr>
                            <td colSpan={6} className="p-0">
                              <div className="bg-muted/20 px-6 py-3 space-y-2">
                                {head.stores.map(store => (
                                  <div key={store.storeId} className="flex items-center gap-4 py-2 px-3 rounded-lg bg-white border text-xs"
                                    data-testid={`tracker-store-${store.storeId}`}>
                                    <div className="flex-1 min-w-0">
                                      <span className="font-medium">{store.storeName}</span>
                                      <span className="text-muted-foreground ml-2">({store.storeId})</span>
                                    </div>
                                    <div className="flex items-center gap-1" title="Tasks Submitted">
                                      <Users className="w-3 h-3 text-muted-foreground" />
                                      <span className={store.hasSubmissions ? 'text-green-600 font-medium' : 'text-red-600 font-medium'}>
                                        {store.tasksSubmitted}/{store.expectedTasks}
                                      </span>
                                    </div>
                                    <div className="flex items-center gap-1" title="Mobile Audit">
                                      <Smartphone className="w-3 h-3 text-muted-foreground" />
                                      <StatusDot ok={store.auditComplete} />
                                    </div>
                                    <div className="flex items-center gap-1" title="Attendance">
                                      <ShieldCheck className="w-3 h-3 text-muted-foreground" />
                                      <StatusDot ok={store.attendanceConfirmed} />
                                    </div>
                                    {!store.hasSubmissions && store.managerEmails?.length > 0 && (
                                      <div className="flex flex-wrap gap-1">
                                        {store.managerEmails.map(n => (
                                          <Badge key={n} variant="outline" className="text-[10px] bg-red-50 text-red-700 border-red-200">
                                            {n.split('@')[0]}
                                          </Badge>
                                        ))}
                                      </div>
                                    )}
                                  </div>
                                ))}
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
};

export default DailyTracker;
