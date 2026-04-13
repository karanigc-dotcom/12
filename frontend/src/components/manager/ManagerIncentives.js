import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { ChevronRight, ArrowUp } from 'lucide-react';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const ManagerIncentives = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [billsMonth, setBillsMonth] = useState(null);
  const [bills, setBills] = useState([]);

  const fetchIncentives = useCallback(async () => {
    setLoading(true);
    try { const r = await axios.get(`${API}/manager/my-incentives`); setData(r.data); }
    catch (err) { devLog('Failed to load incentives:', err.message); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { fetchIncentives(); }, [fetchIncentives]);

  const viewBills = async (month) => {
    setBillsMonth(month);
    try { const r = await axios.get(`${API}/manager/my-incentive-bills?month=${month}`); setBills(r.data.bills); }
    catch (err) { devLog('Failed to load bills:', err.message); }
  };

  if (loading || (!data?.current && !data?.history?.length)) return null;

  const current = data?.current;
  const breakdown = current?.categoryBreakdown || [];

  return (
    <Card className="border-primary/30">
      <CardHeader>
        <div className="flex justify-between items-center">
          <CardTitle className="text-lg">My Incentives</CardTitle>
          <div className="text-right">
            <p className="text-2xl font-bold text-primary">₹{Math.round(current?.finalAmount || 0).toLocaleString()}</p>
            <span className={`px-2 py-0.5 text-[10px] rounded-full ${
              current?.status === 'Locked' ? 'bg-blue-100 text-blue-700' :
              current?.status === 'Approved' ? 'bg-green-100 text-green-700' :
              'bg-yellow-100 text-yellow-700'}`}>{current?.status || 'Projected'}</span>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {breakdown.map((cat, i) => (
          <div key={cat.category || cat.matchValue || i} className="p-2 bg-muted/50 rounded-lg">
            <div className="flex justify-between items-center">
              <div>
                <span className="font-medium text-sm">{cat.matchValue || cat.category}</span>
                <span className="text-xs text-muted-foreground ml-2">{cat.qualifiedQty || cat.totalQty} units</span>
              </div>
              <span className="font-bold text-primary">₹{Math.round(cat.incentive).toLocaleString()}</span>
            </div>
            {cat.slabInfo?.nextSlab && (
              <div className="mt-1">
                <div className="w-full bg-gray-200 rounded-full h-1.5">
                  <div className="bg-primary rounded-full h-1.5" style={{
                    width: `${Math.min(100, (cat.slabInfo.currentQty / cat.slabInfo.nextSlab.minQty) * 100)}%`
                  }} />
                </div>
                <p className="text-[10px] text-primary mt-0.5 flex items-center gap-0.5">
                  <ArrowUp className="w-2.5 h-2.5" />{cat.slabInfo.unitsToNext} more for next slab
                </p>
              </div>
            )}
          </div>
        ))}

        {current && (
          <Button variant="outline" size="sm" className="w-full" onClick={() => viewBills(data.currentMonth)}>
            View Bills <ChevronRight className="w-3 h-3 ml-1" />
          </Button>
        )}

        {data?.history?.length > 0 && (
          <div className="pt-2 border-t">
            <p className="text-xs font-semibold mb-1">History</p>
            {data.history.map((h, i) => (
              <div key={h.month || i} className="flex justify-between text-xs py-1">
                <span>{h.month}</span>
                <span className="font-bold">₹{Math.round(h.finalAmount || 0).toLocaleString()}</span>
              </div>
            ))}
          </div>
        )}

        <Dialog open={!!billsMonth} onOpenChange={() => setBillsMonth(null)}>
          <DialogContent className="max-w-lg max-h-[80vh] overflow-y-auto">
            <DialogHeader><DialogTitle>Bills — {billsMonth}</DialogTitle></DialogHeader>
            {bills.length === 0 ? <p className="text-muted-foreground text-center py-4">No bills</p> : (
              <table className="w-full text-xs">
                <thead><tr className="border-b"><th className="text-left py-1 px-2">Bill</th><th className="text-left py-1 px-2">Date</th>
                  <th className="text-left py-1 px-2">SKU</th><th className="text-right py-1 px-2">Qty</th><th className="text-right py-1 px-2">Value</th></tr></thead>
                <tbody>{bills.map((b, i) => (
                  <tr key={b.billNo || i} className="border-b"><td className="py-1 px-2">{b.billNo}</td><td className="py-1 px-2">{b.billDate}</td>
                    <td className="py-1 px-2">{b.sku}</td><td className="text-right py-1 px-2">{b.quantity}</td>
                    <td className="text-right py-1 px-2">₹{Math.round(b.salesValue).toLocaleString()}</td></tr>
                ))}</tbody>
              </table>
            )}
          </DialogContent>
        </Dialog>
      </CardContent>
    </Card>
  );
};

export default ManagerIncentives;
