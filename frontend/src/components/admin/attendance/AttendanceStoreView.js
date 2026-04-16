import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { ChevronLeft } from 'lucide-react';
import { pctColor, BAR_RADIUS, CHART_MARGIN, TICK_SM, TICK_XS, TOOLTIP_STYLE } from './constants';

const StoreView = ({ data, onBack }) => {
  if (!data) return null;
  return (
    <div className="space-y-4" data-testid="store-view">
      <Button variant="ghost" size="sm" onClick={onBack}><ChevronLeft className="w-4 h-4 mr-1" />Back</Button>
      <div className="flex justify-between items-center">
        <div>
          <h3 className="text-lg font-semibold">{data.store.name}</h3>
          <p className="text-sm text-muted-foreground">{data.totalPromoters} promoters | {data.dates?.length || 0} days</p>
        </div>
      </div>
      {data.dailySummary?.length > 0 && (
        <Card><CardHeader><CardTitle className="text-sm">Daily Attendance</CardTitle></CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={data.dailySummary.map(d => ({...d, date: d.date?.slice(5)}))} margin={CHART_MARGIN}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                <XAxis dataKey="date" tick={TICK_XS} />
                <YAxis tick={TICK_SM} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Bar dataKey="present" fill="#10B981" name="Present" radius={BAR_RADIUS} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}
      <Card><CardHeader><CardTitle className="text-sm">Promoter Attendance Grid</CardTitle></CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead><tr className="border-b bg-muted/50">
                <th className="text-left py-2 px-2 font-semibold sticky left-0 bg-muted/50 z-10 min-w-[140px]">Promoter</th>
                <th className="text-center py-2 px-1 font-semibold w-12">%</th>
                {(data.dates || []).map(d => <th key={d} className="text-center py-2 px-1 font-mono min-w-[28px]">{d.slice(8)}</th>)}
              </tr></thead>
              <tbody>
                {(data.promoters || []).map(p => (
                  <tr key={p.promoterId} className="border-b hover:bg-muted/30">
                    <td className="py-1.5 px-2 sticky left-0 bg-white z-10">
                      <div className="font-medium">{p.name}</div>
                      <div className="text-[9px] text-muted-foreground">{p.brand}</div>
                    </td>
                    <td className={`text-center py-1.5 px-1 font-bold ${pctColor(p.pct)}`}>{p.pct}%</td>
                    {(data.dates || []).map(d => {
                      const s = p.daily?.[d];
                      const bg = s === 'present' ? 'bg-green-500' : s === 'absent' ? 'bg-red-400' : s === 'weekoff' ? 'bg-gray-300' : 'bg-gray-100';
                      return <td key={d} className="text-center py-1.5 px-1"><span className={`inline-block w-5 h-5 rounded ${bg}`} title={`${d}: ${s || 'no record'}`} /></td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};

export default StoreView;
