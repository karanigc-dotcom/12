import { useState, useEffect, useRef, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Slider } from '@/components/ui/slider';
import { toast } from 'sonner';
import { compressImage } from '@/utils/imageCompression';
import { MapPin, Camera, Store, ArrowLeft, CheckCircle, Loader2, LogOut as CheckoutIcon, Clock } from 'lucide-react';
import PromoterVerification from '@/components/head/PromoterVerification';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const StoreVisitFlow = ({ onClose }) => {
  const [step, setStep] = useState('select'); // select | photo | checklist | checkout | done
  const [stores, setStores] = useState([]);
  const [selectedStore, setSelectedStore] = useState(null);
  const [storefrontPhoto, setStorefrontPhoto] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [visitId, setVisitId] = useState(null);
  const [visitStartTime, setVisitStartTime] = useState(null);
  const [checklist, setChecklist] = useState([]);
  const [ratings, setRatings] = useState({});
  const [showRemoteOption, setShowRemoteOption] = useState(false);
  const fileRef = useRef(null);

  const fetchStores = useCallback(async () => {
    try { const res = await axios.get(`${API}/head/visit-stores`); setStores(res.data); } catch (err) { devLog('Failed to load stores:', err.message); }
  }, []);

  const fetchChecklist = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/head/visit-checklist`);
      setChecklist(res.data);
      const init = {};
      res.data.forEach(item => { init[item.id] = { rating: 5, comment: '', photo: null }; });
      setRatings(init);
    } catch (err) { devLog('Failed to load checklist:', err.message); }
  }, []);

  const checkActiveVisit = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/head/active-visit`);
      if (res.data.activeVisit) {
        const v = res.data.activeVisit;
        setVisitId(v.id);
        setVisitStartTime(v.startedAt);
        setSelectedStore({ storeId: v.storeId, name: v.storeName });
        setStep(v.status === 'checklist_done' ? 'checkout' : 'checklist');
      }
    } catch (err) { devLog('Failed to check active visit:', err.message); }
  }, []);

  useEffect(() => {
    fetchStores();
    fetchChecklist();
    checkActiveVisit();
  }, [fetchStores, fetchChecklist, checkActiveVisit]);

  const getLocation = () => new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(
      p => resolve({ latitude: p.coords.latitude, longitude: p.coords.longitude }),
      () => reject(new Error('Location access denied. Please enable GPS.')),
      { enableHighAccuracy: true, timeout: 10000 }
    );
  });

  const handlePhotoCapture = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try { setStorefrontPhoto(await compressImage(file, { maxWidth: 1600, maxHeight: 1600, quality: 0.8 })); }
    catch (err) { toast.error('Failed to process photo'); }
    finally { setUploading(false); }
  };

  const handleStartVisit = async () => {
    if (!storefrontPhoto) { toast.error('Please take a storefront photo'); return; }
    setSubmitting(true);
    try {
      toast.info('Verifying your location...');
      const loc = await getLocation();
      const res = await axios.post(`${API}/head/visit/start`, {
        storeId: selectedStore.storeId, storefrontPhoto, latitude: loc.latitude, longitude: loc.longitude,
      });
      setVisitId(res.data.id);
      setVisitStartTime(res.data.startedAt);
      setStep('checklist');
      toast.success('Visit started!');
    } catch (e) { toast.error(e.response?.data?.detail || e.message || 'Failed'); }
    finally { setSubmitting(false); }
  };

  const handleRatingPhotoCapture = async (itemId, e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const compressed = await compressImage(file, { maxWidth: 1200, maxHeight: 1200, quality: 0.7 });
      setRatings(prev => ({ ...prev, [itemId]: { ...prev[itemId], photo: compressed } }));
    } catch (err) { toast.error('Failed to process photo'); }
  };

  const handleSubmitChecklist = async () => {
    // Validate required photos
    const missingPhotos = checklist.filter(item => item.photoRequired && !ratings[item.id]?.photo);
    if (missingPhotos.length > 0) {
      toast.error(`Photo required for: ${missingPhotos.map(i => i.title).join(', ')}`);
      return;
    }
    setSubmitting(true);
    try {
      const ratingsList = checklist.map(item => ({
        checklistItemId: item.id, rating: ratings[item.id]?.rating || 5,
        comment: ratings[item.id]?.comment || null, photo: ratings[item.id]?.photo || null,
      }));
      const res = await axios.post(`${API}/head/visit/submit`, { visitId, ratings: ratingsList });
      toast.success(`Checklist submitted! Avg: ${res.data.averageRating}/10`);
      setStep('checkout');
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setSubmitting(false); }
  };

  const handleCheckout = async (forceRemote = false) => {
    setSubmitting(true);
    try {
      toast.info(forceRemote ? 'Processing remote checkout...' : 'Verifying checkout location...');
      const loc = await getLocation();
      const res = await axios.post(`${API}/head/visit/checkout`, {
        visitId, latitude: loc.latitude, longitude: loc.longitude, forceRemote,
      });
      toast.success(res.data.message);
      setStep('done');
    } catch (e) {
      const detail = e.response?.data?.detail || e.message || 'Failed';
      // If geo-check failed, show option to force remote checkout
      if (detail.includes('Remote Checkout') || detail.includes('from store')) {
        toast.error(detail);
        setShowRemoteOption(true);
      } else {
        toast.error(detail);
      }
    }
    finally { setSubmitting(false); }
  };

  const getElapsedTime = () => {
    if (!visitStartTime) return '';
    const start = new Date(visitStartTime);
    const mins = Math.round((Date.now() - start.getTime()) / 60000);
    return mins < 60 ? `${mins} min` : `${Math.floor(mins / 60)}h ${mins % 60}m`;
  };

  // ─── Select Store ───
  if (step === 'select') {
    return (
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="sm" onClick={onClose}><ArrowLeft className="w-4 h-4" /></Button>
          <h2 className="text-xl font-semibold">Store Visit</h2>
        </div>
        <p className="text-sm text-muted-foreground">Select the store you are visiting</p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {stores.map(store => (
            <Card key={store.storeId} className="cursor-pointer hover:shadow-md transition-shadow border-2 hover:border-primary"
              onClick={() => { setSelectedStore(store); setStep('photo'); }} data-testid={`visit-store-${store.storeId}`}>
              <CardContent className="py-4">
                <div className="flex items-center gap-3">
                  <Store className="w-8 h-8 text-primary" />
                  <div><div className="font-semibold">{store.name}</div><div className="text-xs text-muted-foreground">{store.storeId}</div></div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    );
  }

  // ─── Storefront Photo ───
  if (step === 'photo') {
    return (
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="sm" onClick={() => setStep('select')}><ArrowLeft className="w-4 h-4" /></Button>
          <h2 className="text-xl font-semibold">{selectedStore.name}</h2>
        </div>
        <Card>
          <CardHeader><CardTitle className="text-lg">Storefront Photo</CardTitle>
            <CardDescription>Take a photo of the store front to begin</CardDescription></CardHeader>
          <CardContent className="space-y-4">
            <input type="file" accept="image/*" capture="environment" ref={fileRef} onChange={handlePhotoCapture} className="hidden" />
            {storefrontPhoto ? (
              <div className="space-y-3">
                <img src={storefrontPhoto} alt="Storefront" className="w-full max-h-64 object-contain rounded-lg border" />
                <Button variant="outline" size="sm" onClick={() => fileRef.current?.click()} className="w-full"><Camera className="w-4 h-4 mr-2" />Retake</Button>
              </div>
            ) : (
              <Button variant="outline" onClick={() => fileRef.current?.click()} className="w-full h-32 border-dashed" disabled={uploading}>
                <div className="flex flex-col items-center gap-2"><Camera className="w-10 h-10" /><span>{uploading ? 'Processing...' : 'Take Storefront Photo'}</span></div>
              </Button>
            )}
            <div className="flex items-center gap-2 p-3 bg-blue-50 rounded-lg text-sm text-blue-700">
              <MapPin className="w-4 h-4 flex-shrink-0" /><span>Your location will be verified</span>
            </div>
            <Button onClick={handleStartVisit} disabled={!storefrontPhoto || submitting} className="w-full btn-primary">
              {submitting ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Verifying...</> : 'Start Visit'}
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  // ─── Checklist ───
  if (step === 'checklist') {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-semibold">{selectedStore?.name} — Checklist</h2>
          <div className="flex items-center gap-1 text-sm text-muted-foreground"><Clock className="w-4 h-4" />{getElapsedTime()}</div>
        </div>
        <p className="text-sm text-muted-foreground">Rate each parameter 1-10</p>
        <div className="space-y-4">
          {checklist.map((item, idx) => (
            <Card key={item.id} data-testid={`checklist-rating-${item.id}`}>
              <CardContent className="py-4 space-y-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-primary/10 text-primary">#{idx + 1}</span>
                  <span className="font-semibold">{item.title}</span>
                </div>
                {item.description && <p className="text-xs text-muted-foreground">{item.description}</p>}
                <div className="space-y-2">
                  <div className="flex justify-between items-center"><Label className="text-sm">Rating</Label>
                    <span className="text-2xl font-bold text-primary">{ratings[item.id]?.rating || 5}</span></div>
                  <Slider value={[ratings[item.id]?.rating || 5]} onValueChange={([v]) => setRatings(prev => ({ ...prev, [item.id]: { ...prev[item.id], rating: v } }))}
                    min={1} max={10} step={1} />
                  <div className="flex justify-between text-xs text-muted-foreground"><span>1 — Poor</span><span>10 — Excellent</span></div>
                </div>
                <div><Label className="text-xs">Comment (optional)</Label>
                  <Textarea rows={1} placeholder="Observations..." value={ratings[item.id]?.comment || ''}
                    onChange={(e) => setRatings(prev => ({ ...prev, [item.id]: { ...prev[item.id], comment: e.target.value } }))} /></div>
                <div><Label className="text-xs">{item.photoRequired ? 'Photo (required)' : 'Photo (optional)'}</Label>
                  {item.photoRequired && !ratings[item.id]?.photo && (
                    <p className="text-xs text-red-500 mt-0.5">Photo is mandatory for this item</p>
                  )}
                  {ratings[item.id]?.photo ? (
                    <img src={ratings[item.id].photo} alt="Rating" className="h-20 mt-1 rounded border object-contain" />
                  ) : (
                    <div className="mt-1"><label className="cursor-pointer"><input type="file" accept="image/*" capture="environment" className="hidden"
                      onChange={(e) => handleRatingPhotoCapture(item.id, e)} />
                      <Button variant={item.photoRequired ? 'default' : 'outline'} size="sm" asChild><span><Camera className="w-3 h-3 mr-1" />{item.photoRequired ? 'Take Photo *' : 'Add Photo'}</span></Button></label></div>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
        <Button onClick={handleSubmitChecklist} disabled={submitting} className="w-full btn-primary" data-testid="submit-checklist-btn">
          {submitting ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Submitting...</> : 'Submit Checklist'}
        </Button>
      </div>
    );
  }

  // ─── Checkout ───
  if (step === 'checkout') {
    return (
      <div className="space-y-6 py-6">
        <div className="text-center">
          <CheckCircle className="w-12 h-12 text-green-500 mx-auto" />
          <h2 className="text-xl font-semibold mt-2">Checklist Completed!</h2>
          <p className="text-muted-foreground">Time at store: <strong>{getElapsedTime()}</strong></p>
        </div>

        {/* Promoter Verification */}
        {selectedStore && (
          <PromoterVerification storeId={selectedStore.storeId} />
        )}

        {/* Checkout */}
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
  }

  // ─── Done ───
  return (
    <div className="text-center py-12 space-y-4">
      <CheckCircle className="w-16 h-16 text-green-500 mx-auto" />
      <h2 className="text-xl font-semibold">Visit Completed!</h2>
      <p className="text-muted-foreground">Your store visit report has been submitted.</p>
      <Button onClick={onClose} className="btn-primary">Back to Dashboard</Button>
    </div>
  );
};

export default StoreVisitFlow;
