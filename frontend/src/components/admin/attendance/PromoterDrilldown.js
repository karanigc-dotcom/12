import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { ChevronLeft } from 'lucide-react';
import { pctColor } from './constants';

const statusBg = (status) => {
  if (status === 'present') return 'bg-green-500';
  if (status === 'absent') return 'bg-red-400';
  return 'bg-gray-300';
};

const PromoterDrilldown = ({ data, onBack }) => {
  if (!data) return null;
  const { promoter, calendar, presentDays, absentDays, attendancePct, lastAttendance } = data;
  return (
    <div className="space-y-4" data-testid="promoter-drilldown">
      <Button variant="ghost" size="sm" onClick={onBack}><ChevronLeft className="w-4 h-4 mr-1" />Back</Button>
      <div className="flex flex-wrap gap-4 items-start">
        <div>
          <h3 className="text-lg font-semibold">{promoter.name}</h3>
          <p className="text-sm text-muted-foreground">{promoter.brand} | {promoter.storeName} | {promoter.category}</p>
        </div>
        <div className="flex gap-3 ml-auto">
          <Card className="bg-green-50 border-none"><CardContent className="p-3 text-center"><div className="text-xl font-bold text-green-600">{presentDays}</div><div className="text-[9px] uppercase">Present</div></CardContent></Card>
          <Card className="bg-red-50 border-none"><CardContent className="p-3 text-center"><div className="text-xl font-bold text-red-600">{absentDays}</div><div className="text-[9px] uppercase">Absent</div></CardContent></Card>
          <Card className="bg-blue-50 border-none"><CardContent className="p-3 text-center"><div className={`text-xl font-bold ${pctColor(attendancePct)}`}>{attendancePct}%</div><div className="text-[9px] uppercase">Rate</div></CardContent></Card>
        </div>
      </div>
      {lastAttendance && <p className="text-xs text-muted-foreground">Last attended: {lastAttendance}</p>}
      <Card><CardHeader><CardTitle className="text-sm">Attendance Calendar</CardTitle></CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-1">
            {calendar.map(d => (
              <div key={d.date} className={`w-7 h-7 rounded text-[8px] flex items-center justify-center text-white font-mono ${statusBg(d.status)}`}
                title={`${d.date}: ${d.status}${d.timeIn ? ` @ ${d.timeIn}` : ''}`}>
                {d.date.slice(8)}
              </div>
            ))}
          </div>
          <div className="flex gap-4 mt-3 text-xs text-muted-foreground">
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-green-500 inline-block" />Present</span>
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-red-400 inline-block" />Absent</span>
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-gray-300 inline-block" />Week Off</span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};

export default PromoterDrilldown;
