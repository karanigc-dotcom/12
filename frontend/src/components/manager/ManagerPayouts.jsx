import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Loader2, CheckCircle, IndianRupee, BadgeCheck, ChevronRight } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const formatINR = n => `₹${Number(n || 0).toLocaleString('en-IN')}`;

const formatDate = iso => {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    return d.toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
  } catch { return ''; }
};

/**
 * Manager-side payout confirmation. Lists incentive payouts where the
 * promoter has clicked PayMe (status=`awaiting_manager`) and the
 * payout's storeId matches this manager's storeId. Confirm flips the
 * row to `manager_confirmed` so the Promoter Incharge can include it
 * in the next Accounts export.
 */
export default function ManagerPayouts() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [confirming, setConfirming] = useState(null);

  const fetchPayouts = useCallback(async () => {
    setLoading(true);
    try {
      const r = await axios.get(`${API}/manager/payouts`);
      setData(r.data);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to load payouts');
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { fetchPayouts(); }, [fetchPayouts]);

  const handleConfirm = async (id) => {
    setConfirming(id);
    try {
      await axios.post(`${API}/manager/payouts/${id}/confirm`);
      toast.success('Payout confirmed — visible to Promoter Incharge for Accounts handover');
      fetchPayouts();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to confirm');
    } finally { setConfirming(null); }
  };

  if (loading) {
    return (
      <Card><CardContent className="py-8 text-center text-muted-foreground">
        <Loader2 className="w-5 h-5 mx-auto animate-spin" />
      </CardContent></Card>
    );
  }

  const pending = data?.pending || [];
  const recent = data?.recentlyConfirmed || [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold">Promoter Payout Confirmations</h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            Confirm payouts your promoters have requested — these go to Accounts after your approval.
          </p>
        </div>
        {pending.length > 0 && (
          <Badge className="bg-amber-100 text-amber-700 border-amber-200">
            {pending.length} pending
          </Badge>
        )}
      </div>

      {/* Pending */}
      {pending.length === 0 ? (
        <Card><CardContent className="py-10 text-center text-muted-foreground">
          <IndianRupee className="w-10 h-10 mx-auto opacity-30 mb-2" />
          <p className="text-sm">No payouts waiting for your confirmation</p>
          <p className="text-xs mt-1">When a promoter clicks PayMe, their incentive shows up here.</p>
        </CardContent></Card>
      ) : (
        <div className="space-y-2.5" data-testid="manager-pending-payouts">
          {pending.map(p => (
            <Card key={p.id} className="border-amber-200 bg-amber-50/30" data-testid={`mgr-payout-${p.id}`}>
              <CardContent className="py-3">
                <div className="flex items-start justify-between gap-3 flex-wrap">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold">{p.promoterName || p.promoterLoginId}</span>
                      <span className="text-[10px] text-muted-foreground">@{p.promoterLoginId}</span>
                    </div>
                    <div className="flex items-center gap-2 mt-0.5">
                      <span className="text-lg font-semibold">{formatINR(p.amount)}</span>
                      <ChevronRight className="w-3 h-3 text-muted-foreground" />
                      <span className="text-xs text-muted-foreground">{p.narration}</span>
                    </div>
                    <p className="text-[10px] text-muted-foreground mt-1">
                      Uploaded {formatDate(p.uploadedAt)} · PayMe clicked {formatDate(p.promoterClickedAt)}
                    </p>
                  </div>
                  <Button
                    size="sm"
                    className="bg-green-600 hover:bg-green-700 text-white"
                    onClick={() => handleConfirm(p.id)}
                    disabled={confirming === p.id}
                    data-testid={`confirm-payout-${p.id}`}
                  >
                    {confirming === p.id
                      ? <><Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" />Confirming…</>
                      : <><CheckCircle className="w-3.5 h-3.5 mr-1.5" />Confirm Payout</>}
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Recently confirmed */}
      {recent.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-sm font-medium text-muted-foreground">Recently confirmed</h3>
          <div className="space-y-1.5">
            {recent.map(p => (
              <div key={p.id} className="flex items-center gap-2 text-xs bg-green-50 border border-green-200 rounded px-3 py-2">
                <BadgeCheck className="w-3.5 h-3.5 text-green-700 flex-shrink-0" />
                <span className="font-medium">{p.promoterName}</span>
                <span className="text-muted-foreground">·</span>
                <span>{formatINR(p.amount)}</span>
                <span className="text-muted-foreground truncate">· {p.narration}</span>
                <span className="ml-auto text-[10px] text-muted-foreground whitespace-nowrap">{formatDate(p.managerConfirmedAt)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
