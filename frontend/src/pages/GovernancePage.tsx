import { useAuth } from '../context/AuthContext';
import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  Landmark,
  Scale,
  Lock,
  FileCheck2,
  FileText,
  Users,
  Download,
  Plus,
  RotateCcw,
  FileUp,
} from 'lucide-react';
import { useToast } from '../context/ToastContext';
import { useLanguage } from '../context/LanguageContext';
import {
  governanceApi,
  BoardMeeting,
  BoardResolution,
  MeetingType,
  ResolutionCategory,
} from '../api/governance';
import { vaultApi, DocumentVaultItem } from '../api/vault';
import { KpiCard, DataTable, Column, Badge, Button, Modal, FormField } from '../components/ui';
import { formatDualDate } from '../utils/ethiopianDate';

type GovernanceTab = 'MEETINGS' | 'RESOLUTIONS' | 'VAULT';

export const GovernancePage: React.FC = () => {
  const { toast } = useToast();
  const { language } = useLanguage();
  const { user } = useAuth();
  const admin = user?.role === 'ADMIN';
  const write = admin || user?.role === 'OFFICER';
  const vault = write || user?.role === 'TREASURER' || user?.role === 'AUDITOR';

  const [activeTab, setActiveTab] = useState<GovernanceTab>('MEETINGS');
  const [meetings, setMeetings] = useState<BoardMeeting[]>([]);
  const [resolutions, setResolutions] = useState<BoardResolution[]>([]);
  const [vaultDocs, setVaultDocs] = useState<DocumentVaultItem[]>([]);
  const [loading, setLoading] = useState(true);

  // Modals state
  const [isMeetingModalOpen, setIsMeetingModalOpen] = useState(false);
  const [isResolutionModalOpen, setIsResolutionModalOpen] = useState(false);
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [actionInProgress, setActionInProgress] = useState(false);

  // Meeting Form
  const [meetingForm, setMeetingForm] = useState({
    meeting_number: '',
    meeting_date: new Date().toISOString().split('T')[0],
    meeting_type: 'REGULAR_BOARD' as MeetingType,
    location: '',
    total_eligible_members: 0,
    members_present_count: 0,
    agenda: '',
    meeting_minutes: '',
    presided_by: '',
  });

  // Resolution Form
  const [resForm, setResForm] = useState({
    meeting_id: '',
    resolution_number: '',
    title: '',
    category: 'BUDGET_APPROVAL' as ResolutionCategory,
    resolution_text: '',
    votes_in_favor: 0,
    votes_against: 0,
    votes_abstained: 0,
    effective_date: new Date().toISOString().split('T')[0],
  });

  // Vault Upload Form
  const [uploadForm, setUploadForm] = useState({
    entity_type: 'MEETING_MINUTES',
    entity_id: '',
    is_confidential: true,
    file: null as File | null,
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [meetingsData, resData, docs] = await Promise.all([
        governanceApi.listMeetings(),
        governanceApi.listResolutions(),
        vault ? vaultApi.register() : [],
      ]);
      setVaultDocs(docs);
      setMeetings(meetingsData);
      setResolutions(resData);
    } catch {
      toast.error(language === 'am' ? 'የአመራር መረጃን ማምጣት አልተቻለም' : 'Failed to load governance data.');
    } finally {
      setLoading(false);
    }
  }, [toast, language, vault]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // KPIs
  const kpis = useMemo(() => {
    const totalMeetings = meetings.length;
    const avgQuorum =
      meetings.length > 0
        ? (
            meetings.reduce((acc, m) => acc + (parseFloat(m.quorum_percentage) || 0), 0) /
            meetings.length
          ).toFixed(1)
        : null;
    const activeRes = resolutions.filter((r) => r.status === 'ADOPTED').length;
    const totalDocs = vaultDocs.length;

    return {
      totalMeetings,
      avgQuorum: avgQuorum === null ? '—' : `${avgQuorum}%`,
      activeRes,
      totalDocs,
    };
  }, [meetings, resolutions, vaultDocs]);

  // Handlers
  const handleCreateMeeting = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionInProgress(true);
    try {
      await governanceApi.createMeeting(meetingForm);
      toast.success(
        language === 'am'
          ? 'የቦርድ ስብሰባ ቃለ-ጉባዔ ተመዝግቧል'
          : 'Meeting recorded. Check attendance and quorum on the meeting row.',
      );
      setIsMeetingModalOpen(false);
      setMeetingForm({
        ...meetingForm,
        meeting_number: '',
        agenda: '',
        meeting_minutes: '',
        members_present_count: 0,
      });
      await loadData();
    } catch {
      toast.error(language === 'am' ? 'ስብሰባውን መመዝገብ አልተቻለም' : 'Failed to create board meeting.');
    } finally {
      setActionInProgress(false);
    }
  };

  const handleApproveMeeting = async (meetingId: string) => {
    setActionInProgress(true);
    try {
      await governanceApi.approveMeeting(meetingId);
      toast.success(language === 'am' ? 'ቃለ-ጉባዔው ጸድቋል' : 'Meeting minutes approved.');
      await loadData();
    } catch {
      toast.error(language === 'am' ? 'ማጽደቅ አልተቻለም' : 'Failed to approve meeting minutes.');
    } finally {
      setActionInProgress(false);
    }
  };

  const handlePublishMeeting = async (meetingId: string) => {
    setActionInProgress(true);
    try {
      await governanceApi.publishMeeting(meetingId);
      toast.success(
        language === 'am'
          ? 'ቃለ-ጉባዔው ለአባላት ይፋ ተደርጓል'
          : 'Meeting minutes published for cooperative membership access.',
      );
      await loadData();
    } catch {
      toast.error(language === 'am' ? 'ይፋ ማድረግ አልተቻለም' : 'Failed to publish meeting minutes.');
    } finally {
      setActionInProgress(false);
    }
  };

  const handleCreateResolution = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resForm.meeting_id) {
      toast.warning(
        language === 'am' ? 'እባክዎ ተዛማጅ ስብሰባ ይምረጡ' : 'Please select associated board meeting.',
      );
      return;
    }

    setActionInProgress(true);
    try {
      await governanceApi.createResolution(resForm);
      toast.success(
        language === 'am' ? 'የቦርድ ውሳኔ (Resolution) ተመዝግቧል' : 'Board resolution formally recorded.',
      );
      setIsResolutionModalOpen(false);
      setResForm({
        ...resForm,
        resolution_number: '',
        title: '',
        resolution_text: '',
        votes_in_favor: 0,
        votes_against: 0,
        votes_abstained: 0,
      });
      await loadData();
    } catch {
      toast.error(language === 'am' ? 'ውሳኔውን መመዝገብ አልተቻለም' : 'Failed to create board resolution.');
    } finally {
      setActionInProgress(false);
    }
  };

  const handleUploadVaultDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadForm.file) {
      toast.warning(language === 'am' ? 'እባክዎ ፋይል ይምረጡ' : 'Please select a file to encrypt & upload.');
      return;
    }

    const entityId = uploadForm.entity_id;

    setActionInProgress(true);
    try {
      const doc = await vaultApi.uploadDocument(
        uploadForm.entity_type,
        entityId,
        uploadForm.file,
        uploadForm.is_confidential,
      );
      toast.success(
        language === 'am'
          ? 'ሰነዱ በAES-256 ተመስጥሮ በቮልት ተቀምጧል'
          : 'Document securely encrypted (AES-256-GCM) and stored in vault.',
      );
      setVaultDocs((prev) => [doc, ...prev]);
      setIsUploadModalOpen(false);
      setUploadForm({ ...uploadForm, file: null });
    } catch {
      toast.error(language === 'am' ? 'ሰነዱን መጫን አልተቻለም' : 'Failed to upload document to vault.');
    } finally {
      setActionInProgress(false);
    }
  };

  // Columns for Meetings
  const meetingColumns: Column<BoardMeeting>[] = [
    {
      header: language === 'am' ? 'የስብሰባ ቁጥር' : 'Meeting Number',
      accessor: (m: BoardMeeting) => (
        <span className="font-mono font-semibold text-xs text-slate-900 dark:text-slate-100">
          {m.meeting_number}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ቀን' : 'Meeting Date',
      accessor: (m: BoardMeeting) => (
        <span className="text-xs text-slate-700 dark:text-slate-300">
          {formatDualDate(m.meeting_date, language === 'am' ? 'am' : 'en')}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ዓይነት' : 'Type',
      accessor: (m: BoardMeeting) => (
        <span className="text-xs font-medium text-slate-800 dark:text-slate-200">
          {m.meeting_type.replace('_', ' ')}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ምልዓተ-ጉባዔ (Quorum)' : 'Quorum Attendance',
      accessor: (m: BoardMeeting) => (
        <div className="flex items-center space-x-1.5">
          {m.is_quorum_met ? (
            <Badge variant="success">
              {m.members_present_count}/{m.total_eligible_members} ({m.quorum_percentage}%)
            </Badge>
          ) : (
            <Badge variant="danger">
              {m.members_present_count}/{m.total_eligible_members} ({m.quorum_percentage}%)
            </Badge>
          )}
        </div>
      ),
    },
    {
      header: language === 'am' ? 'ሰብሳቢ' : 'Presided By',
      accessor: (m: BoardMeeting) => (
        <span className="text-xs text-slate-600 dark:text-slate-400">{m.presided_by}</span>
      ),
    },
    {
      header: language === 'am' ? 'ሁኔታ' : 'Status',
      accessor: (m: BoardMeeting) => (
        <Badge
          variant={m.status === 'PUBLISHED' ? 'success' : m.status === 'APPROVED' ? 'info' : 'warning'}
        >
          {m.status.replace('_', ' ')}
        </Badge>
      ),
    },
    {
      header: language === 'am' ? 'እርምጃ' : 'Actions',
      accessor: (m: BoardMeeting) => (
        <div className="flex items-center space-x-2">
          {!admin ? (
            '—'
          ) : m.status === 'DRAFT' ? (
            <Button
              size="sm"
              variant="outline"
              className="text-xs text-emerald-700 border-emerald-300"
              onClick={() => handleApproveMeeting(m.id)}
            >
              {language === 'am' ? 'አጽድቅ' : 'Approve'}
            </Button>
          ) : m.status === 'APPROVED' ? (
            <Button
              size="sm"
              variant="outline"
              className="text-xs text-sky-700 border-sky-300"
              onClick={() => handlePublishMeeting(m.id)}
            >
              {language === 'am' ? 'ይፋ አድርግ' : 'Publish'}
            </Button>
          ) : (
            <span className="text-[11px] text-emerald-600 dark:text-emerald-400 font-medium">
              Published
            </span>
          )}
        </div>
      ),
    },
  ];

  // Columns for Resolutions
  const resolutionColumns: Column<BoardResolution>[] = [
    {
      header: language === 'am' ? 'የውሳኔ ቁጥር' : 'Resolution #',
      accessor: (r: BoardResolution) => (
        <span className="font-mono font-semibold text-xs text-slate-900 dark:text-slate-100">
          {r.resolution_number}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ርዕስ' : 'Title & Scope',
      accessor: (r: BoardResolution) => (
        <div>
          <span className="font-semibold text-xs text-slate-900 dark:text-slate-100 block">
            {r.title}
          </span>
          <p className="text-[11px] text-slate-500 line-clamp-1">{r.resolution_text}</p>
        </div>
      ),
    },
    {
      header: language === 'am' ? 'ዓይነት' : 'Category',
      accessor: (r: BoardResolution) => <Badge variant="neutral">{r.category.replace('_', ' ')}</Badge>,
    },
    {
      header: language === 'am' ? 'ድምፅ (ድጋፍ/ተቃውሞ/ተአቅቦ)' : 'Vote Tally (For/Ag/Ab)',
      accessor: (r: BoardResolution) => (
        <span className="font-mono text-xs text-slate-800 dark:text-slate-200">
          {r.votes_in_favor} / {r.votes_against} / {r.votes_abstained}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ተግባራዊ የሚሆንበት ቀን' : 'Effective Date',
      accessor: (r: BoardResolution) => (
        <span className="text-xs text-slate-600 dark:text-slate-400">
          {formatDualDate(r.effective_date, language === 'am' ? 'am' : 'en')}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ሁኔታ' : 'Status',
      accessor: (r: BoardResolution) => (
        <Badge variant={r.status === 'ADOPTED' ? 'success' : 'danger'}>{r.status}</Badge>
      ),
    },
  ];

  // Columns for Vault Documents
  const vaultColumns: Column<DocumentVaultItem>[] = [
    {
      header: language === 'am' ? 'የሰነድ ስም' : 'Encrypted Document',
      accessor: (d: DocumentVaultItem) => (
        <div className="flex items-center space-x-2">
          <FileText className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
          <span className="font-medium text-xs text-slate-900 dark:text-slate-100 truncate max-w-[200px]">
            {d.filename}
          </span>
        </div>
      ),
    },
    {
      header: language === 'am' ? 'መጠን' : 'Size',
      accessor: (d: DocumentVaultItem) => (
        <span className="font-mono text-xs text-slate-600 dark:text-slate-400">
          {(d.file_size_bytes / 1024).toFixed(1)} KB
        </span>
      ),
    },
    {
      header: language === 'am' ? 'የምስጠራ ዘዴ' : 'Cipher Security',
      accessor: (d: DocumentVaultItem) => (
        <Badge variant="success">
          <Lock className="w-3 h-3 mr-1 inline" />
          {d.encryption_algorithm || 'AES-256-GCM'}
        </Badge>
      ),
    },
    {
      header: language === 'am' ? 'SHA-256 ማረጋገጫ' : 'SHA-256 Integrity Hash',
      accessor: (d: DocumentVaultItem) => (
        <span
          className="font-mono text-[10px] text-slate-400 truncate max-w-[140px] block"
          title={d.sha256_checksum}
        >
          {d.sha256_checksum}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'የተሰቀለበት ቀን' : 'Uploaded At',
      accessor: (d: DocumentVaultItem) => (
        <span className="text-xs text-slate-600 dark:text-slate-400">
          {formatDualDate(d.uploaded_at, language === 'am' ? 'am' : 'en')}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ማውረጃ' : 'Download',
      accessor: (d: DocumentVaultItem) => (
        <Button
          size="sm"
          variant="outline"
          className="text-xs"
          onClick={() =>
            vaultApi
              .downloadDocument(d.id, d.filename)
              .catch(() => toast.error('Unable to download this document.'))
          }
        >
          <Download className="w-3.5 h-3.5 mr-1" />
          {language === 'am' ? 'አውርድ' : 'Download'}
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-5">
        <div>
          <h1 className="text-2xl font-serif font-bold text-slate-900 dark:text-white flex items-center gap-2.5">
            <Landmark className="w-7 h-7 text-emerald-700 dark:text-emerald-500" />
            {language === 'am' ? 'የስራ አመራር ቦርድ እና ቮልት' : 'Governance and vault'}
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
            {language === 'am'
              ? 'የቦርድ ስብሰባዎች፣ የምልዓተ-ጉባዔ ምጣኔ፣ ውሳኔዎች (UBR-1 እስከ UBR-18) እና የተመሰጠረ ሰነድ ማስቀመጫ'
              : 'Record meetings and resolutions, then file supporting documents.'}
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <Button variant="outline" size="sm" onClick={loadData} disabled={loading}>
            <RotateCcw className={`w-4 h-4 mr-1.5 ${loading ? 'animate-spin' : ''}`} />
            {language === 'am' ? 'አድስ' : 'Refresh'}
          </Button>
          {write && activeTab === 'MEETINGS' && (
            <Button variant="primary" size="sm" onClick={() => setIsMeetingModalOpen(true)}>
              <Plus className="w-4 h-4 mr-1.5" />
              {language === 'am' ? 'አዲስ ስብሰባ መዝግብ' : 'Record Board Meeting'}
            </Button>
          )}
          {write && activeTab === 'RESOLUTIONS' && (
            <Button variant="primary" size="sm" onClick={() => setIsResolutionModalOpen(true)}>
              <Plus className="w-4 h-4 mr-1.5" />
              {language === 'am' ? 'አዲስ ውሳኔ አጽድቅ' : 'Adopt Resolution'}
            </Button>
          )}
          {vault && activeTab === 'VAULT' && (
            <Button variant="primary" size="sm" onClick={() => setIsUploadModalOpen(true)}>
              <FileUp className="w-4 h-4 mr-1.5" />
              {language === 'am' ? 'ሰነድ በምስጢር ስቀል' : 'Encrypt & Upload Doc'}
            </Button>
          )}
        </div>
      </div>

      {/* KPI Overview Strip */}
      <div className="metrics grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title={language === 'am' ? 'የተካሄዱ የቦርድ ስብሰባዎች' : 'Board Meetings Held'}
          value={kpis.totalMeetings}
          icon={Users}
          isLoading={loading}
          variant="default"
          subtitle={language === 'am' ? 'መደበኛ እና አስቸኳይ ስብሰባዎች' : 'Regular & Extraordinary assemblies'}
        />
        <KpiCard
          title={language === 'am' ? 'አማካይ ምልዓተ-ጉባዔ' : 'Average Quorum Attendance'}
          value={kpis.avgQuorum}
          icon={Scale}
          isLoading={loading}
          variant="primary"
          subtitle={language === 'am' ? 'የተመዘገበ ተሳትፎ' : 'Across recorded meetings'}
        />
        <KpiCard
          title={language === 'am' ? 'ተግባራዊ የተደረጉ ውሳኔዎች' : 'Adopted Resolutions'}
          value={kpis.activeRes}
          icon={FileCheck2}
          isLoading={loading}
          variant="default"
          subtitle={language === 'am' ? 'በሙሉ ድምፅ የጸደቁ' : 'Legally binding resolutions'}
        />
        <KpiCard
          title={language === 'am' ? 'በቮልት ውስጥ ያሉ የተመሰጠሩ ሰነዶች' : 'Encrypted Vault Records'}
          value={vault ? kpis.totalDocs : '—'}
          icon={Lock}
          isLoading={loading}
          variant="success"
          subtitle={language === 'am' ? 'AES-256-GCM + SHA-256' : 'AES-256-GCM + SHA-256'}
        />
      </div>

      {/* Tab Switcher */}
      <div className="flex gap-2 border-b border-slate-200 dark:border-slate-800 pb-2">
        <button
          onClick={() => setActiveTab('MEETINGS')}
          className={`px-4 py-2 text-xs font-semibold rounded-lg transition-colors flex items-center gap-2 ${
            activeTab === 'MEETINGS'
              ? 'bg-emerald-700 text-white shadow-xs'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800'
          }`}
        >
          <Landmark className="w-4 h-4" />
          {language === 'am' ? 'የቦርድ ስብሰባዎች እና ምልዓተ-ጉባዔ' : 'Board Meetings & Quorum'}
        </button>

        <button
          onClick={() => setActiveTab('RESOLUTIONS')}
          className={`px-4 py-2 text-xs font-semibold rounded-lg transition-colors flex items-center gap-2 ${
            activeTab === 'RESOLUTIONS'
              ? 'bg-emerald-700 text-white shadow-xs'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800'
          }`}
        >
          <Scale className="w-4 h-4" />
          {language === 'am' ? 'የቦርድ ውሳኔዎች (Resolutions & UBRs)' : 'Board Resolutions & Policy'}
        </button>

        {vault && (
          <button
            onClick={() => setActiveTab('VAULT')}
            className={`px-4 py-2 text-xs font-semibold rounded-lg transition-colors flex items-center gap-2 ${
              activeTab === 'VAULT'
                ? 'bg-emerald-700 text-white shadow-xs'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800'
            }`}
          >
            <Lock className="w-4 h-4" />
            {language === 'am' ? 'የተመሰጠረ ሰነድ ቮልት (Document Vault)' : 'Encrypted Document Vault'}
          </button>
        )}
      </div>

      {/* Tab 1: Meetings */}
      {activeTab === 'MEETINGS' && (
        <div className="bg-white dark:bg-[#0f172a] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden">
          <DataTable
            columns={meetingColumns}
            data={meetings}
            keyExtractor={(item) => item.id}
            isLoading={loading}
          />
        </div>
      )}

      {/* Tab 2: Resolutions */}
      {activeTab === 'RESOLUTIONS' && (
        <div className="bg-white dark:bg-[#0f172a] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden">
          <DataTable
            columns={resolutionColumns}
            data={resolutions}
            keyExtractor={(item) => item.id}
            isLoading={loading}
          />
        </div>
      )}

      {/* Tab 3: Vault */}
      {activeTab === 'VAULT' && (
        <div className="bg-white dark:bg-[#0f172a] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden">
          <DataTable
            columns={vaultColumns}
            data={vaultDocs}
            keyExtractor={(item) => item.id}
            isLoading={loading}
          />
        </div>
      )}

      {/* Modal: Create Meeting */}
      <Modal
        isOpen={isMeetingModalOpen}
        onClose={() => setIsMeetingModalOpen(false)}
        title={language === 'am' ? 'አዲስ የቦርድ ስብሰባ መዝግብ' : 'Record Board Governance Meeting'}
      >
        <form onSubmit={handleCreateMeeting} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label={language === 'am' ? 'የስብሰባ ቁጥር *' : 'Meeting Number *'}>
              <input
                type="text"
                required
                value={meetingForm.meeting_number}
                onChange={(e) => setMeetingForm({ ...meetingForm, meeting_number: e.target.value })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              />
            </FormField>

            <FormField label={language === 'am' ? 'የስብሰባ ቀን *' : 'Meeting Date *'}>
              <input
                type="date"
                required
                value={meetingForm.meeting_date}
                onChange={(e) => setMeetingForm({ ...meetingForm, meeting_date: e.target.value })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              />
            </FormField>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <FormField label={language === 'am' ? 'የስብሰባ ዓይነት *' : 'Meeting Type *'}>
              <select
                value={meetingForm.meeting_type}
                onChange={(e) => setMeetingForm({ ...meetingForm, meeting_type: e.target.value as any })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              >
                <option value="REGULAR_BOARD">Regular Board Meeting</option>
                <option value="EXTRAORDINARY_BOARD">Extraordinary Assembly</option>
                <option value="ANNUAL_GENERAL_ASSEMBLY">Annual General Assembly (AGA)</option>
              </select>
            </FormField>

            <FormField label={language === 'am' ? 'ተሳታፊ አባላት (Present) *' : 'Members Present *'}>
              <input
                type="number"
                min="1"
                required
                value={meetingForm.members_present_count}
                onChange={(e) =>
                  setMeetingForm({
                    ...meetingForm,
                    members_present_count: parseInt(e.target.value) || 0,
                  })
                }
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              />
            </FormField>

            <FormField label={language === 'am' ? 'ጠቅላላ ባለመብቶች (Eligible) *' : 'Eligible Members *'}>
              <input
                type="number"
                min="1"
                required
                value={meetingForm.total_eligible_members}
                onChange={(e) =>
                  setMeetingForm({
                    ...meetingForm,
                    total_eligible_members: parseInt(e.target.value) || 0,
                  })
                }
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              />
            </FormField>
          </div>

          <div className="work-form">
            <label>
              Chairperson
              <input
                required
                minLength={2}
                value={meetingForm.presided_by}
                onChange={(e) => setMeetingForm({ ...meetingForm, presided_by: e.target.value })}
              />
            </label>
            <label>
              Location
              <input
                required
                value={meetingForm.location}
                onChange={(e) => setMeetingForm({ ...meetingForm, location: e.target.value })}
              />
            </label>
          </div>
          <FormField label={language === 'am' ? 'የስብሰባው አጀንዳ *' : 'Meeting Agenda *'}>
            <textarea
              rows={2}
              required
              value={meetingForm.agenda}
              onChange={(e) => setMeetingForm({ ...meetingForm, agenda: e.target.value })}
              className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
            />
          </FormField>

          <FormField label={language === 'am' ? 'ቃለ-ጉባዔ (Minutes) *' : 'Meeting Minutes *'}>
            <textarea
              rows={3}
              required
              value={meetingForm.meeting_minutes}
              onChange={(e) => setMeetingForm({ ...meetingForm, meeting_minutes: e.target.value })}
              className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
            />
          </FormField>

          <div className="flex justify-end space-x-3 pt-3 border-t border-slate-200 dark:border-slate-800">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsMeetingModalOpen(false)}
              disabled={actionInProgress}
            >
              {language === 'am' ? 'ሰርዝ' : 'Cancel'}
            </Button>
            <Button type="submit" variant="primary" disabled={actionInProgress}>
              {actionInProgress ? 'Saving...' : language === 'am' ? 'መዝግብ' : 'Save Meeting Minutes'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Create Resolution */}
      <Modal
        isOpen={isResolutionModalOpen}
        onClose={() => setIsResolutionModalOpen(false)}
        title={language === 'am' ? 'አዲስ የቦርድ ውሳኔ (Resolution) ማጽደቂያ' : 'Adopt Board Resolution'}
      >
        <form onSubmit={handleCreateResolution} className="space-y-4">
          <div className="work-form">
            <label>
              Meeting
              <select
                required
                value={resForm.meeting_id}
                onChange={(e) => setResForm({ ...resForm, meeting_id: e.target.value })}
              >
                <option value="">Select a meeting</option>
                {meetings.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.meeting_number} · {m.meeting_date}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Effective date
              <input
                required
                type="date"
                value={resForm.effective_date}
                onChange={(e) => setResForm({ ...resForm, effective_date: e.target.value })}
              />
            </label>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label={language === 'am' ? 'የውሳኔ ቁጥር *' : 'Resolution Number *'}>
              <input
                type="text"
                required
                value={resForm.resolution_number}
                onChange={(e) => setResForm({ ...resForm, resolution_number: e.target.value })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              />
            </FormField>

            <FormField label={language === 'am' ? 'ዓይነት *' : 'Category *'}>
              <select
                value={resForm.category}
                onChange={(e) => setResForm({ ...resForm, category: e.target.value as any })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              >
                <option value="BUDGET_APPROVAL">Budget Approval</option>
                <option value="POLICY_AMENDMENT">Policy Amendment</option>
                <option value="SETTLEMENT_AUTHORIZATION">Settlement Authorization</option>
                <option value="CAPITAL_PROJECT">Capital Project</option>
                <option value="UBR_RESOLUTION">Bylaw (UBR) Resolution</option>
                <option value="OFFICER_APPOINTMENT">Officer Appointment</option>
              </select>
            </FormField>
          </div>

          <FormField label={language === 'am' ? 'የውሳኔው ርዕስ *' : 'Title *'}>
            <input
              type="text"
              required
              value={resForm.title}
              onChange={(e) => setResForm({ ...resForm, title: e.target.value })}
              className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
            />
          </FormField>

          <FormField label={language === 'am' ? 'የውሳኔው ሙሉ ጽሑፍ *' : 'Resolution Full Text *'}>
            <textarea
              rows={3}
              required
              value={resForm.resolution_text}
              onChange={(e) => setResForm({ ...resForm, resolution_text: e.target.value })}
              className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
            />
          </FormField>

          <div className="grid grid-cols-3 gap-3">
            <FormField label={language === 'am' ? 'ድጋፍ (For)' : 'Votes In Favor'}>
              <input
                type="number"
                min="0"
                value={resForm.votes_in_favor}
                onChange={(e) =>
                  setResForm({ ...resForm, votes_in_favor: parseInt(e.target.value) || 0 })
                }
                className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              />
            </FormField>
            <FormField label={language === 'am' ? 'ተቃውሞ (Against)' : 'Votes Against'}>
              <input
                type="number"
                min="0"
                value={resForm.votes_against}
                onChange={(e) =>
                  setResForm({ ...resForm, votes_against: parseInt(e.target.value) || 0 })
                }
                className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              />
            </FormField>
            <FormField label={language === 'am' ? 'ተአቅቦ (Abstained)' : 'Abstained'}>
              <input
                type="number"
                min="0"
                value={resForm.votes_abstained}
                onChange={(e) =>
                  setResForm({ ...resForm, votes_abstained: parseInt(e.target.value) || 0 })
                }
                className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
              />
            </FormField>
          </div>

          <div className="flex justify-end space-x-3 pt-3 border-t border-slate-200 dark:border-slate-800">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsResolutionModalOpen(false)}
              disabled={actionInProgress}
            >
              {language === 'am' ? 'ሰርዝ' : 'Cancel'}
            </Button>
            <Button type="submit" variant="primary" disabled={actionInProgress}>
              {actionInProgress ? 'Recording...' : language === 'am' ? 'ውሳኔውን አጽድቅ' : 'Adopt Resolution'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Upload to Encrypted Vault */}
      <Modal
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        title={
          language === 'am' ? 'ሰነድ በምስጢር ወደ ቮልት ስቀል (AES-256)' : 'Encrypt & Store Document in Vault'
        }
      >
        <form onSubmit={handleUploadVaultDoc} className="space-y-4">
          <div className="p-3 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/50 rounded-lg text-xs flex items-center gap-2.5">
            <Lock className="w-5 h-5 text-emerald-600 dark:text-emerald-400 shrink-0" />
            <span className="text-slate-700 dark:text-slate-300">
              Files uploaded to the vault are encrypted client-safe with AES-256-GCM and verified with
              SHA-256 integrity checksums.
            </span>
          </div>

          <FormField label={language === 'am' ? 'ፋይል ምረጥ *' : 'Select Document File *'}>
            <input
              type="file"
              required
              onChange={(e) =>
                setUploadForm({ ...uploadForm, file: e.target.files ? e.target.files[0] : null })
              }
              className="w-full text-xs p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
            />
          </FormField>

          <FormField label={language === 'am' ? 'የሰነድ ዓይነት *' : 'Entity Classification *'}>
            <select
              value={uploadForm.entity_type}
              onChange={(e) =>
                setUploadForm({ ...uploadForm, entity_type: e.target.value, entity_id: '' })
              }
              className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
            >
              <option value="MEETING_MINUTES">Board Governance Minutes</option>
              <option value="BOARD_RESOLUTION">Formal Resolution Document</option>
              <option value="AUDIT_REPORT">External Audit Certificate</option>
              <option value="LEASE_AGREEMENT">Commercial Lease Contract</option>
              <option value="CONTRACTOR_CONTRACT">Contractor Retention Agreement</option>
            </select>
          </FormField>

          <div className="work-form">
            <label>
              Linked record
              {['MEETING_MINUTES', 'BOARD_RESOLUTION'].includes(uploadForm.entity_type) ? (
                <select
                  required
                  value={uploadForm.entity_id}
                  onChange={(e) => setUploadForm({ ...uploadForm, entity_id: e.target.value })}
                >
                  <option value="">Select a record</option>
                  {uploadForm.entity_type === 'MEETING_MINUTES'
                    ? meetings.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.meeting_number}
                        </option>
                      ))
                    : resolutions.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.resolution_number} · {r.title}
                        </option>
                      ))}
                </select>
              ) : (
                <input
                  required
                  placeholder="Record ID (UUID)"
                  value={uploadForm.entity_id}
                  onChange={(e) => setUploadForm({ ...uploadForm, entity_id: e.target.value })}
                />
              )}
            </label>
          </div>
          <div className="flex items-center space-x-2">
            <input
              type="checkbox"
              id="confidential"
              checked={uploadForm.is_confidential}
              onChange={(e) => setUploadForm({ ...uploadForm, is_confidential: e.target.checked })}
              className="w-4 h-4 text-emerald-600 rounded border-slate-300 focus:ring-emerald-500"
            />
            <label htmlFor="confidential" className="text-xs text-slate-700 dark:text-slate-300">
              {language === 'am'
                ? 'ከፍተኛ ሚስጥራዊ ሰነድ (Strict RBAC Quarantine)'
                : 'Confidential (Strict RBAC Quarantine)'}
            </label>
          </div>

          <div className="flex justify-end space-x-3 pt-3 border-t border-slate-200 dark:border-slate-800">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsUploadModalOpen(false)}
              disabled={actionInProgress}
            >
              {language === 'am' ? 'ሰርዝ' : 'Cancel'}
            </Button>
            <Button type="submit" variant="primary" disabled={actionInProgress}>
              {actionInProgress
                ? 'Encrypting & Uploading...'
                : language === 'am'
                  ? 'ስቀል እና ምስጥር'
                  : 'Encrypt & Store'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
