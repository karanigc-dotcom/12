import { useState, useEffect, useCallback } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import {
  Users, LogOut, BarChart3, Menu, X, Target, Phone,
  AlertTriangle, TrendingUp, PlusCircle
} from 'lucide-react';
import CrmLeadList from '@/components/crm/CrmLeadList';
import CrmDashboardView from '@/components/crm/CrmDashboardView';
import LeadCreateForm from '@/components/crm/LeadCreateForm';
import LeadReporting from '@/components/crm/LeadReporting';
import TelegramLinkButton from '@/components/shared/TelegramLinkButton';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const navGroups = [
  {
    label: 'CRM',
    items: [
      { path: '/crm', label: 'Dashboard', icon: BarChart3 },
      { path: '/crm/leads', label: 'All Leads', icon: Target },
      { path: '/crm/create', label: 'New Lead', icon: PlusCircle },
    ],
  },
  {
    label: 'Intelligence',
    items: [
      { path: '/crm/escalations', label: 'Escalations', icon: AlertTriangle },
      { path: '/crm/reports', label: 'Reports', icon: TrendingUp },
    ],
  },
];

const CrmDashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  return (
    <div className="min-h-screen bg-surface flex">
      <aside className={`fixed inset-y-0 left-0 z-40 w-56 bg-white border-r border-border transform transition-transform duration-200 
        ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'} md:translate-x-0 md:static md:z-auto`}>
        <div className="flex flex-col h-full">
          <div className="px-4 py-4 border-b border-border flex items-center justify-between">
            <div>
              <h1 className="text-lg font-bold text-primary">VALUE PLUS</h1>
              <p className="text-[10px] text-muted-foreground font-medium uppercase tracking-wider">Lead Management</p>
            </div>
            <Button variant="ghost" size="sm" className="md:hidden" onClick={() => setSidebarOpen(false)}>
              <X className="w-4 h-4" />
            </Button>
          </div>
          <nav className="flex-1 overflow-y-auto py-3 px-2">
            {navGroups.map((group) => (
              <div key={group.label} className="mb-4">
                <p className="px-3 mb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">{group.label}</p>
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname === item.path;
                  return (
                    <Link key={item.path} to={item.path} onClick={() => setSidebarOpen(false)}>
                      <div className={`flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors mb-0.5
                        ${isActive ? 'bg-primary/10 text-primary font-medium' : 'text-muted-foreground hover:bg-muted hover:text-foreground'}`}
                        data-testid={`nav-${item.label.toLowerCase().replace(/\s/g, '-')}`}>
                        <Icon className="w-4 h-4 flex-shrink-0" />
                        <span>{item.label}</span>
                      </div>
                    </Link>
                  );
                })}
              </div>
            ))}
          </nav>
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

      {sidebarOpen && <div className="fixed inset-0 z-30 bg-black/50 md:hidden" onClick={() => setSidebarOpen(false)} />}

      <div className="flex-1 min-w-0">
        <header className="md:hidden bg-white border-b border-border px-4 py-3 flex items-center justify-between">
          <Button variant="ghost" size="sm" onClick={() => setSidebarOpen(true)} data-testid="sidebar-toggle">
            <Menu className="w-5 h-5" />
          </Button>
          <h1 className="text-lg font-bold text-primary">CRM</h1>
          <div className="w-8" />
        </header>
        <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <TelegramLinkButton prominent />
          <Routes>
            <Route path="/" element={<CrmDashboardView />} />
            <Route path="/leads" element={<CrmLeadList />} />
            <Route path="/create" element={<LeadCreateForm />} />
            <Route path="/escalations" element={<CrmLeadList filterEscalated />} />
            <Route path="/reports" element={<LeadReporting />} />
          </Routes>
        </main>
      </div>
    </div>
  );
};

export default CrmDashboard;
