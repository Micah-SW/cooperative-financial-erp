import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { ThemeProvider } from './context/ThemeContext';
import { LanguageProvider } from './context/LanguageContext';
import { ToastProvider } from './context/ToastContext';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute } from './components/common/ProtectedRoute';
import { Layout } from './components/layout/Layout';
import {
  LoginPage,
  DashboardPage,
  MembersPage,
  MemberDetailPage,
  MemberStatementPage,
  ContributionsPage,
  BankReconciliationPage,
  PropertiesPage,
  PropertyDetailPage,
  ProjectsPage,
  ExpensesPage,
  FundsPage,
  FundDetailPage,
  ReportsPage,
  SettingsPage,
  ApprovalsPage,
  MemberPortalPage,
  LeasesPage,
  GovernancePage,
  AuditLogsPage,
} from './pages';

export default function App() {
  return (
    <BrowserRouter>
      <ThemeProvider>
        <LanguageProvider>
          <AuthProvider>
            <ToastProvider>
              <Routes>
          {/* Public Authentication Route */}
          <Route path="/login" element={<LoginPage />} />

          {/* Authenticated Application Shell Routes */}
          <Route
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="dashboard" element={<DashboardPage />} />

            {/* Member Self-Service Portal */}
            <Route path="member-portal" element={<MemberPortalPage />} />
            <Route path="portal" element={<MemberPortalPage />} />

            {/* Members & KYC */}
            <Route
              path="members"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <MembersPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="members/:id"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <MemberDetailPage />
                </ProtectedRoute>
              }
            />

            {/* Statements */}
            <Route path="member-statement" element={<MemberStatementPage />} />
            <Route path="my-statement" element={<MemberStatementPage />} />

            {/* Maker-Checker Approvals Queue */}
            <Route
              path="approvals"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'TREASURER', 'AUDITOR']}>
                  <ApprovalsPage />
                </ProtectedRoute>
              }
            />

            {/* Operations Desks */}
            <Route
              path="contributions"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <ContributionsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="bank-reconciliation"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER']}>
                  <BankReconciliationPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="properties"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <PropertiesPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="properties/:id"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <PropertyDetailPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="leases"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <LeasesPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="projects"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <ProjectsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="expenses"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <ExpensesPage />
                </ProtectedRoute>
              }
            />
            <Route path="financials" element={<Navigate to="/funds" replace />} />
            <Route
              path="funds"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <FundsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="funds/:id"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <FundDetailPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="reports"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER', 'VIEWER']}>
                  <ReportsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="governance"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'OFFICER', 'AUDITOR', 'TREASURER', 'VIEWER', 'MEMBER']}>
                  <GovernancePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="audit-logs"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'AUDITOR']}>
                  <AuditLogsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="audit"
              element={
                <ProtectedRoute allowedRoles={['ADMIN', 'AUDITOR']}>
                  <AuditLogsPage />
                </ProtectedRoute>
              }
            />

            {/* Admin Management Desks */}
            <Route
              path="settings"
              element={
                <ProtectedRoute allowedRoles={['ADMIN']}>
                  <SettingsPage />
                </ProtectedRoute>
              }
            />
          </Route>


          {/* Catch-all 404 Route */}
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
            </ToastProvider>
          </AuthProvider>
        </LanguageProvider>
      </ThemeProvider>
    </BrowserRouter>
  );
}
