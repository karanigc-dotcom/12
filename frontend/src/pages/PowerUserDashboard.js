import { useState, useEffect } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { useQuery } from '@tanstack/react-query';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { LogOut, BarChart3, TrendingUp, Image, Smartphone, MapPin, Store, Bot, UserCheck, Tag, Zap, Target, Mic, ClipboardCheck } from 'lucide-react';
import AdminAnalytics from '@/components/admin/AdminAnalytics';
import AdminDetailedAnalytics from '@/components/admin/AdminDetailedAnalytics';
import AdminSubmissions from '@/components/admin/AdminSubmissions';
import PowerMobileAudit from '@/components/power/PowerMobileAudit';
import AttendanceReport from '@/components/admin/AttendanceReport';
import VisitReports from '@/components/admin/VisitReports';
import AIAssistant from '@/components/admin/AIAssistant';
import PromoterDashboard from '@/components/admin/PromoterDashboard';
import AttendanceAnalytics from '@/components/admin/AttendanceAnalytics';
import PromoterAuditLog from '@/components/admin/PromoterAuditLog';
import LeadReporting from '@/components/crm/LeadReporting';
import PowerLeads from '@/components/power/PowerLeads';
import VoiceNotesDashboard from '@/components/crm/VoiceNotesDashboard';
import DailyTracker from '@/components/admin/DailyTracker';
import TelegramLinkButton from '@/components/shared/TelegramLinkButton';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const PowerVoiceNotes = () => {
  const { data: filterOptions } = useQuery({
    queryKey: ['leads', 'filter-options'],
    queryFn: async () => { const { data } = await axios.get(`${API}/leads/filter-options`); return data; },
    staleTime: 60_000,
  });
  return <VoiceNotesDashboard filterOptions={filterOptions} />;
};

const PowerUserDashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();

  const { data: stats } = useQuery({
    queryKey: ['power', 'analytics'],
    queryFn: async () => { const { data } = await axios.get(`${API}/power/analytics`); return data; },
    staleTime: 30_000,
  });

  const navItems = [
    { path: '/power', label: 'Overview', icon: BarChart3 },
    { path: '/power/daily-tracker', label: 'Daily Tracker', icon: ClipboardCheck },
    { path: '/power/analytics', label: 'Analytics', icon: TrendingUp },
    { path: '/power/submissions', label: 'Submissions', icon: Image },
    { path: '/power/mobile-audit', label: 'Mobile Audit', icon: Smartphone },
    { path: '/power/attendance', label: 'Attendance', icon: MapPin },
    { path: '/power/visit-reports', label: 'Visit Reports', icon: Store },
    { path: '/power/leads', label: 'CRM Leads', icon: Target },
    { path: '/power/lead-reports', label: 'Lead Reports', icon: Zap },
    { path: '/power/voice-notes', label: 'Voice Notes', icon: Mic },
    { path: '/power/promoter-dashboard', label: 'Attendance', icon: UserCheck },
    { path: '/power/promoter-log', label: 'Promoter Log', icon: UserCheck },
    { path: '/power/ai-assistant', label: 'AI Assistant', icon: Bot },
  ];

  return (
    <div className="min-h-screen bg-surface">
      <nav className="bg-white border-b border-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <div className="flex items-center space-x-4 min-w-0 flex-1">
              <h1 className="text-xl font-bold text-primary whitespace-nowrap">VALUE PLUS</h1>
              <div className="hidden md:flex space-x-0.5 overflow-x-auto flex-1 pb-1" style={{scrollbarWidth: 'thin'}}>
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname === item.path;
                  return (
                    <Link key={item.path} to={item.path}>
                      <Button variant={isActive ? 'secondary' : 'ghost'} size="sm"
                        className="flex items-center gap-1 whitespace-nowrap px-2.5"
                        data-testid={`nav-${item.label.toLowerCase().replace(' ', '-')}`}>
                        <Icon className="w-3.5 h-3.5" /><span className="text-xs">{item.label}</span>
                      </Button>
                    </Link>
                  );
                })}
              </div>
            </div>
            <div className="flex items-center space-x-4">
              <span className="text-sm text-muted-foreground hidden lg:block">{user?.email}</span>
              <TelegramLinkButton />
              <Button variant="outline" size="sm" onClick={() => { logout(); toast.success('Logged out'); }} data-testid="logout-button">
                <LogOut className="w-4 h-4 mr-2" />Logout
              </Button>
            </div>
          </div>
        </div>
        {/* Mobile Navigation */}
        <div className="md:hidden border-t border-border overflow-x-auto" style={{scrollbarWidth: 'thin'}}>
          <div className="flex py-1 px-2 gap-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path;
              return (
                <Link key={item.path} to={item.path}>
                  <button className={`flex flex-col items-center px-2.5 py-1.5 rounded-md text-[10px] whitespace-nowrap transition-colors ${
                    isActive ? 'bg-primary/10 text-primary font-medium' : 'text-muted-foreground'
                  }`} data-testid={`nav-mobile-${item.label.toLowerCase().replace(' ', '-')}`}>
                    <Icon className="w-4 h-4 mb-0.5" />
                    {item.label}
                  </button>
                </Link>
              );
            })}
          </div>
        </div>
      </nav>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <TelegramLinkButton prominent />
        <Routes>
          <Route path="/" element={<AdminAnalytics stats={stats} apiPrefix="/api/power" />} />
          <Route path="/daily-tracker" element={<DailyTracker apiPrefix={`${API}/power`} />} />
          <Route path="/analytics" element={<AdminDetailedAnalytics apiPrefix="/api/power" />} />
          <Route path="/submissions" element={<AdminSubmissions apiPrefix="/api/power" />} />
          <Route path="/mobile-audit" element={<PowerMobileAudit />} />
          <Route path="/attendance" element={<AttendanceReport apiPrefix="/api/power" />} />
          <Route path="/visit-reports" element={<VisitReports apiPrefix="/api/power" />} />
          <Route path="/leads" element={<PowerLeads />} />
          <Route path="/lead-reports" element={<LeadReporting />} />
          <Route path="/voice-notes" element={<PowerVoiceNotes />} />
          <Route path="/promoter-dashboard" element={<AttendanceAnalytics apiPrefix="/api/power" />} />
          <Route path="/promoter-log" element={<PromoterAuditLog apiPrefix="/api/power" />} />
          <Route path="/ai-assistant" element={<AIAssistant />} />
        </Routes>
      </main>
    </div>
  );
};

export default PowerUserDashboard;
