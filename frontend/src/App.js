import { useEffect, useState } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from '@/contexts/AuthContext';
import { queryClient, QueryClientProvider } from '@/lib/queryClient';
import Login from '@/pages/Login';
import AdminDashboard from '@/pages/AdminDashboard';
import ManagerDashboard from '@/pages/ManagerDashboard';
import HeadDashboard from '@/pages/HeadDashboard';
import PowerUserDashboard from '@/pages/PowerUserDashboard';
import PromoterDashboardPage from '@/pages/PromoterDashboard';
import PromoterInchargeDashboard from '@/pages/PromoterInchargeDashboard';
import CrmDashboard from '@/pages/CrmDashboard';
import POManagerDashboard from '@/pages/POManagerDashboard';
import ErrorBoundary from '@/components/shared/ErrorBoundary';
import { Toaster } from 'sonner';
import '@/App.css';

// Role constants extracted to avoid re-renders from inline arrays
const ADMIN_ROLES = ['admin', 'vp_insta'];
const MANAGER_ROLES = ['manager', 'manager_mobile', 'manager_accounts'];
const HEAD_ROLES = ['head', 'head_mobile', 'head_marketing', 'head_accounts'];
const POWER_ROLES = ['power_user'];
const PROMOTER_ROLES = ['promoter'];
const INCHARGE_ROLES = ['promoter_incharge'];
const CRM_ROLES = ['crm', 'admin'];
const PO_ROLES = ['po_manager', 'admin'];

const ProtectedRoute = ({ children, allowedRoles }) => {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-lg">Loading...</div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to="/" replace />;
  }

  return children;
};

const ROLE_REDIRECT_MAP = {
  admin: '/admin',
  crm: '/crm',
  manager: '/manager',
  manager_mobile: '/manager',
  manager_accounts: '/manager',
  power_user: '/power',
  promoter: '/promoter',
  promoter_incharge: '/incharge',
  head: '/head',
  head_mobile: '/head',
  head_marketing: '/head',
  head_accounts: '/head',
  po_manager: '/po',
  vp_insta: '/admin/bot/dashboard',
};

const AppRoutes = () => {
  const { user } = useAuth();

  const rootRedirect = user
    ? ROLE_REDIRECT_MAP[user.role] || '/head'
    : '/login';

  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/admin/*"
        element={
          <ProtectedRoute allowedRoles={ADMIN_ROLES}>
            <AdminDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/manager/*"
        element={
          <ProtectedRoute allowedRoles={MANAGER_ROLES}>
            <ManagerDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/head/*"
        element={
          <ProtectedRoute allowedRoles={HEAD_ROLES}>
            <HeadDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/power/*"
        element={
          <ProtectedRoute allowedRoles={POWER_ROLES}>
            <PowerUserDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/promoter/*"
        element={
          <ProtectedRoute allowedRoles={PROMOTER_ROLES}>
            <PromoterDashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/incharge/*"
        element={
          <ProtectedRoute allowedRoles={INCHARGE_ROLES}>
            <PromoterInchargeDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/crm/*"
        element={
          <ProtectedRoute allowedRoles={CRM_ROLES}>
            <CrmDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/po/*"
        element={
          <ProtectedRoute allowedRoles={PO_ROLES}>
            <POManagerDashboard />
          </ProtectedRoute>
        }
      />
      <Route path="/" element={<Navigate to={rootRedirect} replace />} />
    </Routes>
  );
};

function App() {
  return (
    <div className="App">
      <BrowserRouter>
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <ErrorBoundary>
              <AppRoutes />
            </ErrorBoundary>
            <Toaster position="top-right" richColors />
          </AuthProvider>
        </QueryClientProvider>
      </BrowserRouter>
      <div style={{position:'fixed',bottom:12,left:'50%',transform:'translateX(-50%)',zIndex:9998,
        background:'rgba(0,0,0,0.7)',color:'#fff',padding:'4px 14px',borderRadius:20,
        fontSize:11,fontWeight:500,letterSpacing:0.3,pointerEvents:'none',whiteSpace:'nowrap'}}>
        Powered by AnimalAI
      </div>
    </div>
  );
}

export default App;
