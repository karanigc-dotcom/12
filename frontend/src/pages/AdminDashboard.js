import { useState, useEffect } from 'react';
import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { toast } from 'sonner';
import { Users, ClipboardList, Store, LogOut, BarChart3, Plus, TrendingUp, Image, Smartphone, MapPin, ClipboardCheck } from 'lucide-react';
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

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const AdminDashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [stats, setStats] = useState(null);

  useEffect(() => {
    fetchStats();
  }, []);

  const fetchStats = async () => {
    try {
      const response = await axios.get(`${API}/admin/analytics`);
      setStats(response.data);
    } catch (error) {
      console.error('Failed to fetch stats:', error);
    }
  };

  const handleLogout = () => {
    logout();
    toast.success('Logged out successfully');
  };

  const navItems = [
    { path: '/admin', label: 'Overview', icon: BarChart3 },
    { path: '/admin/analytics', label: 'Analytics', icon: TrendingUp },
    { path: '/admin/submissions', label: 'Submissions', icon: Image },
    { path: '/admin/users', label: 'Users', icon: Users },
    { path: '/admin/tasks', label: 'Tasks', icon: ClipboardList },
    { path: '/admin/stores', label: 'Stores', icon: Store },
    { path: '/admin/mobile-audit', label: 'Mobile Audit', icon: Smartphone },
    { path: '/admin/attendance', label: 'Attendance', icon: MapPin },
    { path: '/admin/visit-checklist', label: 'Visit Checklist', icon: ClipboardCheck },
    { path: '/admin/visit-reports', label: 'Visit Reports', icon: Store },
  ];

  return (
    <div className="min-h-screen bg-surface">
      <nav className="bg-white border-b border-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <div className="flex items-center space-x-4 min-w-0 flex-1">
              <h1 className="text-xl font-bold text-primary whitespace-nowrap">VALUE PLUS</h1>
              <div className="hidden md:flex space-x-0.5 overflow-x-auto flex-1" style={{scrollbarWidth: 'none', msOverflowStyle: 'none'}}>
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname === item.path;
                  return (
                    <Link key={item.path} to={item.path}>
                      <Button
                        variant={isActive ? 'secondary' : 'ghost'}
                        size="sm"
                        className="flex items-center gap-1 whitespace-nowrap px-2.5"
                        data-testid={`nav-${item.label.toLowerCase().replace(' ', '-')}`}
                      >
                        <Icon className="w-3.5 h-3.5" />
                        <span className="text-xs">{item.label}</span>
                      </Button>
                    </Link>
                  );
                })}
              </div>
            </div>
            <div className="flex items-center space-x-4">
              <span className="text-sm text-muted-foreground">{user?.email}</span>
              <Button
                variant="outline"
                size="sm"
                onClick={handleLogout}
                data-testid="logout-button"
              >
                <LogOut className="w-4 h-4 mr-2" />
                Logout
              </Button>
            </div>
          </div>
        </div>
      </nav>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <Routes>
          <Route path="/" element={<AdminAnalytics stats={stats} />} />
          <Route path="/analytics" element={<AdminDetailedAnalytics />} />
          <Route path="/submissions" element={<AdminSubmissions />} />
          <Route path="/users" element={<UsersManagement />} />
          <Route path="/tasks" element={<TasksManagement />} />
          <Route path="/stores" element={<StoresManagement />} />
          <Route path="/mobile-audit" element={<MobileInventoryManagement />} />
          <Route path="/attendance" element={<AttendanceReport />} />
          <Route path="/visit-checklist" element={<VisitChecklistManagement />} />
          <Route path="/visit-reports" element={<VisitReports />} />
        </Routes>
      </main>
    </div>
  );
};

export default AdminDashboard;
