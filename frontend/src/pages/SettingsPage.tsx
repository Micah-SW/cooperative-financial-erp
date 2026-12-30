import { useLanguage } from '../context/LanguageContext';
import React, { useEffect, useState, useCallback } from 'react';
import { usersApi, configApi, auditApi } from '../api';
import {
  AuditLogResponse,
  ConfigHistory,
  ConfigUpdate,
  ConfigValue,
  PaginatedResult,
  UserCreate,
  UserResponse,
  UserRole,
} from '../types';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import {
  Button,
  DataTable,
  Badge,
  Modal,
  ConfirmationModal,
  FormField,
  LoadingSpinner,
  Alert,
  DualDatePicker,
} from '../components/ui';
import {
  Settings,
  Users,
  Sliders,
  History,
  UserPlus,
  UserX,
  FileSearch,
  Edit,
  ShieldAlert,
} from 'lucide-react';
import { getErrorMessage } from '../api/client';

export const SettingsPage: React.FC = () => {
  const { language } = useLanguage();
  const { user } = useAuth();
  const { toast } = useToast();
  const [activeTab, setActiveTab] = useState<'users' | 'config' | 'audit'>('users');

  // Deactivation confirmation modal state
  const [deactivateTarget, setDeactivateTarget] = useState<UserResponse | null>(null);
  const [isDeactivateModalOpen, setIsDeactivateModalOpen] = useState(false);
  const [isDeactivating, setIsDeactivating] = useState(false);

  // ==========================================
  // USERS TAB STATE
  // ==========================================
  const [linkTarget, setLinkTarget] = useState<UserResponse | null>(null);
  const [linking, setLinking] = useState(false);
  const [usersData, setUsersData] = useState<PaginatedResult<UserResponse>>({
    items: [],
    total: 0,
    page: 1,
    per_page: 25,
    pages: 1,
  });
  const [usersLoading, setUsersLoading] = useState(false);
  const [usersError, setUsersError] = useState<string | null>(null);

  const [isUserModalOpen, setIsUserModalOpen] = useState(false);
  const [userSubmitting, setUserSubmitting] = useState(false);
  const [userModalError, setUserModalError] = useState<string | null>(null);
  const [userForm, setUserForm] = useState<UserCreate>({
    username: '',
    email: '',
    full_name: '',
    role: 'OFFICER',
    password: '',
  });

  // ==========================================
  // CONFIG TAB STATE
  // ==========================================
  const [configs, setConfigs] = useState<ConfigValue[]>([]);
  const [configLoading, setConfigLoading] = useState(false);
  const [configError, setConfigError] = useState<string | null>(null);

  const [editConfigTarget, setEditConfigTarget] = useState<ConfigValue | null>(null);
  const [editConfigForm, setEditConfigForm] = useState<ConfigUpdate>({
    config_value: '',
    effective_from: new Date().toISOString().split('T')[0],
    description: '',
  });
  const [editConfigSubmitting, setEditConfigSubmitting] = useState(false);
  const [editConfigError, setEditConfigError] = useState<string | null>(null);

  const [configHistoryModalOpen, setConfigHistoryModalOpen] = useState(false);
  const [configHistoryData, setConfigHistoryData] = useState<ConfigHistory | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);

  // ==========================================
  // AUDIT LOG TAB STATE
  // ==========================================
  const [auditData, setAuditData] = useState<PaginatedResult<AuditLogResponse>>({
    items: [],
    total: 0,
    page: 1,
    per_page: 25,
    pages: 1,
  });
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);
  const [auditPage, setAuditPage] = useState(1);

  // ==========================================
  // DATA LOADERS
  // ==========================================
  const loadUsers = useCallback(async () => {
    setUsersLoading(true);
    setUsersError(null);
    try {
      const res = await usersApi.listUsers({ per_page: 50 });
      const items = [...res.items];
      for (let page = 2; page <= res.pages; page++) {
        items.push(...(await usersApi.listUsers({page, per_page:50})).items);
      }
      setUsersData({...res, items});
    } catch (err: unknown) {
      setUsersError(getErrorMessage(err));
    } finally {
      setUsersLoading(false);
    }
  }, []);

  const loadConfigs = useCallback(async () => {
    setConfigLoading(true);
    setConfigError(null);
    try {
      const res = await configApi.listConfig();
      setConfigs(res);
    } catch (err: unknown) {
      setConfigError(getErrorMessage(err));
    } finally {
      setConfigLoading(false);
    }
  }, []);

  const loadAudits = useCallback(async () => {
    setAuditLoading(true);
    setAuditError(null);
    try {
      const res = await auditApi.listAuditLogs({ page: auditPage, per_page: 25 });
      setAuditData(res);
    } catch (err: unknown) {
      setAuditError(getErrorMessage(err));
    } finally {
      setAuditLoading(false);
    }
  }, [auditPage]);

  useEffect(() => {
    if (activeTab === 'users') loadUsers();
    else if (activeTab === 'config') loadConfigs();
    else if (activeTab === 'audit') loadAudits();
  }, [activeTab, loadUsers, loadConfigs, loadAudits]);

  // Handle User Create
  const handleUserCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setUserSubmitting(true);
    setUserModalError(null);
    try {
      await usersApi.createUser(userForm);
      setIsUserModalOpen(false);
      setUserForm({
        username: '',
        email: '',
        full_name: '',
        role: 'OFFICER',
        password: '',
      });
      loadUsers();
    } catch (err: unknown) {
      setUserModalError(getErrorMessage(err));
    } finally {
      setUserSubmitting(false);
    }
  };

  // Handle User Deactivate
  const handleDeactivate = (u: UserResponse) => {
    const activeAdminCount = usersData.items.filter((x) => x.role === 'ADMIN' && x.is_active).length;
    if (u.id === user?.id) {
      toast.error('Self-Protection Guard: You cannot deactivate your own administrative account.');
      return;
    }
    if (u.role === 'ADMIN' && activeAdminCount <= 1) {
      toast.error('Last-Admin Guard: Cannot deactivate the sole active system administrator.');
      return;
    }
    setDeactivateTarget(u);
    setIsDeactivateModalOpen(true);
  };

  const confirmDeactivate = async () => {
    if (!deactivateTarget) return;
    setIsDeactivating(true);
    try {
      await usersApi.deactivateUser(deactivateTarget.id);
      toast.success(`User account @${deactivateTarget.username} successfully deactivated.`);
      setIsDeactivateModalOpen(false);
      setDeactivateTarget(null);
      loadUsers();
    } catch (err: unknown) {
      toast.error('Deactivation failed: ' + getErrorMessage(err));
    } finally {
      setIsDeactivating(false);
    }
  };

  // Handle Config Update
  const openEditConfig = (c: ConfigValue) => {
    setEditConfigTarget(c);
    setEditConfigForm({
      config_value: c.config_value,
      effective_from: new Date().toISOString().split('T')[0],
      description: c.description,
    });
  };

  const handleUpdateConfigSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editConfigTarget) return;
    setEditConfigSubmitting(true);
    setEditConfigError(null);
    try {
      await configApi.updateConfig(editConfigTarget.config_key, editConfigForm);
      setEditConfigTarget(null);
      loadConfigs();
    } catch (err: unknown) {
      setEditConfigError(getErrorMessage(err));
    } finally {
      setEditConfigSubmitting(false);
    }
  };

  // Handle Config History View
  const openConfigHistory = async (key: string) => {
    setConfigHistoryModalOpen(true);
    setHistoryLoading(true);
    try {
      const h = await configApi.getConfigHistory(key);
      setConfigHistoryData(h);
    } catch (err: unknown) {
      toast.error('Failed to load history: ' + getErrorMessage(err));
    } finally {
      setHistoryLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-gray-900 flex items-center gap-2">
          <Settings className="h-6 w-6 text-emerald-600" />
            {language === 'am' ? 'ቅንብሮች' : 'Settings'}
          </h1>
        <p className="text-sm text-gray-500 mt-1">
            {language === 'am' ? 'የተጠቃሚዎችን መብትና የማህበሩን ደንቦች ያስተዳድሩ።' : 'Manage user access and review changes to cooperative rules.'}
          </p>
      </div>

      {/* Tabs */}
      <div className="border-b border-gray-200">
        <nav className="flex space-x-6">
          <button
            onClick={() => setActiveTab('users')}
            className={`py-3 text-sm font-semibold border-b-2 flex items-center gap-2 transition-colors ${
              activeTab === 'users'
                ? 'border-emerald-600 text-emerald-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            }`}
          >
            <Users className="h-4 w-4" />
            User Accounts & Roles
          </button>

          <button
            onClick={() => setActiveTab('config')}
            className={`py-3 text-sm font-semibold border-b-2 flex items-center gap-2 transition-colors ${
              activeTab === 'config'
                ? 'border-emerald-600 text-emerald-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            }`}
          >
            <Sliders className="h-4 w-4" />
            System Configuration (Effective Dated)
          </button>

          <button
            onClick={() => setActiveTab('audit')}
            className={`py-3 text-sm font-semibold border-b-2 flex items-center gap-2 transition-colors ${
              activeTab === 'audit'
                ? 'border-emerald-600 text-emerald-600'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            }`}
          >
            <History className="h-4 w-4" />
            Append-Only Audit Trail
          </button>
        </nav>
      </div>

      {/* =================================================================== */}
      {/* TAB 1: USERS                                                        */}
      {/* =================================================================== */}
      {activeTab === 'users' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-gray-900">
              Cooperative Operator Accounts ({usersData.total} Users)
            </h2>
            <Button
              variant="primary"
              size="sm"
              onClick={() => setIsUserModalOpen(true)}
              className="gap-2"
            >
              <UserPlus className="h-4 w-4" />
              Create Operator Account
            </Button>
          </div>

          {usersError && <Alert variant="error">{usersError}</Alert>}

          {usersLoading ? (
            <LoadingSpinner size="lg" text="Loading operator directory..." />
          ) : (
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-x-auto">
              <table className="w-full text-left text-xs text-gray-700">
                <thead className="bg-gray-50 border-b border-gray-200 uppercase font-semibold text-gray-600">
                  <tr>
                    <th className="px-5 py-3">Username</th>
                    <th className="px-5 py-3">Full Legal Name</th>
                    <th className="px-5 py-3">Email</th>
                    <th className="px-5 py-3">Role</th>
                    <th className="px-5 py-3 text-center">Status</th>
                    <th className="px-5 py-3">Enrolled</th>
                    <th className="px-5 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 font-mono">
                  {usersData.items.map((u) => (
                    <tr key={u.id} className="hover:bg-gray-50 font-sans">
                      <td className="px-5 py-3 font-mono font-bold text-gray-900">@{u.username}</td>
                      <td className="px-5 py-3 font-semibold text-gray-900">{u.full_name}</td>
                      <td className="px-5 py-3 text-gray-500">{u.email}</td>
                      <td className="px-5 py-3">
                        <Badge status={u.role} className="text-[10px]" />
                      </td>
                      <td className="px-5 py-3 text-center">
                        <Badge
                          variant={u.is_active ? 'success' : 'danger'}
                          className="text-[10px]"
                        >
                          {u.is_active ? 'ACTIVE' : 'DEACTIVATED'}
                        </Badge>
                      </td>
                      <td className="px-5 py-3 text-gray-400 font-mono text-[11px]">
                        {new Date(u.created_at).toLocaleDateString()}
                      </td>
                      <td className="px-5 py-3 text-right">
                        {u.is_active && u.role === 'MEMBER' && !u.member_id && (
                          <Button variant="outline" size="sm" onClick={() => setLinkTarget(u)}>Link member</Button>
                        )}
                        {u.is_active && u.username !== 'admin' && (
                          <Button
                            size="sm"
                            variant="danger"
                            className="px-2 py-0.5 text-[11px] gap-1"
                            onClick={() => handleDeactivate(u)}
                          >
                            <UserX className="h-3 w-3" /> Deactivate
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 2: SYSTEM CONFIGURATION (EFFECTIVE DATED)                       */}
      {/* =================================================================== */}
      {activeTab === 'config' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-gray-900">
              Statutory System Parameters & Effective Dating
            </h2>
            <span className="text-xs text-gray-500 font-mono">
              Cooperative Bylaws Version 2026.1
            </span>
          </div>

          {configError && <Alert variant="error">{configError}</Alert>}

          {configLoading ? (
            <LoadingSpinner size="lg" text="Loading configuration parameters..." />
          ) : (
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-x-auto">
              <table className="w-full text-left text-xs text-gray-700">
                <thead className="bg-gray-50 border-b border-gray-200 uppercase font-semibold text-gray-600">
                  <tr>
                    <th className="px-5 py-3">Config Key</th>
                    <th className="px-5 py-3">Active Value</th>
                    <th className="px-5 py-3 text-center">Data Type</th>
                    <th className="px-5 py-3">Effective From</th>
                    <th className="px-5 py-3">Description</th>
                    <th className="px-5 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 font-mono">
                  {configs.map((c) => (
                    <tr key={c.id} className="hover:bg-gray-50 font-sans">
                      <td className="px-5 py-3 font-mono font-bold text-emerald-900">{c.config_key}</td>
                      <td className="px-5 py-3 font-mono font-bold text-gray-900 text-sm">{c.config_value}</td>
                      <td className="px-5 py-3 text-center">
                        <Badge variant="neutral" className="text-[10px] font-mono">
                          {c.value_type}
                        </Badge>
                      </td>
                      <td className="px-5 py-3 font-mono text-xs text-gray-600">{c.effective_from}</td>
                      <td className="px-5 py-3 text-xs text-gray-600 truncate max-w-xs">{c.description}</td>
                      <td className="px-5 py-3 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          <Button
                            size="sm"
                            variant="outline"
                            className="px-2 py-1 text-xs gap-1"
                            onClick={() => openEditConfig(c)}
                          >
                            <Edit className="h-3 w-3" /> Update
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            className="px-2 py-1 text-xs gap-1"
                            onClick={() => openConfigHistory(c.config_key)}
                          >
                            <History className="h-3 w-3" /> History
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 3: AUDIT TRAIL                                                 */}
      {/* =================================================================== */}
      {activeTab === 'audit' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-gray-900 flex items-center gap-2">
              <FileSearch className="h-5 w-5 text-emerald-600" />
              System Audit Trail ({auditData.total} Recorded Events)
            </h2>
            <span className="text-xs text-emerald-700 font-semibold bg-emerald-50 px-2.5 py-1 rounded-md border border-emerald-200">
              Append-Only Immutability Guaranteed
            </span>
          </div>

          {auditError && <Alert variant="error">{auditError}</Alert>}

          <DataTable
            columns={[
              {
                header: 'Timestamp',
                accessor: (a: AuditLogResponse) => (
                  <span className="font-mono text-xs text-gray-600">
                    {new Date(a.created_at).toLocaleString()}
                  </span>
                ),
              },
              {
                header: 'Action',
                accessor: (a: AuditLogResponse) => <Badge status={a.action} className="text-[10px]" />,
                align: 'center' as const,
              },
              {
                header: 'Entity Type',
                accessor: (a: AuditLogResponse) => (
                  <span className="font-semibold text-gray-900">{a.entity_type}</span>
                ),
              },
              {
                header: 'Entity ID',
                accessor: (a: AuditLogResponse) => (
                  <span className="font-mono text-xs text-gray-500">
                    {a.entity_id ? a.entity_id.substring(0, 8) + '...' : '—'}
                  </span>
                ),
              },
              {
                header: 'User ID',
                accessor: (a: AuditLogResponse) => (
                  <span className="font-mono text-xs text-gray-700">
                    {a.user_id ? a.user_id.substring(0, 8) + '...' : 'System'}
                  </span>
                ),
              },
              {
                header: 'Client IP',
                accessor: (a: AuditLogResponse) => (
                  <span className="font-mono text-[11px] text-gray-400">{a.ip_address || '—'}</span>
                ),
              },
            ]}
            data={auditData.items}
            keyExtractor={(a) => a.id}
            isLoading={auditLoading}
            pagination={{
              currentPage: auditData.page,
              totalPages: auditData.pages,
              totalItems: auditData.total,
              onPageChange: (p) => setAuditPage(p),
            }}
          />
        </div>
      )}

      {/* Create User Modal */}
      <Modal
        isOpen={!!linkTarget}
        title="Link a member account"
        onClose={() => setLinkTarget(null)}
      >
        {linkTarget && <form className="space-y-4" onSubmit={async event => {
          event.preventDefault();
          const member_number = String(new FormData(event.currentTarget).get('member_number')).trim();
          setLinking(true);
          try {
            await usersApi.updateUser(linkTarget.id, {member_number});
            setLinkTarget(null);
            toast.success('Member account linked.');
            await loadUsers();
          } catch (error) {
            toast.error(getErrorMessage(error));
          } finally {
            setLinking(false);
          }
        }}>
          <p>Verify the identity of {linkTarget.full_name} (@{linkTarget.username}) before granting access to personal records. This link cannot be reassigned here.</p>
          <input required name="member_number" maxLength={20} aria-label="Member number" placeholder="Member number" className="w-full rounded-lg border p-3"/>
          <Button type="submit" isLoading={linking}>Confirm link</Button>
        </form>}
      </Modal>
      <Modal
        isOpen={isUserModalOpen}
        onClose={() => setIsUserModalOpen(false)}
        title="Create Cooperative System Operator"
        maxWidth="md"
      >
        {userModalError && <Alert variant="error" className="mb-4">{userModalError}</Alert>}

        <form onSubmit={handleUserCreate} className="space-y-4">
          <FormField label="Username" required>
            <input
              type="text"
              required
              value={userForm.username}
              onChange={(e) => setUserForm({ ...userForm, username: e.target.value })}
              placeholder="e.g. officer2"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-mono"
            />
          </FormField>

          <FormField label="Full Legal Name" required>
            <input
              type="text"
              required
              value={userForm.full_name}
              onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })}
              placeholder="e.g. Rahel Daniel"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <FormField label="Email Address" required>
            <input
              type="email"
              required
              value={userForm.email}
              onChange={(e) => setUserForm({ ...userForm, email: e.target.value })}
              placeholder="rahel@coop.et"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <FormField label="System Role" required>
            <select
              value={userForm.role}
              onChange={(e) => setUserForm({ ...userForm, member_number: undefined, role: e.target.value as UserRole })}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-semibold"
            >
              <option value="ADMIN">ADMIN (Full access)</option>
              <option value="OFFICER">OFFICER (Operations & verification)</option>
              <option value="CASHIER">CASHIER (Disbursements & receipts)</option>
              <option value="TREASURER">TREASURER (Interfund & approvals)</option>
              <option value="AUDITOR">AUDITOR (Read-only ledger & reports)</option>
              <option value="MEMBER">MEMBER (Personal portal)</option>
              <option value="VIEWER">VIEWER (Read-only)</option>
            </select>
          </FormField>

          {userForm.role === 'MEMBER' && (
            <FormField label="Member number" required>
              <input required maxLength={20} aria-label="Member number"
                value={userForm.member_number ?? ''}
                onChange={e => setUserForm({ ...userForm, member_number: e.target.value })}
                className="w-full rounded-lg border px-3 py-2 text-sm" />
              <p className="mt-2 text-xs">Verify the number and identity against the member directory before granting access.</p>
            </FormField>
          )}

          <FormField label="Initial Password" required>
            <input
              type="password"
              required
              value={userForm.password}
              onChange={(e) => setUserForm({ ...userForm, password: e.target.value })}
              placeholder="Minimum 8 characters"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsUserModalOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={userSubmitting}>
              Create Operator
            </Button>
          </div>
        </form>
      </Modal>

      {/* Edit Config Modal */}
      <Modal
        isOpen={!!editConfigTarget}
        onClose={() => setEditConfigTarget(null)}
        title={`Update Configuration: ${editConfigTarget?.config_key}`}
        maxWidth="md"
      >
        {editConfigError && <Alert variant="error" className="mb-4">{editConfigError}</Alert>}

        <form onSubmit={handleUpdateConfigSubmit} className="space-y-4">
          <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-900 flex items-start gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" />
            <div>
              <strong>Effective Dating Invariant:</strong> Updating this parameter creates a new version
              with the specified effective date. Historical records retain the prior value.
            </div>
          </div>

          <FormField label="New Parameter Value" required>
            <input
              type="text"
              required
              value={editConfigForm.config_value}
              onChange={(e) => setEditConfigForm({ ...editConfigForm, config_value: e.target.value })}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-mono font-bold"
            />
          </FormField>

          <FormField label="Effective From Date" required>
            <DualDatePicker
              value={editConfigForm.effective_from || ''}
              onChange={(d) => setEditConfigForm({ ...editConfigForm, effective_from: d })}
            />
          </FormField>

          <FormField label="Audit Justification / Board Resolution Reference" required>
            <textarea
              rows={2}
              required
              value={editConfigForm.description || ''}
              onChange={(e) => setEditConfigForm({ ...editConfigForm, description: e.target.value })}
              placeholder="e.g. General Assembly Minute #2026/04 resolution"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditConfigTarget(null)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={editConfigSubmitting}>
              Apply Versioned Update
            </Button>
          </div>
        </form>
      </Modal>

      {/* Config History Modal */}
      <Modal
        isOpen={configHistoryModalOpen}
        onClose={() => setConfigHistoryModalOpen(false)}
        title={`Version History: ${configHistoryData?.config_key}`}
        maxWidth="lg"
      >
        {historyLoading ? (
          <LoadingSpinner size="md" text="Loading historical audit versions..." />
        ) : (
          <div className="space-y-4">
            <p className="text-xs text-gray-500">
              Chronological ledger of all historical effective-dated changes for this parameter.
            </p>

            <div className="border border-gray-200 rounded-xl overflow-hidden">
              <table className="w-full text-left text-xs">
                <thead className="bg-gray-50 border-b uppercase font-semibold text-gray-600">
                  <tr>
                    <th className="px-4 py-2.5">Value</th>
                    <th className="px-4 py-2.5">Effective From</th>
                    <th className="px-4 py-2.5">Effective To</th>
                    <th className="px-4 py-2.5">Reason / Justification</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 font-mono">
                  {configHistoryData?.history.map((h) => (
                    <tr key={h.id} className="hover:bg-gray-50 font-sans">
                      <td className="px-4 py-2.5 font-mono font-bold text-gray-900">{h.config_value}</td>
                      <td className="px-4 py-2.5 font-mono text-emerald-800">{h.effective_from}</td>
                      <td className="px-4 py-2.5 font-mono text-gray-400">{h.effective_to || 'CURRENT'}</td>
                      <td className="px-4 py-2.5 text-xs text-gray-600">{h.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>

      {/* Deactivation Confirmation Modal */}
      <ConfirmationModal
        isOpen={isDeactivateModalOpen}
        onClose={() => {
          if (!isDeactivating) {
            setIsDeactivateModalOpen(false);
            setDeactivateTarget(null);
          }
        }}
        onConfirm={confirmDeactivate}
        title="Confirm User Account Deactivation"
        variant="danger"
        isLoading={isDeactivating}
        confirmText={isDeactivating ? 'Deactivating...' : 'Deactivate User'}
        cancelText="Cancel"
        message={
          deactivateTarget ? (
            <div>
              <p>
                Are you sure you want to deactivate the user account for{' '}
                <strong>{deactivateTarget.full_name}</strong> (@{deactivateTarget.username})?
              </p>
              <p className="mt-2 text-xs text-rose-700 dark:text-rose-400">
                This user will immediately lose system access and active session credentials.
              </p>
            </div>
          ) : (
            'Are you sure you want to deactivate this account?'
          )
        }
      />
    </div>
  );
};
