import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Flame, Clock, AlertTriangle, TrendingUp, CalendarCheck, Target } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const CARDS = [
  { key: 'hotPending', label: 'Hot Leads Pending', icon: Flame, color: 'text-red-600', bg: 'bg-red-50' },
  { key: 'highProbNotClosed', label: 'High Prob. Open', icon: TrendingUp, color: 'text-orange-600', bg: 'bg-orange-50' },
  { key: 'overdueFollowups', label: 'Overdue Follow-ups', icon: Clock, color: 'text-yellow-600', bg: 'bg-yellow-50' },
  { key: 'escalations', label: 'Escalations', icon: AlertTriangle, color: 'text-red-500', bg: 'bg-red-50' },
  { key: 'todayFollowups', label: 'Today Follow-ups', icon: CalendarCheck, color: 'text-blue-600', bg: 'bg-blue-50' },
  { key: 'todayClosures', label: 'Today Closures', icon: Target, color: 'text-green-600', bg: 'bg-green-50' },
];

const CrmDashboardView = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchDashboard = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/leads/dashboard/crm`);
      setData(res.data);
    } catch (err) {
      console.error('CRM dashboard error:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchDashboard(); }, [fetchDashboard]);

  if (loading) return <div className="text-center py-12 text-muted-foreground">Loading dashboard...</div>;
  if (!data) return <div className="text-center py-12 text-red-500">Failed to load dashboard</div>;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold mb-1">CRM Control Center</h2>
        <p className="text-sm text-muted-foreground">Real-time lead overview • {data.totalLeads} total leads</p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {CARDS.map((card) => {
          const Icon = card.icon;
          return (
            <Card key={card.key} className={`${card.bg} border-none shadow-sm`} data-testid={`crm-card-${card.key}`}>
              <CardContent className="p-4">
                <div className="flex items-center gap-2 mb-2">
                  <Icon className={`w-4 h-4 ${card.color}`} />
                  <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">{card.label}</span>
                </div>
                <div className={`text-3xl font-bold ${card.color}`}>{data[card.key] || 0}</div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Status & Priority Breakdown */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">By Status</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {Object.entries(data.byStatus || {}).map(([status, count]) => (
                <div key={status} className="flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">{status}</span>
                  <span className="font-semibold">{count}</span>
                </div>
              ))}
              {Object.keys(data.byStatus || {}).length === 0 && (
                <p className="text-xs text-muted-foreground">No leads yet</p>
              )}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">By Priority</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {Object.entries(data.byPriority || {}).map(([priority, count]) => (
                <div key={priority} className="flex justify-between items-center text-sm">
                  <div className="flex items-center gap-2">
                    <div className={`w-2 h-2 rounded-full ${priority === 'Hot' ? 'bg-red-500' : priority === 'Warm' ? 'bg-yellow-500' : 'bg-blue-400'}`} />
                    <span className="text-muted-foreground">{priority}</span>
                  </div>
                  <span className="font-semibold">{count}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};

export default CrmDashboardView;
