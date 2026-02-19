import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Slider } from '@/components/ui/slider';
import { toast } from 'sonner';
import { compressImage } from '@/utils/imageCompression';
import {
  MapPin, Camera, Store, ArrowLeft, CheckCircle, Upload, Star, Loader2
} from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const StoreVisitFlow = ({ onClose }) => {
  const [step, setStep] = useState('select'); // select | photo | checklist | done
  const [stores, setStores] = useState([]);
  const [selectedStore, setSelectedStore] = useState(null);
  const [storefrontPhoto, setStorefrontPhoto] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [visitId, setVisitId] = useState(null);
  const [checklist, setChecklist] = useState([]);
  const [ratings, setRatings] = useState({});
  const fileRef = useRef(null);

  useEffect(() => {
    fetchStores();
    fetchChecklist();
  }, []);

  const fetchStores = async () => {
    try {
      const res = await axios.get(`${API}/head/visit-stores`);
      setStores(res.data);
    } catch (e) { console.error(e); }
  };

  const fetchChecklist = async () => {
    try {
      const res = await axios.get(`${API}/head/visit-checklist`);
      setChecklist(res.data);
      // Init ratings
      const init = {};
      res.data.forEach(item => { init[item.id] = { rating: 5, comment: '', photo: null }; });
      setRatings(init);
    } catch (e) { console.error(e); }
  };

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
    try {
      const compressed = await compressImage(file, { maxWidth: 1600, maxHeight: 1600, quality: 0.8 });
      setStorefrontPhoto(compressed);
    } catch { toast.error('Failed to process photo'); }
    finally { setUploading(false); }
  };

  const handleStartVisit = async () => {
    if (!storefrontPhoto) { toast.error('Please take a storefront photo'); return; }
    setSubmitting(true);
    try {
      toast.info('Verifying your location...');
      const loc = await getLocation();
      const res = await axios.post(`${API}/head/visit/start`, {
        storeId: selectedStore.storeId,
        storefrontPhoto,
        latitude: loc.latitude,
        longitude: loc.longitude,
      });
      setVisitId(res.data.id);
      setStep('checklist');
      toast.success('Visit started! Now complete the checklist.');
    } catch (e) {
      toast.error(e.response?.data?.detail || e.message || 'Failed to start visit');
    } finally { setSubmitting(false); }
  };

  const handleRatingPhotoCapture = async (itemId, e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const compressed = await compressImage(file, { maxWidth: 1200, maxHeight: 1200, quality: 0.7 });
      setRatings(prev => ({ ...prev, [itemId]: { ...prev[itemId], photo: compressed } }));
    } catch { toast.error('Failed to process photo'); }
  };

  const handleSubmitChecklist = async () => {
    setSubmitting(true);
    try {
      const ratingsList = checklist.map(item => ({
        checklistItemId: item.id,
        rating: ratings[item.id]?.rating || 5,
        comment: ratings[item.id]?.comment || null,
        photo: ratings[item.id]?.photo || null,
      }));
      const res = await axios.post(`${API}/head/visit/submit`, { visitId, ratings: ratingsList });
      toast.success(`Visit submitted! Average rating: ${res.data.averageRating}/10`);
      setStep('done');
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to submit');
    } finally { setSubmitting(false); }
  };

  // ─── Step: Select Store ───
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
              onClick={() => { setSelectedStore(store); setStep('photo'); }}
              data-testid={`visit-store-${store.storeId}`}>
              <CardContent className="py-4">
                <div className="flex items-center gap-3">
                  <Store className="w-8 h-8 text-primary" />
                  <div>
                    <div className="font-semibold">{store.name}</div>
                    <div className="text-xs text-muted-foreground">{store.storeId}</div>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    );
  }

  // ─── Step: Storefront Photo ───
  if (step === 'photo') {
    return (
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="sm" onClick={() => setStep('select')}><ArrowLeft className="w-4 h-4" /></Button>
          <h2 className="text-xl font-semibold">{selectedStore.name}</h2>
        </div>
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Storefront Photo</CardTitle>
            <CardDescription>Take a photo of the store front to begin your visit</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <input type="file" accept="image/*" capture="environment" ref={fileRef}
              onChange={handlePhotoCapture} className="hidden" />
            {storefrontPhoto ? (
              <div className="space-y-3">
                <img src={storefrontPhoto} alt="Storefront" className="w-full max-h-64 object-contain rounded-lg border" />
                <Button variant="outline" size="sm" onClick={() => fileRef.current?.click()} className="w-full">
                  <Camera className="w-4 h-4 mr-2" />Retake Photo
                </Button>
              </div>
            ) : (
              <Button variant="outline" onClick={() => fileRef.current?.click()} className="w-full h-32 border-dashed" disabled={uploading}>
                <div className="flex flex-col items-center gap-2">
                  <Camera className="w-10 h-10" />
                  <span>{uploading ? 'Processing...' : 'Take Storefront Photo'}</span>
                </div>
              </Button>
            )}
            <div className="flex items-center gap-2 p-3 bg-blue-50 rounded-lg text-sm text-blue-700">
              <MapPin className="w-4 h-4 flex-shrink-0" />
              <span>Your location will be verified when you proceed</span>
            </div>
            <Button onClick={handleStartVisit} disabled={!storefrontPhoto || submitting} className="w-full btn-primary">
              {submitting ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Verifying...</> : 'Start Visit Checklist'}
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  // ─── Step: Checklist ───
  if (step === 'checklist') {
    return (
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <h2 className="text-xl font-semibold">{selectedStore.name} — Checklist</h2>
        </div>
        <p className="text-sm text-muted-foreground">Rate each parameter on a scale of 1-10</p>

        <div className="space-y-4">
          {checklist.map((item, idx) => (
            <Card key={item.id} data-testid={`checklist-rating-${item.id}`}>
              <CardContent className="py-4 space-y-3">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-primary/10 text-primary">#{idx + 1}</span>
                  <span className="font-semibold">{item.title}</span>
                </div>
                {item.description && <p className="text-xs text-muted-foreground">{item.description}</p>}

                {/* Rating slider */}
                <div className="space-y-2">
                  <div className="flex justify-between items-center">
                    <Label className="text-sm">Rating</Label>
                    <span className="text-2xl font-bold text-primary">{ratings[item.id]?.rating || 5}</span>
                  </div>
                  <Slider
                    value={[ratings[item.id]?.rating || 5]}
                    onValueChange={([v]) => setRatings(prev => ({ ...prev, [item.id]: { ...prev[item.id], rating: v } }))}
                    min={1} max={10} step={1}
                    data-testid={`rating-slider-${item.id}`}
                  />
                  <div className="flex justify-between text-xs text-muted-foreground"><span>1 — Poor</span><span>10 — Excellent</span></div>
                </div>

                {/* Optional comment */}
                <div>
                  <Label className="text-xs">Comment (optional)</Label>
                  <Textarea rows={1} placeholder="Any observations..."
                    value={ratings[item.id]?.comment || ''}
                    onChange={(e) => setRatings(prev => ({ ...prev, [item.id]: { ...prev[item.id], comment: e.target.value } }))}
                  />
                </div>

                {/* Optional photo */}
                <div>
                  <Label className="text-xs">Photo (optional)</Label>
                  {ratings[item.id]?.photo ? (
                    <div className="mt-1">
                      <img src={ratings[item.id].photo} alt="Rating" className="h-20 rounded border object-contain" />
                    </div>
                  ) : (
                    <div className="mt-1">
                      <label className="cursor-pointer">
                        <input type="file" accept="image/*" capture="environment" className="hidden"
                          onChange={(e) => handleRatingPhotoCapture(item.id, e)} />
                        <Button variant="outline" size="sm" asChild><span><Camera className="w-3 h-3 mr-1" />Add Photo</span></Button>
                      </label>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        <Button onClick={handleSubmitChecklist} disabled={submitting} className="w-full btn-primary" data-testid="submit-visit-btn">
          {submitting ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Submitting...</> : 'Submit Visit Report'}
        </Button>
      </div>
    );
  }

  // ─── Step: Done ───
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
