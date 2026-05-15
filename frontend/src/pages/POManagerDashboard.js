import { Routes, Route, Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { LogOut, ScanLine, Database, History } from 'lucide-react';
import POScanner from '@/components/po/POScanner';
import SapItemsManager from '@/components/po/SapItemsManager';
import POHistory from '@/components/po/POHistory';
import TelegramLinkButton from '@/components/shared/TelegramLinkButton';

const nav = [
  { path: '/po', label: 'PO Scanner', icon: ScanLine },
  { path: '/po/sap-items', label: 'SAP Items', icon: Database },
  { path: '/po/history', label: 'History', icon: History },
];

const POManagerDashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();

  const handleLogout = () => { logout(); toast.success('Logged out'); };

  return (
    <div className="min-h-screen bg-surface">
      <nav className="bg-white border-b border-border">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            <div className="flex items-center space-x-8">
              <div>
                <h1 className="text-lg sm:text-2xl font-bold text-primary">VALUE PLUS</h1>
                <p className="text-xs text-muted-foreground">{user?.email} · PO Manager</p>
              </div>
              <div className="hidden md:flex space-x-1">
                {nav.map((it) => {
                  const Icon = it.icon;
                  const active = location.pathname === it.path;
                  return (
                    <Link key={it.path} to={it.path}>
                      <Button variant={active ? 'secondary' : 'ghost'} className="flex items-center space-x-2"
                        data-testid={`nav-${it.label.toLowerCase().replace(/\s+/g, '-')}`}>
                        <Icon className="w-4 h-4" />
                        <span>{it.label}</span>
                      </Button>
                    </Link>
                  );
                })}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <TelegramLinkButton />
              <Button variant="outline" size="sm" onClick={handleLogout} data-testid="logout-button">
                <LogOut className="w-4 h-4 sm:mr-2" />
                <span className="hidden sm:inline">Logout</span>
              </Button>
            </div>
          </div>
        </div>

        {/* Mobile nav */}
        <div className="md:hidden border-t border-border">
          <div className="flex justify-around py-2">
            {nav.map((it) => {
              const Icon = it.icon;
              const active = location.pathname === it.path;
              return (
                <Link key={it.path} to={it.path} className="flex-1">
                  <button className={`w-full flex flex-col items-center py-2 px-1 rounded-lg transition-colors
                    ${active ? 'bg-primary/10 text-primary' : 'text-muted-foreground hover:bg-gray-100'}`}
                    data-testid={`nav-mobile-${it.label.toLowerCase().replace(/\s+/g, '-')}`}>
                    <Icon className="w-5 h-5" />
                    <span className="text-xs mt-1 font-medium">{it.label}</span>
                  </button>
                </Link>
              );
            })}
          </div>
        </div>
      </nav>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
        <TelegramLinkButton prominent />
        <Routes>
          <Route path="/" element={<POScanner />} />
          <Route path="/sap-items" element={<SapItemsManager />} />
          <Route path="/history" element={<POHistory />} />
        </Routes>
      </main>
    </div>
  );
};

export default POManagerDashboard;
