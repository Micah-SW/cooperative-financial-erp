import { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { ThemeProvider } from './context/ThemeContext';
import { LanguageProvider } from './context/LanguageContext';
import { ToastProvider } from './context/ToastContext';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute } from './components/common/ProtectedRoute';
import { Layout } from './components/layout/Layout';
const LoginPage = lazy(() => import('./pages/LoginPage').then((m) => ({ default: m.LoginPage })));
const DashboardPage = lazy(() =>
  import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage })),
);
const MembersPage = lazy(() => import('./pages/MembersPage').then((m) => ({ default: m.MembersPage })));
const MemberDetailPage = lazy(() =>
  import('./pages/MemberDetailPage').then((m) => ({ default: m.MemberDetailPage })),
);
const MemberStatementPage = lazy(() =>
  import('./pages/MemberStatementPage').then((m) => ({ default: m.MemberStatementPage })),
);
const ContributionsPage = lazy(() =>
  import('./pages/ContributionsPage').then((m) => ({ default: m.ContributionsPage })),
);
const BankReconciliationPage = lazy(() =>
  import('./pages/BankReconciliationPage').then((m) => ({ default: m.BankReconciliationPage })),
);
const PropertiesPage = lazy(() =>
  import('./pages/PropertiesPage').then((m) => ({ default: m.PropertiesPage })),
);
const PropertyDetailPage = lazy(() =>
  import('./pages/PropertyDetailPage').then((m) => ({ default: m.PropertyDetailPage })),
);
const ProjectsPage = lazy(() =>
  import('./pages/ProjectsPage').then((m) => ({ default: m.ProjectsPage })),
);
const ExpensesPage = lazy(() =>
  import('./pages/ExpensesPage').then((m) => ({ default: m.ExpensesPage })),
);
const FundsPage = lazy(() => import('./pages/FundsPage').then((m) => ({ default: m.FundsPage })));
const FundDetailPage = lazy(() =>
  import('./pages/FundDetailPage').then((m) => ({ default: m.FundDetailPage })),
);
const FieldPortal = lazy(()=>import('./pages/FieldPortal'));
const EnterprisePage = lazy(() => import('./pages/EnterprisePage'));
const ExecutivePage = lazy(() => import('./pages/ExecutivePage'));
const ReportsPage = lazy(() => import('./pages/ReportsPage').then((m) => ({ default: m.ReportsPage })));
const SettingsPage = lazy(() =>
  import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })),
);
const ApprovalsPage = lazy(() =>
  import('./pages/ApprovalsPage').then((m) => ({ default: m.ApprovalsPage })),
);
const MemberPortalPage = lazy(() =>
  import('./pages/MemberPortalPage').then((m) => ({ default: m.MemberPortalPage })),
);
const LeasesPage = lazy(() => import('./pages/LeasesPage').then((m) => ({ default: m.LeasesPage })));
const GovernancePage = lazy(() =>
  import('./pages/GovernancePage').then((m) => ({ default: m.GovernancePage })),
);
const AuditLogsPage = lazy(() =>
  import('./pages/AuditLogsPage').then((m) => ({ default: m.AuditLogsPage })),
);

export default function App() {
  return (
    <BrowserRouter>
      <ThemeProvider>
        <LanguageProvider>
          <AuthProvider>
            <ToastProvider>
              <Suspense
                fallback={
                  <p role="status" className="p-8">
                    Loading…
                  </p>
                }
              >
                <Routes>
                  {/* Public Authentication Route */}
                  <Route path="/field" element={<FieldPortal/>} />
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
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
                          <MembersPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="members/:id"
                      element={
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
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
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
                          <ContributionsPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="bank-reconciliation"
                      element={
                        <ProtectedRoute
                          allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER']}
                        >
                          <BankReconciliationPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="properties"
                      element={
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
                          <PropertiesPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="properties/:id"
                      element={
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
                          <PropertyDetailPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="leases"
                      element={
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
                          <LeasesPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="projects"
                      element={
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
                          <ProjectsPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="expenses"
                      element={
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
                          <ExpensesPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route path="financials" element={<Navigate to="/funds" replace />} />
                    <Route
                      path="funds"
                      element={
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
                          <FundsPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="funds/:id"
                      element={
                        <ProtectedRoute
                          allowedRoles={[
                            'ADMIN',
                            'OFFICER',
                            'CASHIER',
                            'AUDITOR',
                            'TREASURER',
                            'VIEWER',
                          ]}
                        >
                          <FundDetailPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="enterprise"
                      element={
                        <ProtectedRoute
                          allowedRoles={['ADMIN', 'OFFICER', 'AUDITOR', 'TREASURER','CASHIER','MEMBER','VIEWER']}
                        >
                          <EnterprisePage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="executive"
                      element={
                        <ProtectedRoute
                          allowedRoles={['ADMIN', 'OFFICER', 'AUDITOR', 'TREASURER']}
                        >
                          <ExecutivePage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="reports"
                      element={
                        <ProtectedRoute
                          allowedRoles={['ADMIN', 'OFFICER', 'CASHIER', 'AUDITOR', 'TREASURER']}
                        >
                          <ReportsPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="governance"
                      element={
                        <ProtectedRoute
                          allowedRoles={['ADMIN', 'OFFICER', 'AUDITOR', 'TREASURER', 'VIEWER', 'MEMBER']}
                        >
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
              </Suspense>
            </ToastProvider>
          </AuthProvider>
        </LanguageProvider>
      </ThemeProvider>
    </BrowserRouter>
  );
}
