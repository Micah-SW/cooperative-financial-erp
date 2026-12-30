import { ProjectDelivery } from '../components/ProjectDelivery';
import { projectPhasesApi } from '../api/projectPhases';
import { useLanguage } from '../context/LanguageContext';
import React, { useEffect, useState, useCallback, useMemo } from 'react';
import { useAuth } from '../context/AuthContext';
import { projectsApi, fundsApi } from '../api';
import { FundResponse, ProjectCreate, ProjectResponse, ProjectUpdate } from '../types';
import {
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  Badge,
  Modal,
  KpiCard,
  FormField,
  MoneyInput,
  MoneyDisplay,
  LoadingSpinner,
  Alert,
  DualDatePicker,
} from '../components/ui';
import { HardHat, Plus, Edit, TrendingUp, ShieldCheck, Calendar } from 'lucide-react';
import { getErrorMessage } from '../api/client';

export const ProjectsPage: React.FC = () => {
  const { language } = useLanguage();
  const { user } = useAuth();
  const canManage = user?.role === 'ADMIN' || user?.role === 'OFFICER' || user?.role === 'TREASURER';

  const [projects, setProjects] = useState<ProjectResponse[]>([]);
  const [funds, setFunds] = useState<FundResponse[]>([]);

  const [held, setHeld] = useState<number>();
  const kpis = useMemo(() => {
    const totalBudget = projects.reduce((acc, curr) => acc + (parseFloat(curr.budget) || 0), 0);
    const totalSpent = projects.reduce((acc, curr) => acc + (parseFloat(curr.spent) || 0), 0);
    const activeCount = projects.filter(
      (p) => p.status === 'UNDER_CONSTRUCTION' || p.status === 'PLANNING',
    ).length;

    return {
      totalBudget: totalBudget.toFixed(2),
      totalSpent: totalSpent.toFixed(2),
      activeCount,
    };
  }, [projects]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Create Modal State
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [createSubmitting, setCreateSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [createData, setCreateData] = useState<ProjectCreate>({
    name: '',
    description: '',
    budget: '',
    status: 'UNDER_CONSTRUCTION',
    fund_id: '',
    start_date: new Date().toISOString().split('T')[0],
    target_completion_date: '',
    notes: '',
  });

  // Edit / Status Update Modal State
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<ProjectResponse | null>(null);
  const [editSubmitting, setEditSubmitting] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const [editData, setEditData] = useState<ProjectUpdate>({
    name: '',
    description: '',
    budget: '',
    status: '',
    target_completion_date: '',
    completion_date: '',
    notes: '',
  });

  const loadProjects = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [projRes, fundsRes, retentions] = await Promise.all([
        projectsApi.listProjects({ per_page: 100 }),
        fundsApi.listFunds(),
        canManage || user?.role === 'AUDITOR' ? projectPhasesApi.getRetentions(undefined, 'HELD') : null,
      ]);
      const all = [...projRes.items];
      for (let page = 2; page <= projRes.pages; page++)
        all.push(...(await projectsApi.listProjects({ page, per_page: 100 })).items);
      setProjects(all);
      setFunds(fundsRes.filter((f) => f.is_active && f.fund_type === 'PROJECT'));
      setHeld(retentions?.reduce((sum, r) => sum + Number(r.retention_amount), 0));
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [canManage, user?.role]);

  useEffect(() => {
    loadProjects();
  }, [loadProjects]);

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateSubmitting(true);
    setCreateError(null);
    try {
      await projectsApi.createProject({
        ...createData,
        target_completion_date: createData.target_completion_date || undefined,
      });
      setIsCreateModalOpen(false);
      loadProjects();
    } catch (err: unknown) {
      setCreateError(getErrorMessage(err));
    } finally {
      setCreateSubmitting(false);
    }
  };

  const openEditModal = (p: ProjectResponse) => {
    setEditTarget(p);
    setEditData({
      name: p.name,
      description: p.description || '',
      budget: p.budget,
      status: p.status,
      target_completion_date: p.target_completion_date || '',
      completion_date: p.completion_date || '',
      notes: p.notes || '',
    });
    setIsEditModalOpen(true);
  };

  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editTarget) return;
    setEditSubmitting(true);
    setEditError(null);
    try {
      await projectsApi.updateProject(editTarget.id, editData);
      setIsEditModalOpen(false);
      setEditTarget(null);
      loadProjects();
    } catch (err: unknown) {
      setEditError(getErrorMessage(err));
    } finally {
      setEditSubmitting(false);
    }
  };

  if (isLoading) {
    return <LoadingSpinner size="lg" text="Loading capital projects and mall construction budgets..." />;
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900 flex items-center gap-2">
            <HardHat className="h-6 w-6 text-emerald-600" />
            {language === 'am' ? 'የካፒታል ፕሮጀክቶች' : 'Capital projects'}
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            {language === 'am'
              ? 'የፕሮጀክት ወጪን ከበጀት ጋር ያነጻጽሩ።'
              : 'Compare spending with each project budget and track milestones.'}
          </p>
        </div>

        {canManage && (
          <Button variant="primary" onClick={() => setIsCreateModalOpen(true)} className="gap-2">
            <Plus className="h-4 w-4" />
            New Capital Project
          </Button>
        )}
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* Institutional KPI Strip */}
      <div className="metrics grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Total Capital Budget"
          value={`ETB ${parseFloat(kpis.totalBudget).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={HardHat}
          variant="default"
          subtitle="All active development projects"
        />
        <KpiCard
          title="Spent to Date"
          value={`ETB ${parseFloat(kpis.totalSpent).toLocaleString('en-US', { minimumFractionDigits: 2 })}`}
          icon={TrendingUp}
          variant="primary"
          subtitle="Certified milestone disbursements"
        />
        <KpiCard
          title="Retention held (2040)"
          value={
            held === undefined
              ? '—'
              : `ETB ${held.toLocaleString('en-US', { minimumFractionDigits: 2 })}`
          }
          icon={ShieldCheck}
          variant="default"
          subtitle="Outstanding contractor liabilities"
        />
        <KpiCard
          title="Active Projects Count"
          value={kpis.activeCount}
          icon={HardHat}
          variant="success"
          subtitle="Under construction or planning"
        />
      </div>

      {/* Projects Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {projects.length === 0 ? (
          <div className="col-span-full py-12 text-center text-gray-400 bg-white rounded-xl border border-gray-200">
            No capital projects registered.
          </div>
        ) : (
          projects.map((proj) => {
            const budgetNum = parseFloat(proj.budget || '0');
            const spentNum = parseFloat(proj.spent || '0');
            const pct = budgetNum > 0 ? Math.min(Math.round((spentNum / budgetNum) * 100), 100) : 0;

            let barColor = 'bg-emerald-600';
            if (pct > 90) barColor = 'bg-rose-600';
            else if (pct > 75) barColor = 'bg-amber-500';

            return (
              <Card
                key={proj.id}
                className="border-slate-200 hover:border-emerald-500 transition-colors"
              >
                <CardHeader>
                  <div>
                    <CardTitle className="text-lg">{proj.name}</CardTitle>
                    <p className="text-xs text-gray-500 mt-0.5 line-clamp-1">
                      {proj.description || 'Capital Project'}
                    </p>
                  </div>
                  <Badge status={proj.status} />
                </CardHeader>
                <CardContent className="space-y-4">
                  {/* Budget vs Spent Progress Bar */}
                  <div>
                    <div className="flex items-center justify-between text-xs mb-1.5 font-medium">
                      <span className="text-gray-500">Expenditure Progress</span>
                      <span className="font-mono font-bold text-gray-900">{pct}% spent</span>
                    </div>
                    <div className="w-full bg-gray-100 rounded-full h-3 overflow-hidden border border-gray-200">
                      <div
                        className={`h-full transition-all duration-500 rounded-full ${barColor}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div className="flex items-center justify-between text-xs mt-2 font-mono">
                      <div>
                        <span className="text-gray-400 block text-[10px] uppercase font-sans">
                          Spent to Date
                        </span>
                        <span className="font-bold text-emerald-800">
                          <MoneyDisplay amount={proj.spent} />
                        </span>
                      </div>
                      <div className="text-right">
                        <span className="text-gray-400 block text-[10px] uppercase font-sans">
                          Approved Budget
                        </span>
                        <span className="font-bold text-gray-900">
                          <MoneyDisplay amount={proj.budget} />
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Project Milestone Metadata */}
                  <div className="grid grid-cols-2 gap-3 pt-3 border-t border-gray-100 text-xs">
                    <div className="flex items-center gap-2 text-gray-600">
                      <Calendar className="h-4 w-4 text-emerald-600 shrink-0" />
                      <div>
                        <span className="text-[10px] text-gray-400 block">Commencement</span>
                        <span className="font-medium text-gray-900">{proj.start_date}</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 text-gray-600">
                      <TrendingUp className="h-4 w-4 text-emerald-600 shrink-0" />
                      <div>
                        <span className="text-[10px] text-gray-400 block">Target Completion</span>
                        <span className="font-medium text-gray-900">
                          {proj.target_completion_date || 'In Progress'}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Footer Action */}
                  <div className="toolbar pt-2 text-xs">
                    <ProjectDelivery id={proj.id} name={proj.name} reload={loadProjects} />
                    {canManage && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="gap-1.5 text-xs py-1"
                        onClick={() => openEditModal(proj)}
                      >
                        <Edit className="h-3.5 w-3.5" />
                        Update Status & Budget
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })
        )}
      </div>

      {/* Create Project Modal */}
      <Modal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        title="Initialize New Capital Development Project"
        maxWidth="lg"
      >
        {createError && (
          <Alert variant="error" className="mb-4">
            {createError}
          </Alert>
        )}

        <form onSubmit={handleCreateSubmit} className="space-y-4">
          <FormField label="Project Name" required>
            <input
              type="text"
              required
              value={createData.name}
              onChange={(e) => setCreateData({ ...createData, name: e.target.value })}
              placeholder="e.g. Commercial Mall Construction - Phase 2"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <FormField label="Project Description">
            <textarea
              rows={2}
              value={createData.description || ''}
              onChange={(e) => setCreateData({ ...createData, description: e.target.value })}
              placeholder="Scope of works, contractors, architectural deliverables..."
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="grid grid-cols-2 gap-4">
            <FormField label="Approved Capital Budget (ETB)" required>
              <MoneyInput
                value={createData.budget || ''}
                onChange={(val) => setCreateData({ ...createData, budget: val })}
                required
              />
            </FormField>

            <FormField label="Linked Restricted Fund" required>
              <select
                value={createData.fund_id}
                onChange={(e) => setCreateData({ ...createData, fund_id: e.target.value })}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
                required
              >
                <option value="">Select project fund</option>
                {funds.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} ({f.fund_type})
                  </option>
                ))}
              </select>
            </FormField>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <FormField label="Commencement Date" required>
              <DualDatePicker
                value={createData.start_date || ''}
                onChange={(d) => setCreateData({ ...createData, start_date: d })}
              />
            </FormField>

            <FormField label="Target Completion Date">
              <DualDatePicker
                value={createData.target_completion_date || ''}
                onChange={(d) => setCreateData({ ...createData, target_completion_date: d })}
              />
            </FormField>
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button type="button" variant="outline" onClick={() => setIsCreateModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={createSubmitting}>
              Create Project
            </Button>
          </div>
        </form>
      </Modal>

      {/* Update Project Status Modal */}
      <Modal
        isOpen={isEditModalOpen}
        onClose={() => setIsEditModalOpen(false)}
        title="Update Capital Project Status & Milestones"
        maxWidth="md"
      >
        {editError && (
          <Alert variant="error" className="mb-4">
            {editError}
          </Alert>
        )}

        <form onSubmit={handleEditSubmit} className="space-y-4">
          <FormField label="Lifecycle Phase Status" required>
            <select
              value={editData.status}
              onChange={(e) => setEditData({ ...editData, status: e.target.value })}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-semibold"
              required
            >
              <option value="PLANNING">PLANNING</option>
              <option value="UNDER_CONSTRUCTION">UNDER_CONSTRUCTION</option>
              <option value="OPERATIONAL">OPERATIONAL</option>
              <option value="COMPLETED">COMPLETED</option>
              <option value="SUSPENDED">SUSPENDED</option>
            </select>
          </FormField>

          <FormField label="Revised Approved Budget (ETB)">
            <MoneyInput
              value={editData.budget || ''}
              onChange={(val) => setEditData({ ...editData, budget: val })}
            />
          </FormField>

          <FormField label="Target Completion Date">
            <DualDatePicker
              value={editData.target_completion_date || ''}
              onChange={(d) => setEditData({ ...editData, target_completion_date: d })}
            />
          </FormField>

          <FormField label="Progress Notes / Minutes Reference">
            <textarea
              rows={2}
              value={editData.notes || ''}
              onChange={(e) => setEditData({ ...editData, notes: e.target.value })}
              placeholder="Board review notes, contractor phase certificates..."
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button type="button" variant="outline" onClick={() => setIsEditModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={editSubmitting}>
              Save Changes
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
