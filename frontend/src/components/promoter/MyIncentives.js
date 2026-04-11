import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { DollarSign, TrendingUp, ChevronRight, ArrowUp } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const getIncentiveStatusStyle = (status) => {
  if (status === 'Locked') return 'bg-blue-100 text-blue-700';
  if (status === 'Approved') return 'bg-green-100 text-green-700';
  return 'bg-yellow-100 text-yellow-700';
};

const MyIncentives = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [billsMonth, setBillsMonth] = useState(null);
  const [bills, setBills] = useState([]);

  const fetchIncentives = useCallback(async () => {
    setLoading(true);
    try { const r = await axios.get(`${API}/promoter/my-incentives`); setData(r.data); }
    catch (err) { toast.error('Failed to load incentives'); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { fetchIncentives(); }, [fetchIncentives]);

  const viewBills = async (month) => {
    setBillsMonth(month);
    try { const r = await axios.get(`${API}/promoter/my-incentive-bills?month=${month}`); setBills(r.data.bills); }
    catch (err) { toast.error('Failed to load bills'); }
  };

  if (loading) return null;

  const current = data?.current;
  const breakdown = current?.categoryBreakdown || [];

  return (
    <div className="space-y-4">
      <h3 className="text-lg font-semibold flex items-center gap-2">
        <DollarSign className="w-5 h-5 text-primary" /> My Incentives
      </h3>

      {/* Total Earnings Card */}
      <Card className="border-primary/30 bg-primary/5">
        <CardContent className="py-5">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs text-muted-foreground">This Month Earnings</p>
              <p className="text-3xl font-bold text-primary">₹{Math.round(current?.finalAmount || 0).toLocaleString()}</p>
            </div>
            <div className="text-right">
              <span className={`px-2 py-1 text-xs rounded-full ${getIncentiveStatusStyle(current?.status)}`}>
                {current?.status || 'Projected'}
              </span>
              {current?.manualAdjustment !== 0 && current?.manualAdjustment && (
                <p className="text-xs text-muted-foreground mt-1">Adj: ₹{current.manualAdjustment}</p>
              )}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Category Breakdown */}
      {breakdown.length > 0 ? (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold">Category Breakdown</h3>
          {breakdown.map((cat, i) => (
            <Card key={cat.category || i}>
              <CardContent className="py-3">
                <div className="flex justify-between items-start mb-2">
                  <div>
                    <span className="font-semibold">{cat.category}</span>
                    <span className="text-xs text-muted-foreground ml-2">{cat.ruleType === 'per_unit' ? 'Per Unit' : 'Slab'}</span>
                  </div>
                  <span className="text-lg font-bold text-primary">₹{Math.round(cat.incentive).toLocaleString()}</span>
                </div>
                <div className="flex gap-4 text-xs text-muted-foreground">
                  <span>{cat.totalQty} units</span>
                  <span>₹{Math.round(cat.totalValue).toLocaleString()} sales</span>
                  <span>{cat.billCount} bills</span>
                </div>

                {/* Slab Progress */}
                {cat.slabInfo && (
                  <div className="mt-3 p-2 bg-muted/50 rounded">
                    {cat.slabInfo.achievedSlab ? (
                      <div className="text-xs">
                        <div className="flex justify-between mb-1">
                          <span className="text-green-600 font-medium">Current Slab: {cat.slabInfo.achievedSlab.minQty}+ → ₹{cat.slabInfo.achievedSlab.amount.toLocaleString()}</span>
                        </div>
                        {cat.slabInfo.nextSlab && (
                          <>
                            <div className="w-full bg-gray-200 rounded-full h-2 mb-1">
                              <div className="bg-primary rounded-full h-2" style={{
                                width: `${Math.min(100, (cat.slabInfo.currentQty / cat.slabInfo.nextSlab.minQty) * 100)}%`
                              }} />
                            </div>
                            <div className="flex justify-between">
                              <span>{cat.slabInfo.currentQty} / {cat.slabInfo.nextSlab.minQty}</span>
                              <span className="text-primary font-medium flex items-center gap-1">
                                <ArrowUp className="w-3 h-3" />{cat.slabInfo.unitsToNext} more for ₹{cat.slabInfo.nextSlab.amount.toLocaleString()}
                              </span>
                            </div>
                          </>
                        )}
                      </div>
                    ) : null}
                    {!cat.slabInfo.achievedSlab && cat.slabInfo.nextSlab && (
                      <div className="text-xs">
                        <div className="w-full bg-gray-200 rounded-full h-2 mb-1">
                          <div className="bg-primary rounded-full h-2" style={{
                            width: `${Math.min(100, (cat.slabInfo.currentQty / cat.slabInfo.nextSlab.minQty) * 100)}%`
                          }} />
                        </div>
                        <span className="text-primary font-medium">{cat.slabInfo.unitsToNext} units to reach first slab (₹{cat.slabInfo.nextSlab.amount.toLocaleString()})</span>
                      </div>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <Card>
          <CardContent className="py-6 text-center text-muted-foreground">
            <p className="text-sm">No sales data for this month yet</p>
            <p className="text-xs mt-1">Incentives will appear as sales are recorded</p>
          </CardContent>
        </Card>
      )}

      {/* View Bills */}
      {current && (
        <Button variant="outline" className="w-full" onClick={() => viewBills(data.currentMonth)}>
          View Bill Breakdown <ChevronRight className="w-4 h-4 ml-1" />
        </Button>
      )}

      {/* Payout History */}
      {data?.history?.length > 0 && (
        <Card>
          <CardHeader><CardTitle className="text-base">Payout History</CardTitle></CardHeader>
          <CardContent>
            {data.history.map((h, i) => (
              <div key={h.month || i} className="flex justify-between items-center py-2 border-b last:border-0">
                <span className="text-sm">{h.month}</span>
                <div className="text-right">
                  <span className="font-bold">₹{Math.round(h.finalAmount || 0).toLocaleString()}</span>
                  <span className={`ml-2 px-1.5 py-0.5 text-[10px] rounded-full ${getIncentiveStatusStyle(h.status)}`}>{h.status}</span>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Bills Dialog */}
      <Dialog open={!!billsMonth} onOpenChange={() => setBillsMonth(null)}>
        <DialogContent className="max-w-lg max-h-[80vh] overflow-y-auto">
          <DialogHeader><DialogTitle>Bills — {billsMonth}</DialogTitle></DialogHeader>
          {bills.length === 0 ? <p className="text-muted-foreground text-center py-4">No bills found</p> : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead><tr className="border-b"><th className="text-left py-1 px-2">Bill</th><th className="text-left py-1 px-2">Date</th>
                  <th className="text-left py-1 px-2">SKU</th><th className="text-right py-1 px-2">Qty</th><th className="text-right py-1 px-2">Value</th></tr></thead>
                <tbody>{bills.map((b, i) => (
                  <tr key={b.billNo || i} className="border-b"><td className="py-1 px-2">{b.billNo}</td><td className="py-1 px-2">{b.billDate}</td>
                    <td className="py-1 px-2">{b.sku}</td><td className="text-right py-1 px-2">{b.quantity}</td>
                    <td className="text-right py-1 px-2">₹{Math.round(b.salesValue).toLocaleString()}</td></tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default MyIncentives;
