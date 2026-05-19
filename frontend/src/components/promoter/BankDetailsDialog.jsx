import { useState, useEffect } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Loader2, Landmark, CheckCircle2 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const initial = {
  nameOnAccount: '',
  bankName: '',
  bankAccNo: '',
  ifscCode: '',
  bankBranch: '',
};

const IFSC_RE = /^[A-Z]{4}0[A-Z0-9]{6}$/;

/**
 * Bank Details modal. Used by the promoter to add or update their bank
 * details. On first visit the parent (`PromoterDashboard`) auto-opens it
 * via a banner CTA; afterwards it stays accessible from the Payouts tab.
 *
 * Props:
 *   open       — boolean
 *   onOpenChange — (bool) => void
 *   onSaved      — fired after successful save (parent refetches)
 *   initialData  — preload existing values (from GET /promoter/bank-details)
 */
export default function BankDetailsDialog({ open, onOpenChange, onSaved, initialData }) {
  const [form, setForm] = useState(initial);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open) {
      setForm({
        nameOnAccount: initialData?.nameOnAccount || '',
        bankName: initialData?.bankName || '',
        bankAccNo: initialData?.bankAccNo || '',
        ifscCode: initialData?.ifscCode || '',
        bankBranch: initialData?.bankBranch || '',
      });
    }
  }, [open, initialData]);

  const set = (k, v) => setForm(f => ({ ...f, [k]: v }));

  const handleSave = async () => {
    if (!form.nameOnAccount.trim()) { toast.error('Name on Account is required'); return; }
    if (!form.bankName.trim()) { toast.error('Bank Name is required'); return; }
    if (!form.bankAccNo.trim() || form.bankAccNo.trim().length < 6) {
      toast.error('Bank Acc No. looks too short'); return;
    }
    const ifsc = form.ifscCode.trim().toUpperCase();
    if (!IFSC_RE.test(ifsc)) {
      toast.error('IFSC code looks invalid (format: 4 letters + 0 + 6 alphanumeric)'); return;
    }
    if (!form.bankBranch.trim()) { toast.error('Bank Branch is required'); return; }

    setSaving(true);
    try {
      await axios.post(`${API}/promoter/bank-details`, { ...form, ifscCode: ifsc });
      toast.success('Bank details saved');
      onSaved?.();
      onOpenChange(false);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to save bank details');
    } finally {
      setSaving(false);
    }
  };

  const isUpdate = Boolean(initialData?.bankAccNo);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md" data-testid="bank-details-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Landmark className="w-5 h-5 text-primary" />
            {isUpdate ? 'Update Bank Details' : 'Add Bank Details'}
          </DialogTitle>
          <DialogDescription>
            We need your bank details to release incentive payouts. This is shared only with Accounts.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 mt-2">
          <div>
            <Label className="text-xs">Name on Account *</Label>
            <Input
              value={form.nameOnAccount}
              onChange={e => set('nameOnAccount', e.target.value)}
              placeholder="As printed on cheque/passbook"
              data-testid="bank-name-on-account"
            />
          </div>
          <div>
            <Label className="text-xs">Bank Name *</Label>
            <Input
              value={form.bankName}
              onChange={e => set('bankName', e.target.value)}
              placeholder="e.g. HDFC Bank, SBI"
              data-testid="bank-name"
            />
          </div>
          <div>
            <Label className="text-xs">Bank Acc No. *</Label>
            <Input
              value={form.bankAccNo}
              onChange={e => set('bankAccNo', e.target.value.replace(/[^0-9]/g, ''))}
              placeholder="Digits only"
              inputMode="numeric"
              data-testid="bank-acc-no"
            />
          </div>
          <div>
            <Label className="text-xs">IFSC Code *</Label>
            <Input
              value={form.ifscCode}
              onChange={e => set('ifscCode', e.target.value.toUpperCase())}
              placeholder="e.g. HDFC0001234"
              maxLength={11}
              data-testid="bank-ifsc"
            />
            <p className="text-[10px] text-muted-foreground mt-1">11 characters · 4 letters + 0 + 6 alphanumeric</p>
          </div>
          <div>
            <Label className="text-xs">Bank Branch *</Label>
            <Input
              value={form.bankBranch}
              onChange={e => set('bankBranch', e.target.value)}
              placeholder="Branch name / area"
              data-testid="bank-branch"
            />
          </div>
        </div>

        <DialogFooter className="gap-2 mt-3">
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving} data-testid="bank-dialog-cancel">
            Cancel
          </Button>
          <Button onClick={handleSave} disabled={saving} className="btn-primary" data-testid="bank-dialog-save">
            {saving
              ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Saving…</>
              : <><CheckCircle2 className="w-4 h-4 mr-2" />Save</>}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
