import { useEffect, useState } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from '@/contexts/AuthContext';
import Login from '@/pages/Login';
import AdminDashboard from '@/pages/AdminDashboard';
import ManagerDashboard from '@/pages/ManagerDashboard';
import HeadDashboard from '@/pages/HeadDashboard';
import PowerUserDashboard from '@/pages/PowerUserDashboard';
import PromoterDashboardPage from '@/pages/PromoterDashboard';
import PromoterInchargeDashboard from '@/pages/PromoterInchargeDashboard';
import CrmDashboard from '@/pages/CrmDashboard';
import { Toaster } from 'sonner';
import '@/App.css';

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

const AppRoutes = () => {
  const { user } = useAuth();

  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/admin/*"
        element={
          <ProtectedRoute allowedRoles={['admin']}>
            <AdminDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/manager/*"
        element={
          <ProtectedRoute allowedRoles={['manager', 'manager_mobile', 'manager_accounts']}>
            <ManagerDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/head/*"
        element={
          <ProtectedRoute allowedRoles={['head', 'head_mobile', 'head_marketing', 'head_accounts']}>
            <HeadDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/power/*"
        element={
          <ProtectedRoute allowedRoles={['power_user']}>
            <PowerUserDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/promoter/*"
        element={
          <ProtectedRoute allowedRoles={['promoter']}>
            <PromoterDashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/incharge/*"
        element={
          <ProtectedRoute allowedRoles={['promoter_incharge']}>
            <PromoterInchargeDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/crm/*"
        element={
          <ProtectedRoute allowedRoles={['crm', 'admin']}>
            <CrmDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/"
        element={
          user ? (
            user.role === 'admin' ? (
              <Navigate to="/admin" replace />
            ) : user.role === 'crm' ? (
              <Navigate to="/crm" replace />
            ) : ['manager', 'manager_mobile', 'manager_accounts'].includes(user.role) ? (
              <Navigate to="/manager" replace />
            ) : user.role === 'power_user' ? (
              <Navigate to="/power" replace />
            ) : user.role === 'promoter' ? (
              <Navigate to="/promoter" replace />
            ) : user.role === 'promoter_incharge' ? (
              <Navigate to="/incharge" replace />
            ) : ['head', 'head_mobile', 'head_marketing', 'head_accounts'].includes(user.role) ? (
              <Navigate to="/head" replace />
            ) : (
              <Navigate to="/head" replace />
            )
          ) : (
            <Navigate to="/login" replace />
          )
        }
      />
    </Routes>
  );
};

function App() {
  return (
    <div className="App">
      <BrowserRouter>
        <AuthProvider>
          <AppRoutes />
          <Toaster position="top-right" richColors />
        </AuthProvider>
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
