import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ChevronLeft, ChevronRight } from 'lucide-react';

const DailyLogTable = ({ log, page, setPage, loading }) => {
  if (loading) return <div className="text-center py-8 text-muted-foreground">Loading logs...</div>;
  if (!log?.records?.length) return <div className="text-center py-8 text-muted-foreground text-sm">No attendance records found for this range/filter</div>;

  const getStatusDisplay = (r) => {
    if (r.weekOff) return { label: 'Week Off', color: 'bg-gray-100 text-gray-700' };
    if (r.present) return { label: 'Present', color: 'bg-green-100 text-green-700' };
    return { label: 'Absent', color: 'bg-red-100 text-red-700' };
  };

  return (
    <div data-testid="daily-log-table">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="border-b bg-muted/50">
            <th className="text-left py-2 px-3 text-xs font-semibold">Date</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Promoter</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Brand</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Store</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Category</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Status</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Time In</th>
            <th className="text-left py-2 px-3 text-xs font-semibold">Marked By</th>
          </tr></thead>
          <tbody>
            {log.records.map((r, i) => {
              const { label, color } = getStatusDisplay(r);
              return (
                <tr key={r.id || `log-${i}`} className="border-b hover:bg-muted/30">
                  <td className="py-2 px-3 text-xs font-mono">{r.date}</td>
                  <td className="py-2 px-3 text-xs font-medium">{r.promoterName || '\u2014'}</td>
                  <td className="py-2 px-3 text-xs">{r.brand || '\u2014'}</td>
                  <td className="py-2 px-3 text-xs">{r.storeName || '\u2014'}</td>
                  <td className="py-2 px-3 text-xs">{r.category || '\u2014'}</td>
                  <td className="py-2 px-3"><Badge variant="secondary" className={`text-[10px] ${color}`}>{label}</Badge></td>
                  <td className="py-2 px-3 text-xs font-mono">{r.timeIn || '\u2014'}</td>
                  <td className="py-2 px-3 text-xs">{r.markedBy || '\u2014'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {log.totalPages > 1 && (
        <div className="flex items-center justify-between pt-3 border-t mt-2">
          <span className="text-xs text-muted-foreground">{log.total} records, page {log.page}/{log.totalPages}</span>
          <div className="flex gap-1">
            <Button variant="outline" size="sm" className="h-7" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft className="w-3 h-3" /></Button>
            <Button variant="outline" size="sm" className="h-7" disabled={page >= log.totalPages} onClick={() => setPage(page + 1)}><ChevronRight className="w-3 h-3" /></Button>
          </div>
        </div>
      )}
    </div>
  );
};

export default DailyLogTable;
