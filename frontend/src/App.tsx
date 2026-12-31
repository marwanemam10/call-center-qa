import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ThemeProvider } from './context/ThemeContext';
import { AuthProvider } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import { AppDataProvider } from './context/AppDataContext';
import { ProtectedRoute } from './components/common/ProtectedRoute';
import { SplashScreen } from './components/common/SplashScreen';
import { DashboardLayout } from './components/layout/DashboardLayout';
import { LoginPage } from './pages/Login/LoginPage';
import { LandingPage } from './pages/Landing/LandingPage';
import { OverviewPage } from './pages/Dashboard/OverviewPage';
import { AgentsMonitoringPage } from './pages/AgentsMonitoring/AgentsMonitoringPage';
import { CallsManagementPage } from './pages/CallsManagement/CallsManagementPage';
import { ReportsAnalyticsPage } from './pages/ReportsAnalytics/ReportsAnalyticsPage';
import { LowScoreCallsPage } from './pages/LowScoreCalls/LowScoreCallsPage';

export function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <AppDataProvider>
            <SplashScreen />
            <BrowserRouter>
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/login" element={<LoginPage />} />
                <Route
                  element={
                    <ProtectedRoute>
                      <DashboardLayout />
                    </ProtectedRoute>
                  }
                >
                  <Route path="/dashboard" element={<OverviewPage />} />
                  <Route path="/agents-monitoring" element={<AgentsMonitoringPage />} />
                  <Route path="/calls-management" element={<CallsManagementPage />} />
                  <Route path="/reports" element={<ReportsAnalyticsPage />} />
                  <Route path="/low-score-calls" element={<LowScoreCallsPage />} />
                </Route>
                <Route path="*" element={<Navigate to="/dashboard" replace />} />
              </Routes>
            </BrowserRouter>
          </AppDataProvider>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

export default App;
