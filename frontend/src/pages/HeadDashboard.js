import { useState, useMemo } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { useQuery } from '@tanstack/react-query';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { LogOut, List, BarChart3, Smartphone, AlertTriangle, MapPin, UserCheck, Bot, Zap, ClipboardCheck, TrendingUp } from 'lucide-react';
import DetailedAnalytics from '@/components/head/DetailedAnalytics';
import HeadMobileAudit from '@/components/head/HeadMobileAudit';
import QuickReview from '@/components/head/QuickReview';
import FailedAuditResolutions from '@/components/head/FailedAuditResolutions';
import StoreVisitFlow from '@/components/head/StoreVisitFlow';
import HeadPromoterMaster from '@/components/head/HeadPromoterMaster';
import PromoterAuditLog from '@/components/admin/PromoterAuditLog';
import AIAssistant from '@/components/admin/AIAssistant';
import HeadSubmissionsView from '@/components/head/HeadSubmissionsView';
import SubmissionReviewDialog from '@/components/head/SubmissionReviewDialog';
import HeadLeads from '@/components/head/HeadLeads';
import DailyTracker from '@/components/admin/DailyTracker';
import ClusterSalesMis from '@/components/sales/ClusterSalesMis';
import TelegramLinkButton from '@/components/shared/TelegramLinkButton';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const navItems = [
  { path: '/head', label: 'Submissions', icon: List },
  { path: '/head/daily-tracker', label: 'Daily Tracker', icon: ClipboardCheck },
  { path: '/head/cluster-sales', label: 'Cluster Sales', icon: TrendingUp },
  { path: '/head/leads', label: 'Leads', icon: Zap },
  { path: '/head/mobile-audit', label: 'Mobile Audit', icon: Smartphone },
  { path: '/head/failed-audits', label: 'Failed Audits', icon: AlertTriangle },
  { path: '/head/promoters', label: 'Promoters', icon: UserCheck },
  { path: '/head/promoter-log', label: 'Promoter Log', icon: UserCheck },
  { path: '/head/ai-assistant', label: 'AI Assistant', icon: Bot },
  { path: '/head/analytics', label: 'Analytics', icon: BarChart3 },
];

const HeadDashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [period, setPeriod] = useState('daily');
  const [selectedSubmission, setSelectedSubmission] = useState(null);
  const [quickReviewOpen, setQuickReviewOpen] = useState(false);
  const [storeVisitMode, setStoreVisitMode] = useState(false);

  const isSubmissionsPage = location.pathname === '/head' || location.pathname === '/head/submissions';

  const { data: submissions = [], refetch: refetchSubmissions } = useQuery({
    queryKey: ['head', 'submissions', period],
    queryFn: async () => { const { data } = await axios.get(`${API}/head/submissions?period=${period}`); return data; },
    enabled: isSubmissionsPage,
    staleTime: 20_000,
  });
  const { data: analytics } = useQuery({
    queryKey: ['head', 'analytics', period],
    queryFn: async () => { const { data } = await axios.get(`${API}/head/analytics?period=${period}`); return data; },
    enabled: isSubmissionsPage,
    staleTime: 30_000,
  });

  const fetchData = (selectedPeriod) => { setPeriod(selectedPeriod || 'daily'); };

  const handleSubmissionClick = async (submission) => {
    try {
      const r = await axios.get(`${API}/head/submission/${submission.id}`);
      setSelectedSubmission(r.data);
    } catch (err) {
      setSelectedSubmission(submission);
    }
  };

  const handleLogout = () => {
    logout();
    toast.success('Logged out successfully');
  };

  const pendingSubmissions = useMemo(
    () => submissions.filter((s) => s.status === 'pending'),
    [submissions]
  );

  return (
    <div className="min-h-screen bg-surface">
      <nav className="bg-white border-b border-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <div className="flex items-center space-x-8">
              <div>
                <h1 className="text-lg sm:text-2xl font-bold text-primary">VALUE PLUS</h1>
                <p className="text-xs text-muted-foreground">{user?.email}</p>
              </div>
              {/* Desktop Navigation */}
              <div className="hidden md:flex space-x-1">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname === item.path;
                  return (
                    <Link key={item.path} to={item.path}>
                      <Button
                        variant={isActive ? 'secondary' : 'ghost'}
                        className="flex items-center space-x-2"
                        data-testid={`nav-${item.label.toLowerCase()}`}
                      >
                        <Icon className="w-4 h-4" />
                        <span>{item.label}</span>
                      </Button>
                    </Link>
                  );
                })}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Button onClick={() => setStoreVisitMode(true)} className="btn-primary" size="sm" data-testid="store-visit-btn">
                <MapPin className="w-4 h-4 sm:mr-2" />
                <span className="hidden sm:inline">Store Visit</span>
              </Button>
              <TelegramLinkButton />
              <Button variant="outline" size="sm" onClick={handleLogout} data-testid="logout-button">
                <LogOut className="w-4 h-4 sm:mr-2" />
                <span className="hidden sm:inline">Logout</span>
              </Button>
            </div>
          </div>
        </div>

        {/* Mobile Navigation Bar */}
        <div className="md:hidden border-t border-border">
          <div className="flex justify-around py-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path;
              return (
                <Link key={item.path} to={item.path} className="flex-1">
                  <button
                    className={`w-full flex flex-col items-center py-2 px-1 rounded-lg transition-colors ${
                      isActive
                        ? 'bg-primary/10 text-primary'
                        : 'text-muted-foreground hover:bg-gray-100'
                    }`}
                    data-testid={`nav-mobile-${item.label.toLowerCase()}`}
                  >
                    <Icon className="w-5 h-5" />
                    <span className="text-xs mt-1 font-medium">{item.label}</span>
                  </button>
                </Link>
              );
            })}
          </div>
        </div>
      </nav>

      {storeVisitMode ? (
        <main className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <StoreVisitFlow onClose={() => setStoreVisitMode(false)} />
        </main>
      ) : (
        <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <TelegramLinkButton prominent />
          <Routes>
            <Route path="/" element={
              <HeadSubmissionsView
                submissions={submissions}
                analytics={analytics}
                period={period}
                onPeriodChange={fetchData}
                onQuickReviewOpen={() => setQuickReviewOpen(true)}
                onSubmissionClick={handleSubmissionClick}
              />
            } />
            <Route path="/submissions" element={
              <HeadSubmissionsView
                submissions={submissions}
                analytics={analytics}
                period={period}
                onPeriodChange={fetchData}
                onQuickReviewOpen={() => setQuickReviewOpen(true)}
                onSubmissionClick={handleSubmissionClick}
              />
            } />
            <Route path="/mobile-audit" element={<HeadMobileAudit />} />
            <Route path="/daily-tracker" element={<DailyTracker apiPrefix={`${API}/head`} />} />
            <Route path="/cluster-sales" element={<ClusterSalesMis />} />
            <Route path="/leads" element={<HeadLeads />} />
            <Route path="/failed-audits" element={<FailedAuditResolutions />} />
            <Route path="/promoters" element={<HeadPromoterMaster />} />
            <Route path="/promoter-log" element={<PromoterAuditLog apiPrefix="/api/head" />} />
            <Route path="/ai-assistant" element={<AIAssistant />} />
            <Route path="/analytics" element={<DetailedAnalytics />} />
          </Routes>
        </main>
      )}

      <SubmissionReviewDialog
        submission={selectedSubmission}
        onClose={() => setSelectedSubmission(null)}
        onReviewComplete={refetchSubmissions}
      />

      {/* Quick Review Mode */}
      <QuickReview
        isOpen={quickReviewOpen}
        onClose={() => setQuickReviewOpen(false)}
        submissions={submissions}
        onReviewComplete={refetchSubmissions}
        submissionsQueryKey={['head', 'submissions', period]}
      />

      {/* Mobile Floating Action Button for Quick Review */}
      {pendingSubmissions.length > 0 && !quickReviewOpen && (
        <button
          onClick={() => setQuickReviewOpen(true)}
          className="fixed bottom-20 right-4 md:hidden z-50 flex items-center gap-2 px-4 py-3 bg-gradient-to-r from-yellow-500 to-orange-500 text-white rounded-full shadow-lg hover:shadow-xl transition-all active:scale-95"
          data-testid="quick-review-fab"
        >
          <Zap className="w-5 h-5" />
          <span className="font-semibold">{pendingSubmissions.length}</span>
        </button>
      )}
    </div>
  );
};

export default HeadDashboard;
