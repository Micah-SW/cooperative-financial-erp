import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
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
} from './pages';

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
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
      </AuthProvider>
    </BrowserRouter>
  );
}
