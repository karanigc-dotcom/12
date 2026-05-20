import { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { toast } from 'sonner';
import { compressImage } from '@/utils/imageCompression';
import { LogOut, Camera, CheckCircle, MapPin, Loader2, UserCheck, Clock, DollarSign, Zap, Landmark, IndianRupee, TrendingUp } from 'lucide-react';
import MyIncentives from '@/components/promoter/MyIncentives';
import MyPayouts from '@/components/promoter/MyPayouts';
import MyDailySales from '@/components/sales/MyDailySales';
import BankDetailsDialog from '@/components/promoter/BankDetailsDialog';
import PromoterLeads from '@/components/promoter/PromoterLeads';
import NewsflashBanner from '@/components/shared/NewsflashBanner';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const getCategoryStyle = (category) => {
  if (category === 'Mobile') return 'bg-blue-100 text-blue-700';
  if (category === 'Finance') return 'bg-purple-100 text-purple-700';
  return 'bg-green-100 text-green-700';
};

const PromoterDashboardPage = () => {
  const { user, logout } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [photo, setPhoto] = useState(null);
  const [activeTab, setActiveTab] = useState('attendance');
  const [bankDetails, setBankDetails] = useState(null);
  const [bankDialogOpen, setBankDialogOpen] = useState(false);
  // Bumped every time the user explicitly lands on Payouts via a deep-link;
  // <MyPayouts> reacts to this by scrolling to the awaiting-pay action.
  const [scrollPayoutsToken, setScrollPayoutsToken] = useState(0);
  const fileRef = useRef(null);

  const fetchToday = useCallback(async () => {
    setLoading(true);
    try { const r = await axios.get(`${API}/promoter/today`); setData(r.data); }
    catch (err) { devLog('Dashboard fetch error:', err.message); }
    finally { setLoading(false); }
  }, []);

  const fetchBank = useCallback(async () => {
    try {
      const r = await axios.get(`${API}/promoter/bank-details`);
      // Endpoint returns either the full doc OR {promoterId, configured:false}
      // — only treat as "configured" when bankAccNo is actually present.
      setBankDetails(r.data?.bankAccNo ? r.data : null);
    } catch (err) {
      devLog('Bank details fetch error:', err.message);
    }
  }, []);

  useEffect(() => { fetchToday(); fetchBank(); }, [fetchToday, fetchBank]);

  // ── Deep-link: ?tab=payouts (sent by Telegram digest's "Open Payouts" button)
  // Switch to the Payouts tab on mount, bump a scroll token so MyPayouts can
  // scroll to its action section, then strip the query params from the URL
  // (so a refresh doesn't re-bounce the user every time).
  useEffect(() => {
    const tab = searchParams.get('tab');
    if (tab === 'payouts') {
      setActiveTab('payouts');
      setScrollPayoutsToken(t => t + 1);
      // Clear params for a clean URL after the jump
      const next = new URLSearchParams(searchParams);
      next.delete('tab');
      next.delete('src');
      setSearchParams(next, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handlePhoto = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try { setPhoto(await compressImage(file, { maxWidth: 800, maxHeight: 800, quality: 0.7 })); }
    catch (err) { toast.error('Failed to process photo'); }
  };

  const getLocation = () => new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(
      p => resolve({ latitude: p.coords.latitude, longitude: p.coords.longitude }),
      () => reject(new Error('Location access denied. Please enable GPS.')),
      { enableHighAccuracy: true, timeout: 10000 }
    );
  });

  const handleMarkAttendance = async () => {
    if (!photo) { toast.error('Please take a selfie first'); return; }
    setSubmitting(true);
    try {
      toast.info('Verifying your location...');
      const loc = await getLocation();
      const r = await axios.post(`${API}/promoter/mark-attendance`, { photo, latitude: loc.latitude, longitude: loc.longitude });
      toast.success(r.data.message);
      fetchToday();
    } catch (e) { toast.error(e.response?.data?.detail || e.message || 'Failed'); }
    finally { setSubmitting(false); }
  };

  if (loading) return <div className="min-h-screen flex items-center justify-center text-muted-foreground">Loading...</div>;

  const promoter = data?.promoter;
  const marked = data?.marked;

  return (
    <div className="min-h-screen bg-surface">
      <nav className="bg-white border-b border-border">
        <div className="max-w-lg mx-auto px-4 py-4 flex justify-between items-center">
          <div>
            <h1 className="text-xl font-bold text-primary">VALUE PLUS</h1>
            <p className="text-xs text-muted-foreground">{promoter?.name} — {promoter?.brand}</p>
          </div>
          <Button variant="outline" size="sm" onClick={() => { logout(); toast.success('Logged out'); }}><LogOut className="w-4 h-4" /></Button>
        </div>
      </nav>

      <main className="max-w-lg mx-auto px-4 py-6 space-y-4">
        {/* Newsflash */}
        <NewsflashBanner />

        {/* Bank details prompt — non-blocking; dismissible by visiting Payouts tab */}
        {!bankDetails && (
          <Card className="border-amber-300 bg-amber-50/50" data-testid="bank-prompt-banner">
            <CardContent className="py-3 flex items-center gap-3">
              <Landmark className="w-5 h-5 text-amber-600 flex-shrink-0" />
              <div className="flex-1 min-w-0">
                <div className="text-sm font-medium text-amber-900">Add your bank details</div>
                <div className="text-[11px] text-amber-700">Required to receive incentive payouts.</div>
              </div>
              <Button size="sm" className="bg-amber-600 hover:bg-amber-700 text-white" onClick={() => setBankDialogOpen(true)} data-testid="bank-prompt-cta">
                Add now
              </Button>
            </CardContent>
          </Card>
        )}

        {/* Info Card */}
        <Card>
          <CardContent className="py-4">
            <div className="flex items-center gap-3">
              <UserCheck className="w-8 h-8 text-primary" />
              <div>
                <div className="font-semibold">{promoter?.name}</div>
                <div className="text-xs text-muted-foreground">{promoter?.brand} — {promoter?.storeName}</div>
                <span className={`px-2 py-0.5 text-[10px] rounded-full ${getCategoryStyle(promoter?.category)}`}>{promoter?.category}</span>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Tab Navigation */}
        <div className="flex gap-2 bg-white rounded-lg p-1 border border-border overflow-x-auto">
          {[
            { key: 'attendance', label: 'Attendance', icon: Clock },
            { key: 'mysales', label: 'My Sales', icon: TrendingUp },
            { key: 'leads', label: 'Leads', icon: Zap },
            { key: 'incentives', label: 'Incentives', icon: DollarSign },
            { key: 'payouts', label: 'Payouts', icon: IndianRupee },
          ].map((tab) => {
            const Icon = tab.icon;
            return (
              <Button key={tab.key} variant={activeTab === tab.key ? 'default' : 'ghost'} size="sm"
                className="flex-1 text-xs whitespace-nowrap" onClick={() => setActiveTab(tab.key)}
                data-testid={`promo-tab-${tab.key}`}>
                <Icon className="w-3.5 h-3.5 mr-1" />{tab.label}
              </Button>
            );
          })}
        </div>

        {/* Attendance Tab */}
        {activeTab === 'attendance' && (
          <>
            {marked ? (
              <Card className="border-green-200 bg-green-50">
                <CardContent className="py-8 text-center">
                  <CheckCircle className="w-16 h-16 text-green-500 mx-auto mb-3" />
                  <h2 className="text-lg font-semibold text-green-700">Attendance Marked!</h2>
                  <p className="text-muted-foreground mt-1">Time In: {data.attendance?.timeIn}</p>
                  <p className="text-xs text-muted-foreground mt-2">{data.date}</p>
                </CardContent>
              </Card>
            ) : (
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg flex items-center gap-2"><Clock className="w-5 h-5 text-primary" />Mark Attendance</CardTitle>
                  <CardDescription>Take a selfie to mark your attendance for today</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <input type="file" accept="image/*" capture="user" ref={fileRef} onChange={handlePhoto} className="hidden" />

                  {photo ? (
                    <div className="space-y-3 text-center">
                      <img src={photo} alt="Selfie" className="w-32 h-32 rounded-full mx-auto object-cover border-4 border-primary" />
                      <Button variant="outline" size="sm" onClick={() => fileRef.current?.click()}>
                        <Camera className="w-4 h-4 mr-2" />Retake
                      </Button>
                    </div>
                  ) : (
                    <Button variant="outline" onClick={() => fileRef.current?.click()} className="w-full h-32 border-dashed">
                      <div className="flex flex-col items-center gap-2"><Camera className="w-10 h-10" /><span>Take Selfie</span></div>
                    </Button>
                  )}

                  <div className="flex items-center gap-2 p-3 bg-blue-50 rounded-lg text-sm text-blue-700">
                    <MapPin className="w-4 h-4 flex-shrink-0" /><span>Your location will be verified</span>
                  </div>

                  <Button onClick={handleMarkAttendance} disabled={!photo || submitting} className="w-full btn-primary">
                    {submitting ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Marking...</> : <><CheckCircle className="w-4 h-4 mr-2" />Mark Present</>}
                  </Button>
                </CardContent>
              </Card>
            )}
          </>
        )}

        {/* My Leads Tab */}
        {activeTab === 'leads' && <PromoterLeads />}

        {/* My Sales Tab */}
        {activeTab === 'mysales' && <MyDailySales />}

        {/* Incentives Tab */}
        {activeTab === 'incentives' && <MyIncentives />}

        {/* Payouts Tab */}
        {activeTab === 'payouts' && (
          <MyPayouts
            bankDetails={bankDetails}
            onBankSaved={fetchBank}
            scrollToken={scrollPayoutsToken}
          />
        )}
      </main>

      {/* Root-level dialog — opened from the dismiss-prompt banner above */}
      <BankDetailsDialog
        open={bankDialogOpen}
        onOpenChange={setBankDialogOpen}
        initialData={bankDetails}
        onSaved={fetchBank}
      />
    </div>
  );
};

export default PromoterDashboardPage;
