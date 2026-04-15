import { Button } from '@/components/ui/button';
import { CheckCircle, Loader2, LogOut as CheckoutIcon, MapPin } from 'lucide-react';
import PromoterVerification from '@/components/head/PromoterVerification';

export const CheckoutStep = ({ selectedStore, getElapsedTime, submitting, showRemoteOption, setShowRemoteOption, handleCheckout }) => (
  <div className="space-y-6 py-6">
    <div className="text-center">
      <CheckCircle className="w-12 h-12 text-green-500 mx-auto" />
      <h2 className="text-xl font-semibold mt-2">Checklist Completed!</h2>
      <p className="text-muted-foreground">Time at store: <strong>{getElapsedTime()}</strong></p>
    </div>

    {selectedStore && <PromoterVerification storeId={selectedStore.storeId} />}

    <div className="text-center space-y-4 pt-4 border-t">
      {!showRemoteOption ? (
        <>
          <p className="text-sm text-muted-foreground">Checkout when you are ready to leave.</p>
          <Button onClick={() => handleCheckout(false)} disabled={submitting} className="btn-primary px-8" data-testid="checkout-btn">
            {submitting ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Checking out...</> :
              <><CheckoutIcon className="w-4 h-4 mr-2" />Checkout from Store</>}
          </Button>
        </>
      ) : (
        <>
          <div className="p-4 bg-yellow-50 rounded-lg border border-yellow-200 max-w-sm mx-auto text-left">
            <p className="text-sm text-yellow-800 font-medium">You are outside the store range.</p>
            <p className="text-xs text-yellow-700 mt-1">If you already left the store, use Remote Checkout. This will be flagged in the report.</p>
          </div>
          <div className="flex gap-3 justify-center">
            <Button onClick={() => { setShowRemoteOption(false); handleCheckout(false); }} disabled={submitting} variant="outline" data-testid="retry-checkout-btn">
              <MapPin className="w-4 h-4 mr-2" />Retry at Store
            </Button>
            <Button onClick={() => handleCheckout(true)} disabled={submitting} variant="destructive" data-testid="remote-checkout-btn">
              <CheckoutIcon className="w-4 h-4 mr-2" />{submitting ? 'Processing...' : 'Remote Checkout'}
            </Button>
          </div>
        </>
      )}
    </div>
  </div>
);

export const DoneStep = ({ onClose }) => (
  <div className="text-center py-12 space-y-4">
    <CheckCircle className="w-16 h-16 text-green-500 mx-auto" />
    <h2 className="text-xl font-semibold">Visit Completed!</h2>
    <p className="text-muted-foreground">Your store visit report has been submitted.</p>
    <Button onClick={onClose} className="btn-primary">Back to Dashboard</Button>
  </div>
);
