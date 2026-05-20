import { useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';
import { Loader2, Landmark, IndianRupee, Send, CheckCircle, Clock, BadgeCheck, AlertCircle, PartyPopper } from 'lucide-react';
import BankDetailsDialog from './BankDetailsDialog';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const STATUS_BADGE = {
  awaiting_promoter: { label: 'Action needed', className: 'bg-amber-100 text-amber-700 border-amber-200', icon: AlertCircle },
  awaiting_manager: { label: 'With Store Manager', className: 'bg-blue-100 text-blue-700 border-blue-200', icon: Clock },
  manager_confirmed: { label: 'Confirmed — payout in progress', className: 'bg-green-100 text-green-700 border-green-200', icon: BadgeCheck },
  paid: { label: 'Paid', className: 'bg-emerald-100 text-emerald-700 border-emerald-200', icon: PartyPopper },
};

function StatusBadge({ status }) {
  const cfg = STATUS_BADGE[status] || { label: status, className: 'bg-gray-100 text-gray-700', icon: Clock };
  const Icon = cfg.icon;
  return (
    <span className={`inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full border ${cfg.className}`}>
      <Icon className="w-3 h-3" />{cfg.label}
    </span>
  );
}

const formatINR = n => `₹${Number(n || 0).toLocaleString('en-IN')}`;

const formatDate = iso => {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    return d.toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
  } catch { return ''; }
};

/**
 * Promoter-facing payouts list. Renders incentives uploaded by the
 * Incharge with a PayMe button. PayMe is disabled (with tooltip) when
 * bank details are not yet on file — that's the hybrid prompt the user
 * approved during planning (banner is non-blocking, button is gated).
 */
export default function MyPayouts({ bankDetails, onBankSaved, scrollToken = 0 }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [clicking, setClicking] = useState(null);
  const [bankOpen, setBankOpen] = useState(false);
  const actionAnchorRef = useRef(null);

  const fetchPayouts = useCallback(async () => {
    setLoading(true);
    try {
      const r = await axios.get(`${API}/promoter/payouts`);
      setData(r.data);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to load payouts');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchPayouts(); }, [fetchPayouts]);

  // Deep-link from Telegram digest: when the parent bumps `scrollToken`,
  // scroll the first awaiting_promoter card into view. We wait until the
  // payouts list has actually rendered (data?.payouts present) so the
  // scroll target exists in the DOM.
  useEffect(() => {
    if (scrollToken === 0 || !data?.payouts) return;
    // small delay lets the layout settle (card list fully painted)
    const t = setTimeout(() => {
      if (actionAnchorRef.current) {
        actionAnchorRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }, 250);
    return () => clearTimeout(t);
  }, [scrollToken, data]);

  const handlePayMe = async (id) => {
    setClicking(id);
    try {
      await axios.post(`${API}/promoter/payouts/${id}/payme`);
      toast.success('Sent to your store manager for confirmation');
      fetchPayouts();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed');
    } finally { setClicking(null); }
  };

  const bankConfigured = Boolean(bankDetails?.bankAccNo);

  if (loading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-muted-foreground">
          <Loader2 className="w-5 h-5 mx-auto animate-spin" />
        </CardContent>
      </Card>
    );
  }

  const payouts = data?.payouts || [];
  // Find the FIRST awaiting_promoter payout — that's where the Telegram
  // deep-link should scroll to. Memoising by id keeps the ref stable
  // across re-renders.
  const firstActionableId = payouts.find(p => p.status === 'awaiting_promoter')?.id || null;

  return (
    <div className="space-y-4">
      {/* Bank Details summary card — also serves as the "Update" entry point */}
      <Card className={bankConfigured ? '' : 'border-amber-300 bg-amber-50/40'} data-testid="bank-details-summary">
        <CardContent className="py-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <Landmark className={`w-5 h-5 flex-shrink-0 ${bankConfigured ? 'text-green-600' : 'text-amber-600'}`} />
            <div className="min-w-0">
              <div className="text-sm font-medium">
                {bankConfigured ? 'Bank Details on file' : 'Bank Details not added'}
              </div>
              {bankConfigured ? (
                <div className="text-[11px] text-muted-foreground truncate">
                  {bankDetails.bankName} · A/C ••••{(bankDetails.bankAccNo || '').slice(-4)} · {bankDetails.ifscCode}
                </div>
              ) : (
                <div className="text-[11px] text-amber-700">
                  Add details so you can click PayMe when an incentive arrives.
                </div>
              )}
            </div>
          </div>
          <Button
            size="sm"
            variant={bankConfigured ? 'outline' : 'default'}
            onClick={() => setBankOpen(true)}
            data-testid="open-bank-details-btn"
          >
            {bankConfigured ? 'Update' : 'Add now'}
          </Button>
        </CardContent>
      </Card>

      {/* Payouts list */}
      {payouts.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-muted-foreground">
            <IndianRupee className="w-10 h-10 mx-auto opacity-30 mb-2" />
            <p className="text-sm">No payouts yet</p>
            <p className="text-xs mt-1">Your incentives will appear here once your Promoter Incharge uploads them.</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-2.5">
          {payouts.map(p => {
            const canPay = p.status === 'awaiting_promoter';
            const disablePay = canPay && !bankConfigured;
            const isFirstAction = p.id === firstActionableId;
            return (
              <Card
                key={p.id}
                ref={isFirstAction ? actionAnchorRef : undefined}
                className={`overflow-hidden ${isFirstAction ? 'ring-2 ring-amber-200 ring-offset-1' : ''}`}
                data-testid={`payout-card-${p.id}`}
              >
                <CardContent className="py-3 space-y-2.5">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-lg font-semibold">{formatINR(p.amount)}</span>
                        <StatusBadge status={p.status} />
                      </div>
                      <p className="text-xs text-muted-foreground mt-0.5 break-words">{p.narration}</p>
                      <p className="text-[10px] text-muted-foreground mt-1">
                        Uploaded {formatDate(p.uploadedAt)}
                        {p.promoterClickedAt && <> · PayMe clicked {formatDate(p.promoterClickedAt)}</>}
                        {p.managerConfirmedAt && <> · Confirmed {formatDate(p.managerConfirmedAt)}</>}
                      </p>
                    </div>
                  </div>

                  {canPay && (
                    <TooltipProvider delayDuration={150}>
                      <Tooltip>
                        <TooltipTrigger asChild>
                          {/* span wraps the disabled button so tooltip still works */}
                          <span className="inline-block w-full">
                            <Button
                              size="sm"
                              className="w-full btn-primary"
                              disabled={disablePay || clicking === p.id}
                              onClick={() => handlePayMe(p.id)}
                              data-testid={`payme-btn-${p.id}`}
                            >
                              {clicking === p.id
                                ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Sending…</>
                                : <><Send className="w-4 h-4 mr-2" />PayMe</>}
                            </Button>
                          </span>
                        </TooltipTrigger>
                        {disablePay && (
                          <TooltipContent>Add bank details first to enable PayMe</TooltipContent>
                        )}
                      </Tooltip>
                    </TooltipProvider>
                  )}

                  {p.status === 'awaiting_manager' && (
                    <p className="text-[11px] text-blue-700 bg-blue-50 px-2.5 py-1.5 rounded">
                      Your store manager has been notified to confirm this payout.
                    </p>
                  )}
                  {p.status === 'manager_confirmed' && (
                    <p className="text-[11px] text-green-700 bg-green-50 px-2.5 py-1.5 rounded flex items-center gap-1.5">
                      <CheckCircle className="w-3.5 h-3.5" />
                      Confirmed by your manager. Accounts will release the payout.
                    </p>
                  )}
                  {p.status === 'paid' && (
                    <p className="text-[11px] text-emerald-800 bg-emerald-50 border border-emerald-200 px-2.5 py-1.5 rounded flex items-center gap-1.5" data-testid={`paid-callout-${p.id}`}>
                      <PartyPopper className="w-3.5 h-3.5" />
                      <span>
                        <span className="font-medium">Payment received!</span>{' '}
                        {p.paidAt && <span>Processed on {formatDate(p.paidAt)}.</span>}
                      </span>
                    </p>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <BankDetailsDialog
        open={bankOpen}
        onOpenChange={setBankOpen}
        initialData={bankDetails}
        onSaved={() => {
          onBankSaved?.();
          fetchPayouts();
        }}
      />
    </div>
  );
}
