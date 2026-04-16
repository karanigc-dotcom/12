import { Card, CardContent } from '@/components/ui/card';
import { UserCheck, UserX, AlertTriangle, Calendar, TrendingUp, Store, Users } from 'lucide-react';

const SummaryCards = ({ data, todayData, onCardClick, activeTab }) => {
  const cards = [
    { key: 'total', label: 'Total Promoters', value: todayData?.totalPromoters || data?.totalPromoters || 0, icon: Users, color: '' },
    { key: 'present', label: 'Present', value: todayData ? `${todayData.presentToday} (${todayData.presentPercent}%)` : `${data?.totalPresent || 0}`, icon: UserCheck, color: 'border-green-200 bg-green-50/50' },
    { key: 'absent', label: 'Absent', value: todayData ? `${todayData.absentToday} (${todayData.absentPercent}%)` : '-', icon: UserX, color: 'border-red-200 bg-red-50/50' },
    { key: 'weekoff', label: 'Week Off', value: todayData?.weekOffToday || 0, icon: Calendar, color: '' },
    { key: 'avgPct', label: 'Avg Attendance', value: `${todayData?.presentPercent ?? data?.avgAttendancePct ?? 0}%`, icon: TrendingUp, color: 'border-blue-200 bg-blue-50/50' },
    { key: 'pending', label: 'Verify Pending', value: todayData?.pendingVerification || 0, icon: AlertTriangle, color: todayData?.pendingVerification ? 'border-yellow-200 bg-yellow-50/50' : '' },
    { key: 'gaps', label: 'Store Gaps', value: todayData?.storeGaps?.length || 0, icon: Store, color: '' },
  ];
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3" data-testid="summary-cards">
      {cards.map(c => {
        const Icon = c.icon;
        return (
          <Card key={c.key}
            className={`cursor-pointer transition-all hover:ring-2 hover:ring-primary/30 ${c.color} ${activeTab === c.key ? 'ring-2 ring-primary shadow-md' : ''}`}
            onClick={() => onCardClick(c.key)} data-testid={`card-${c.key}`}>
            <CardContent className="pt-3 pb-3">
              <div className="flex items-center gap-1.5 mb-1"><Icon className="w-3.5 h-3.5 text-muted-foreground" />
                <p className="text-[10px] text-muted-foreground uppercase font-semibold tracking-wide">{c.label}</p></div>
              <p className="text-xl font-bold">{c.value}</p>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
};

export default SummaryCards;
