import { useState, useEffect } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { LogOut, BarChart3, TrendingUp, Image, Smartphone, MapPin, Store, Bot } from 'lucide-react';
import AdminAnalytics from '@/components/admin/AdminAnalytics';
import AdminDetailedAnalytics from '@/components/admin/AdminDetailedAnalytics';
import AdminSubmissions from '@/components/admin/AdminSubmissions';
import PowerMobileAudit from '@/components/power/PowerMobileAudit';
import AttendanceReport from '@/components/admin/AttendanceReport';
import VisitReports from '@/components/admin/VisitReports';
import AIAssistant from '@/components/admin/AIAssistant';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const PowerUserDashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [stats, setStats] = useState(null);

  useEffect(() => { fetchStats(); }, []);

  const fetchStats = async () => {
    try {
      const response = await axios.get(`${API}/power/analytics`);
      setStats(response.data);
    } catch (error) {
      console.error('Failed to fetch stats:', error);
    }
  };

  const navItems = [
    { path: '/power', label: 'Overview', icon: BarChart3 },
    { path: '/power/analytics', label: 'Analytics', icon: TrendingUp },
    { path: '/power/submissions', label: 'Submissions', icon: Image },
    { path: '/power/mobile-audit', label: 'Mobile Audit', icon: Smartphone },
    { path: '/power/attendance', label: 'Attendance', icon: MapPin },
    { path: '/power/visit-reports', label: 'Visit Reports', icon: Store },
    { path: '/power/ai-assistant', label: 'AI Assistant', icon: Bot },
  ];

  return (
    <div className="min-h-screen bg-surface">
      <nav className="bg-white border-b border-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <div className="flex items-center space-x-8">
              <h1 className="text-2xl font-bold text-primary">VALUE PLUS</h1>
              <div className="hidden md:flex space-x-1">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname === item.path;
                  return (
                    <Link key={item.path} to={item.path}>
                      <Button variant={isActive ? 'secondary' : 'ghost'} className="flex items-center space-x-2"
                        data-testid={`nav-${item.label.toLowerCase().replace(' ', '-')}`}>
                        <Icon className="w-4 h-4" /><span>{item.label}</span>
                      </Button>
                    </Link>
                  );
                })}
              </div>
            </div>
            <div className="flex items-center space-x-4">
              <span className="text-sm text-muted-foreground">{user?.email}</span>
              <Button variant="outline" size="sm" onClick={() => { logout(); toast.success('Logged out'); }} data-testid="logout-button">
                <LogOut className="w-4 h-4 mr-2" />Logout
              </Button>
            </div>
          </div>
        </div>
      </nav>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <Routes>
          <Route path="/" element={<PowerOverview stats={stats} />} />
          <Route path="/analytics" element={<PowerDetailedAnalytics />} />
          <Route path="/submissions" element={<PowerSubmissions />} />
          <Route path="/mobile-audit" element={<PowerMobileAudit />} />
          <Route path="/attendance" element={<AttendanceReport apiPrefix="/api/power" />} />
          <Route path="/visit-reports" element={<VisitReports apiPrefix="/api/power" />} />
          <Route path="/ai-assistant" element={<AIAssistant />} />
        </Routes>
      </main>
    </div>
  );
};

/* Wrappers that use /api/power/ endpoints instead of /api/admin/ */

const PowerOverview = ({ stats }) => {
  /* AdminAnalytics component uses its own API calls - we need to override them */
  /* We wrap it to pass stats and override the API prefix */
  return <AdminAnalytics stats={stats} apiPrefix="/api/power" />;
};

const PowerDetailedAnalytics = () => {
  return <AdminDetailedAnalytics apiPrefix="/api/power" />;
};

const PowerSubmissions = () => {
  return <AdminSubmissions apiPrefix="/api/power" />;
};

export default PowerUserDashboard;
