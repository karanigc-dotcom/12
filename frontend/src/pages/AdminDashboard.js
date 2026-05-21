import { useState } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { useQuery } from '@tanstack/react-query';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import {
  Users, ClipboardList, Store, LogOut, BarChart3, TrendingUp, Image, Smartphone,
  MapPin, ClipboardCheck, Menu, X, UserCheck, Tag, Bot, Megaphone, Target, Mic, Send, Upload, Sparkles, Database, AlertCircle
} from 'lucide-react';
import UsersManagement from '@/components/admin/UsersManagement';
import TasksManagement from '@/components/admin/TasksManagement';
import StoresManagement from '@/components/admin/StoresManagement';
import AdminAnalytics from '@/components/admin/AdminAnalytics';
import AdminDetailedAnalytics from '@/components/admin/AdminDetailedAnalytics';
import AdminSubmissions from '@/components/admin/AdminSubmissions';
import MobileInventoryManagement from '@/components/admin/MobileInventoryManagement';
import AttendanceReport from '@/components/admin/AttendanceReport';
import VisitChecklistManagement from '@/components/admin/VisitChecklistManagement';
import VisitReports from '@/components/admin/VisitReports';
import PromoterMaster from '@/components/admin/PromoterMaster';
import PromoterDashboard from '@/components/admin/PromoterDashboard';
import AttendanceAnalytics from '@/components/admin/AttendanceAnalytics';
import PromoterAuditLog from '@/components/admin/PromoterAuditLog';
import BrandMaster from '@/components/admin/BrandMaster';
import IncentiveManagement from '@/components/admin/IncentiveManagement';
import AIRuleImport from '@/components/admin/AIRuleImport';
import AggregatorRulesAndPayouts from '@/components/admin/AggregatorRulesAndPayouts';
import TargetsManagement from '@/components/admin/TargetsManagement';
import DbSnapshotManager from '@/components/admin/DbSnapshotManager';
import SalesDataUpload from '@/components/sales/SalesDataUpload';
import ClusterSalesMis from '@/components/sales/ClusterSalesMis';
import AIAssistant from '@/components/admin/AIAssistant';
import NewsflashAdmin from '@/components/admin/NewsflashAdmin';
import CrmLeadList from '@/components/crm/CrmLeadList';
import LeadCreateForm from '@/components/crm/LeadCreateForm';
import CrmDashboardView from '@/components/crm/CrmDashboardView';
import LeadReporting from '@/components/crm/LeadReporting';
import VoiceNotesDashboard from '@/components/crm/VoiceNotesDashboard';
import DailyTracker from '@/components/admin/DailyTracker';
import PermissionAudit from '@/components/admin/PermissionAudit';
import TelegramSettings from '@/components/admin/TelegramSettings';
import TelegramLinkButton from '@/components/shared/TelegramLinkButton';
import BotRules from '@/components/bot/BotRules';
import BotNLRules from '@/components/bot/BotNLRules';
import BotSimulator from '@/components/bot/BotSimulator';
import BotInstagram from '@/components/bot/BotInstagram';
import BotAutomation from '@/components/bot/BotAutomation';
import BotDashboard from '@/components/bot/BotDashboard';
import BotConversations from '@/components/bot/BotConversations';
import BotAnalytics from '@/components/bot/BotAnalytics';
import { Zap, MessageSquareText, FlaskConical, Instagram, LayoutDashboard, MessagesSquare } from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const navGroups = [
  {
    label: 'Dashboard',
    items: [
      { path: '/admin', label: 'Overview', icon: BarChart3 },
      { path: '/admin/daily-tracker', label: 'Daily Tracker', icon: ClipboardCheck },
      { path: '/admin/analytics', label: 'Analytics', icon: TrendingUp },
      { path: '/admin/submissions', label: 'Submissions', icon: Image },
    ],
  },
  {
    label: 'Management',
    items: [
      { path: '/admin/users', label: 'Users', icon: Users },
      { path: '/admin/tasks', label: 'Tasks', icon: ClipboardList },
      { path: '/admin/stores', label: 'Stores', icon: Store },
      { path: '/admin/permissions', label: 'Permissions', icon: Users },
      { path: '/admin/telegram', label: 'Telegram Alerts', icon: Send },
      { path: '/admin/bot/dashboard', label: 'Bot · Dashboard', icon: LayoutDashboard, bot: true },
      { path: '/admin/bot/conversations', label: 'Bot · Conversations', icon: MessagesSquare, bot: true },
      { path: '/admin/bot/analytics', label: 'Bot · Analytics', icon: BarChart3, bot: true },
      { path: '/admin/bot/rules', label: 'Bot · Reply Rules', icon: Zap, bot: true },
      { path: '/admin/bot/nl-rules', label: 'Bot · NL Builder', icon: MessageSquareText, bot: true },
      { path: '/admin/bot/simulator', label: 'Bot · Simulator', icon: FlaskConical, bot: true },
      { path: '/admin/bot/automation', label: 'Bot · DM Automation', icon: Bot, bot: true, adminOnly: true },
      { path: '/admin/bot/instagram', label: 'Bot · Instagram', icon: Instagram, bot: true, adminOnly: true },
    ],
  },
  {
    label: 'Audit & Tracking',
    items: [
      { path: '/admin/mobile-audit', label: 'Mobile Audit', icon: Smartphone },
      { path: '/admin/attendance', label: 'Attendance', icon: MapPin },
    ],
  },
  {
    label: 'Store Visits',
    items: [
      { path: '/admin/visit-checklist', label: 'Visit Checklist', icon: ClipboardCheck },
      { path: '/admin/visit-reports', label: 'Visit Reports', icon: Store },
    ],
  },
  {
    label: 'Promoters',
    items: [
      { path: '/admin/promoters', label: 'Promoter Master', icon: UserCheck },
      { path: '/admin/brands', label: 'Brand Master', icon: Tag },
      { path: '/admin/promoter-dashboard', label: 'Attendance Analytics', icon: BarChart3 },
      { path: '/admin/promoter-log', label: 'Activity Log', icon: UserCheck },
      { path: '/admin/incentives', label: 'Incentives', icon: Store },
      { path: '/admin/role-aggregator', label: 'Role Aggregator', icon: TrendingUp },
      { path: '/admin/ai-rule-import', label: 'AI Rule Import', icon: Sparkles },
      { path: '/admin/targets', label: 'Store Targets', icon: Target },
    ],
  },
  {
    label: 'Sales MIS',
    items: [
      { path: '/admin/sales-upload', label: 'Sales Data Upload', icon: Upload },
      { path: '/admin/all-sales', label: 'Live MIS', icon: TrendingUp },
      { path: '/admin/db-snapshot', label: 'DB Snapshot Sync', icon: Database },
    ],
  },
  {
    label: 'Communications',
    items: [
      { path: '/admin/newsflash', label: 'Newsflash', icon: Megaphone },
    ],
  },
  {
    label: 'AI',
    items: [
      { path: '/admin/ai-assistant', label: 'AI Assistant', icon: Bot },
    ],
  },
  {
    label: 'CRM / Leads',
    items: [
      { path: '/admin/crm', label: 'CRM Dashboard', icon: Target },
      { path: '/admin/leads', label: 'All Leads', icon: Users },
      { path: '/admin/lead-create', label: 'New Lead', icon: UserCheck },
      { path: '/admin/lead-reports', label: 'Lead Reports', icon: TrendingUp },
      { path: '/admin/voice-notes', label: 'Voice Notes', icon: Mic },
    ],
  },
];

const AdminVoiceNotes = () => {
  const { data: filterOptions } = useQuery({
    queryKey: ['leads', 'filter-options'],
    queryFn: async () => { const { data } = await axios.get(`${API}/leads/filter-options`); return data; },
    staleTime: 60_000,
  });
  return <VoiceNotesDashboard filterOptions={filterOptions} />;
};

const AdminDashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // TanStack Query: admin overview stats (cached 30s)
  const { data: stats } = useQuery({
    queryKey: ['admin', 'analytics'],
    queryFn: async () => {
      const { data } = await axios.get(`${API}/admin/analytics`);
      return data;
    },
    staleTime: 30_000,
  });

  // Master data gap surveillance (refreshes every 60s). Only fetched for
  // admins; powers the red-dot badge next to "Sales Data Upload".
  const { data: dataGap } = useQuery({
    queryKey: ['admin', 'data-gap'],
    queryFn: async () => {
      const { data } = await axios.get(`${API}/admin/sales/data-gap-summary?months=2`);
      return data;
    },
    refetchInterval: 60_000,
    staleTime: 30_000,
    enabled: user?.role === 'admin',
  });

  // Build a per-path badge map. Currently only Sales Data Upload is wired,
  // but the structure is intentionally generic so we can add more later
  // (e.g. retry-needed batches, master-gap on Stores page).
  const navBadges = {};
  if (dataGap?.hasGap) {
    const total = dataGap.totalUnknownCodes || 0;
    const worst = (dataGap.months || []).find(m => m.overThreshold);
    navBadges['/admin/sales-upload'] = {
      label: total > 99 ? '99+' : String(total),
      tone: 'amber',
      tooltip: worst
        ? `${worst.gapPct}% of ${worst.month} sales are missing a known promoter (${worst.ingestedWithUnknownPromoter.toLocaleString('en-IN')} rows). Click → Auto-create masters.`
        : `${total} unknown promoter login(s) across the last 2 months. Click → Auto-create masters.`,
    };
  }

  return (
    <div className="min-h-screen bg-surface flex">
      {/* Sidebar - desktop always visible, mobile toggle */}
      <aside className={`fixed inset-y-0 left-0 z-40 w-56 bg-white border-r border-border transform transition-transform duration-200 
        ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'} md:translate-x-0 md:static md:z-auto`}>
        <div className="flex flex-col h-full">
          {/* Logo */}
          <div className="px-4 py-4 border-b border-border flex items-center justify-between">
            <h1 className="text-lg font-bold text-primary">VALUE PLUS</h1>
            <Button variant="ghost" size="sm" className="md:hidden" onClick={() => setSidebarOpen(false)}>
              <X className="w-4 h-4" />
            </Button>
          </div>

          {/* Nav groups */}
          <nav className="flex-1 overflow-y-auto py-3 px-2">
            {navGroups.map((group) => {
              // Role filter: vp_insta only sees items flagged `bot: true`.
              // Admins see everything (admins also pass adminOnly filter).
              const isVpInsta = user?.role === 'vp_insta';
              const items = group.items.filter((it) => {
                if (isVpInsta && !it.bot) return false;
                if (it.adminOnly && user?.role !== 'admin') return false;
                return true;
              });
              if (items.length === 0) return null;
              return (
              <div key={group.label} className="mb-4">
                <p className="px-3 mb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">{group.label}</p>
                {items.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname === item.path;
                  const badge = navBadges[item.path];
                  const slug = item.label.toLowerCase().replace(/\s+/g, '-');
                  return (
                    <Link key={item.path} to={item.path} onClick={() => setSidebarOpen(false)}>
                      <div
                        className={`flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors mb-0.5
                          ${isActive ? 'bg-primary/10 text-primary font-medium' : 'text-muted-foreground hover:bg-muted hover:text-foreground'}`}
                        data-testid={`nav-${slug}`}
                        title={badge?.tooltip}
                      >
                        <Icon className="w-4 h-4 flex-shrink-0" />
                        <span className="flex-1 truncate">{item.label}</span>
                        {badge && (
                          <span
                            className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[10px] font-medium leading-none whitespace-nowrap
                              ${badge.tone === 'amber'
                                ? 'bg-amber-100 text-amber-800 ring-1 ring-amber-300'
                                : 'bg-rose-100 text-rose-800 ring-1 ring-rose-300'}`}
                            data-testid={`nav-badge-${slug}`}
                          >
                            <AlertCircle className="w-2.5 h-2.5" />
                            {badge.label}
                          </span>
                        )}
                      </div>
                    </Link>
                  );
                })}
              </div>
              );
            })}
          </nav>

          {/* User info + logout */}
          <div className="border-t border-border p-3 space-y-2">
            <p className="text-xs text-muted-foreground truncate">{user?.email}</p>
            <TelegramLinkButton variant="outline" className="w-full justify-center" />
            <Button variant="outline" size="sm" className="w-full" onClick={() => { logout(); toast.success('Logged out'); }}
              data-testid="logout-button">
              <LogOut className="w-4 h-4 mr-2" />Logout
            </Button>
          </div>
        </div>
      </aside>

      {/* Overlay for mobile sidebar */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-30 bg-black/50 md:hidden" onClick={() => setSidebarOpen(false)} />
      )}

      {/* Main content */}
      <div className="flex-1 min-w-0">
        {/* Top bar (mobile only — hamburger) */}
        <header className="md:hidden bg-white border-b border-border px-4 py-3 flex items-center justify-between">
          <Button variant="ghost" size="sm" onClick={() => setSidebarOpen(true)} data-testid="sidebar-toggle">
            <Menu className="w-5 h-5" />
          </Button>
          <h1 className="text-lg font-bold text-primary">VALUE PLUS</h1>
          <div className="w-8" /> {/* spacer */}
        </header>

        <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <TelegramLinkButton prominent />
          <Routes>
            <Route path="/" element={<AdminAnalytics stats={stats} />} />
            <Route path="/daily-tracker" element={<DailyTracker apiPrefix={`${API}/admin`} />} />
            <Route path="/analytics" element={<AdminDetailedAnalytics />} />
            <Route path="/submissions" element={<AdminSubmissions />} />
            <Route path="/users" element={<UsersManagement />} />
            <Route path="/tasks" element={<TasksManagement />} />
            <Route path="/stores" element={<StoresManagement />} />
            <Route path="/permissions" element={<PermissionAudit />} />
            <Route path="/telegram" element={<TelegramSettings />} />
            <Route path="/bot/dashboard" element={<BotDashboard />} />
            <Route path="/bot/conversations" element={<BotConversations />} />
            <Route path="/bot/analytics" element={<BotAnalytics />} />
            <Route path="/bot/rules" element={<BotRules />} />
            <Route path="/bot/nl-rules" element={<BotNLRules />} />
            <Route path="/bot/simulator" element={<BotSimulator />} />
            <Route path="/bot/automation" element={<BotAutomation />} />
            <Route path="/bot/instagram" element={<BotInstagram />} />
            <Route path="/mobile-audit" element={<MobileInventoryManagement />} />
            <Route path="/attendance" element={<AttendanceReport />} />
            <Route path="/visit-checklist" element={<VisitChecklistManagement />} />
            <Route path="/visit-reports" element={<VisitReports />} />
            <Route path="/promoters" element={<PromoterMaster />} />
            <Route path="/brands" element={<BrandMaster />} />
            <Route path="/promoter-dashboard" element={<AttendanceAnalytics />} />
            <Route path="/promoter-log" element={<PromoterAuditLog />} />
            <Route path="/incentives" element={<IncentiveManagement />} />
            <Route path="/role-aggregator" element={<AggregatorRulesAndPayouts />} />
            <Route path="/ai-rule-import" element={<AIRuleImport />} />
            <Route path="/targets" element={<TargetsManagement />} />
            <Route path="/sales-upload" element={<SalesDataUpload />} />
            <Route path="/all-sales" element={<ClusterSalesMis apiPath="/admin/all-sales" title="Live Sales MIS" subtitle="All stores · all brands · filterable" showAdminFilters />} />
            <Route path="/db-snapshot" element={<DbSnapshotManager />} />
            <Route path="/ai-assistant" element={<AIAssistant />} />
            <Route path="/newsflash" element={<NewsflashAdmin />} />
            <Route path="/crm" element={<CrmDashboardView />} />
            <Route path="/leads" element={<CrmLeadList />} />
            <Route path="/lead-create" element={<LeadCreateForm />} />
            <Route path="/lead-reports" element={<LeadReporting />} />
            <Route path="/voice-notes" element={<AdminVoiceNotes />} />
          </Routes>
        </main>
      </div>
    </div>
  );
};

export default AdminDashboard;
