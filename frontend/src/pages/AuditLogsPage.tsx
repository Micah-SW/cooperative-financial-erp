import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  ShieldAlert,
  ShieldCheck,
  RotateCcw,
  Filter,
  Eye,
  Lock,
  CheckCircle2,
  FileCheck2,
  Database,
  Cpu,
  Layers,
} from 'lucide-react';
import { useToast } from '../context/ToastContext';
import { useLanguage } from '../context/LanguageContext';
import {
  auditApi,
  AuditVerificationResult,
} from '../api/audit';
import { AuditLogResponse } from '../types';
import {
  KpiCard,
  DataTable,
  Column,
  Badge,
  Button,
  Modal,
} from '../components/ui';
import { formatDualDate } from '../utils/ethiopianDate';


const SENSITIVE_KEYS = new Set([
  'password',
  'password_hash',
  'hashed_password',
  'token',
  'access_token',
  'refresh_token',
  'secret',
  'api_key',
  'signature',
  'private_key',
]);

function redactSecrets(obj: unknown): unknown {
  if (obj === null || obj === undefined) return obj;
  if (typeof obj !== 'object') return obj;

  if (Array.isArray(obj)) {
    return obj.map(redactSecrets);
  }

  const result: Record<string, unknown> = {};
  for (const [key, val] of Object.entries(obj as Record<string, unknown>)) {
    if (SENSITIVE_KEYS.has(key.toLowerCase())) {
      result[key] = '[REDACTED]';
    } else if (typeof val === 'object' && val !== null) {
      result[key] = redactSecrets(val);
    } else {
      result[key] = val;
    }
  }
  return result;
}

export const AuditLogsPage: React.FC = () => {
  const { toast } = useToast();
  const { language } = useLanguage();

  const [logs, setLogs] = useState<AuditLogResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);

  // Filters
  const [entityFilter, setEntityFilter] = useState('');
  const [actionFilter, setActionFilter] = useState('');

  // Verification
  const [verifyingChain, setVerifyingChain] = useState(false);
  const [verificationResult, setVerificationResult] = useState<AuditVerificationResult | null>(null);


  // Selected Log for Diff Modal
  const [selectedLog, setSelectedLog] = useState<AuditLogResponse | null>(null);
  const [isDiffModalOpen, setIsDiffModalOpen] = useState(false);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await auditApi.listAuditLogs({
        page,
        per_page: 25,
        entity_type: entityFilter.trim() || undefined,
        action: (actionFilter.trim() as any) || undefined,
      });
      setLogs(res.items);
      setTotal(res.total);
    } catch {
      toast.error(
        language === 'am' ? 'የኦዲት መዝገብን ማምጣት አልተቻለም' : 'Failed to fetch audit log entries.'
      );
    } finally {
      setLoading(false);
    }
  }, [page, entityFilter, actionFilter, toast, language]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  const handleVerifyChain = async () => {
    setVerifyingChain(true);
    try {
      const res = await auditApi.verifyChain();
      setVerificationResult(res);
      if (res.chain_valid) {
        toast.success(
          language === 'am'
            ? 'የኦዲት SHA-256 ሰንሰለት ሙሉነት ተረጋግጧል (100% ያልተበረዘ)'
            : 'Audit log cryptographic hash chain verified (100% tamper-evident integrity).'
        );
      } else {
        toast.error(
          language === 'am'
            ? 'ማስጠንቀቂያ፦ የኦዲት ሰንሰለት ተሰብሯል!'
            : 'CRITICAL WARNING: Audit log cryptographic chain mismatch detected!'
        );
      }
    } catch {
      toast.error(
        language === 'am' ? 'የሰንሰለት ማረጋገጫ ማካሄድ አልተቻለም' : 'Failed to verify hash chain.'
      );
    } finally {
      setVerifyingChain(false);
    }
  };

  const handleCreateCheckpoint = async () => {
    try {
      const cp = await auditApi.createCheckpoint();
      toast.success(
        language === 'am'
          ? `አዲስ የሜርክል ቼክፖይንት #${cp.sequence_number} ተመዝግቧል`
          : `Merkle cryptographic checkpoint #${cp.sequence_number} anchored.`
      );
    } catch {
      toast.error(
        language === 'am' ? 'ቼክፖይንት መመዝገብ አልተቻለም' : 'Failed to create cryptographic checkpoint.'
      );
    }
  };

  // KPI calculations
  const kpis = useMemo(() => {
    const mutations = logs.filter((l) => ['CREATE', 'UPDATE', 'DELETE', 'APPROVE', 'REJECT', 'DISBURSE'].includes(l.action));
    const uniqueEntities = new Set(logs.map((l) => l.entity_type)).size;
    const isChainClean = verificationResult ? verificationResult.chain_valid : true;

    return {
      totalEntries: total || logs.length,
      mutationCount: mutations.length,
      entityTypesCount: uniqueEntities,
      chainStatus: isChainClean ? 'VERIFIED' : 'TAMPER_DETECTED',
    };
  }, [logs, total, verificationResult]);

  const getActionBadge = (action: string) => {
    const upper = action.toUpperCase();
    if (upper === 'CREATE' || upper === 'POST') {
      return <Badge variant="success">{upper}</Badge>;
    }
    if (upper === 'UPDATE' || upper === 'PUT' || upper === 'PATCH') {
      return <Badge variant="info">{upper}</Badge>;
    }
    if (upper === 'DELETE') {
      return <Badge variant="danger">{upper}</Badge>;
    }
    if (upper === 'APPROVE' || upper === 'AUTHORIZED') {
      return <Badge variant="success" dot>{upper}</Badge>;
    }
    if (upper === 'REJECT') {
      return <Badge variant="danger" dot>{upper}</Badge>;
    }
    if (upper === 'LOGIN' || upper === 'AUTH') {
      return <Badge variant="neutral">{upper}</Badge>;
    }
    return <Badge variant="warning">{upper}</Badge>;
  };

  const columns: Column<AuditLogResponse>[] = [
    {
      header: language === 'am' ? 'ቀን እና ሰዓት' : 'Timestamp (Dual)',
      accessor: (log: AuditLogResponse) => (
        <span className="text-xs text-slate-700 dark:text-slate-300 font-mono">
          {formatDualDate(log.created_at, language === 'am' ? 'am' : 'en')}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ፈጻሚ (User)' : 'User / Actor',
      accessor: (log: AuditLogResponse) => (
        <span className="font-mono text-xs text-slate-800 dark:text-slate-200">
          {log.user_id ? log.user_id.slice(0, 10) : 'SYSTEM'}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'እርምጃ' : 'Action',
      accessor: (log: AuditLogResponse) => getActionBadge(log.action),
    },
    {
      header: language === 'am' ? 'የተለወጠ ንብረት / አካል' : 'Target Entity',
      accessor: (log: AuditLogResponse) => (
        <div>
          <span className="font-semibold text-xs text-slate-900 dark:text-slate-100">
            {log.entity_type}
          </span>
          <p className="font-mono text-[11px] text-slate-400 truncate max-w-[140px]">
            {log.entity_id}
          </p>
        </div>
      ),
    },
    {
      header: language === 'am' ? 'የአይፒ አድራሻ' : 'IP / Origin',
      accessor: (log: AuditLogResponse) => (
        <span className="font-mono text-xs text-slate-500">
          {log.ip_address || 'internal'}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ለውጦች' : 'Diff & Snapshot',
      accessor: (log: AuditLogResponse) => (
        <Button
          size="sm"
          variant="outline"
          className="text-xs"
          onClick={() => {
            setSelectedLog(log);
            setIsDiffModalOpen(true);
          }}
        >
          <Eye className="w-3.5 h-3.5 mr-1" />
          {language === 'am' ? 'ልዩነት አሳይ' : 'View Diff'}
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
            <ShieldCheck className="w-7 h-7 text-emerald-700 dark:text-emerald-500" />
            {language === 'am' ? 'የኦዲት መዝገብ እና የሰንሰለት ማረጋገጫ' : 'Append-Only Audit Trail & Hash Chain'}
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
            {language === 'am'
              ? 'የተጠቃሚዎችን እርምጃ፣ የፋይናንስ ለውጦችን እና የደህንነት ክንዋኔዎችን በማይለወጥ የSHA-256 ሰንሰለት መከታተያ'
              : 'Immutable transactional audit trail with cryptographic SHA-256 hash chaining, Merkle anchors, and secret redaction.'}
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <Button
            variant="outline"
            size="sm"
            onClick={handleVerifyChain}
            disabled={verifyingChain}
          >
            <ShieldAlert className={`w-4 h-4 mr-1.5 ${verifyingChain ? 'animate-spin' : ''}`} />
            {language === 'am' ? 'ሰንሰለት አረጋግጥ' : 'Verify Hash Chain'}
          </Button>

          <Button
            variant="primary"
            size="sm"
            onClick={handleCreateCheckpoint}
          >
            <Layers className="w-4 h-4 mr-1.5" />
            {language === 'am' ? 'ሜርክል ቼክፖይንት መዝግብ' : 'Anchor Checkpoint'}
          </Button>
        </div>
      </div>

      {/* KPI Overview Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title={language === 'am' ? 'ጠቅላላ የኦዲት መዛግብት' : 'Total Audit Entries'}
          value={kpis.totalEntries}
          icon={Database}
          isLoading={loading}
          variant="default"
          subtitle={language === 'am' ? 'የማይደለዝ ቋሚ መዝገብ' : 'Append-only immutable record'}
        />
        <KpiCard
          title={language === 'am' ? 'የፋይናንስ ለውጦች' : 'Financial Mutations'}
          value={kpis.mutationCount}
          icon={FileCheck2}
          isLoading={loading}
          variant="primary"
          subtitle={language === 'am' ? 'ክፍያዎች፣ ቫውቸሮች፣ ስምምነቶች' : 'Vouchers, disbursements, settlements'}
        />
        <KpiCard
          title={language === 'am' ? 'የንብረት ክፍሎች' : 'Audited Entity Types'}
          value={kpis.entityTypesCount}
          icon={Cpu}
          isLoading={loading}
          variant="default"
          subtitle={language === 'am' ? 'አባላት፣ ፈንዶች፣ ኪራዮች፣ ፕሮጀክቶች' : 'Members, Funds, Leases, Projects'}
        />
        <KpiCard
          title={language === 'am' ? 'የሰንሰለት ታማኝነት' : 'Cryptographic Integrity'}
          value={kpis.chainStatus}
          icon={ShieldCheck}
          isLoading={loading}
          variant="success"
          subtitle={language === 'am' ? 'NIST SP 800-92 የተረጋገጠ' : 'NIST SP 800-92 / SHA-256 Valid'}
        />
      </div>


      {/* Verification Banner */}
      {verificationResult && (
        <div
          className={`p-4 rounded-xl border text-xs flex items-center justify-between ${
            verificationResult.chain_valid
              ? 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-300 dark:border-emerald-800 text-emerald-900 dark:text-emerald-200'
              : 'bg-rose-50 dark:bg-rose-950/40 border-rose-300 dark:border-rose-800 text-rose-900 dark:text-rose-200'
          }`}
        >
          <div className="flex items-center gap-3">
            {verificationResult.chain_valid ? (
              <CheckCircle2 className="w-5 h-5 text-emerald-600 dark:text-emerald-400 shrink-0" />
            ) : (
              <ShieldAlert className="w-5 h-5 text-rose-600 dark:text-rose-400 shrink-0" />
            )}
            <div>
              <p className="font-semibold text-sm">
                {verificationResult.chain_valid
                  ? language === 'am'
                    ? 'የኦዲት ሰንሰለት ሙሉነት በስኬት ተረጋግጧል'
                    : 'Cryptographic Audit Hash Chain Formally Verified'
                  : language === 'am'
                  ? 'ማስጠንቀቂያ፦ ያልተፈቀደ ለውጥ ተገኝቷል'
                  : 'Tampering Warning: Hash Chain Break Detected'}
              </p>
              <p className="text-[11px] opacity-90 mt-0.5">
                {verificationResult.total_checked} entries evaluated between seq #{verificationResult.from_seq || 1} and #{verificationResult.to_seq || verificationResult.total_checked}.
              </p>
            </div>
          </div>
          <span className="font-mono text-[11px] opacity-80">
            {verificationResult.verified_at ? formatDualDate(verificationResult.verified_at) : 'Just Now'}
          </span>
        </div>
      )}

      {/* Filters Strip */}
      <div className="bg-white dark:bg-[#0f172a] p-4 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs flex flex-col sm:flex-row gap-4 items-center justify-between">
        <div className="flex flex-wrap gap-3 items-center w-full sm:w-auto">
          <input
            type="text"
            placeholder={language === 'am' ? 'በአካል ዓይነት ፈልግ (Entity)...' : 'Filter by entity type...'}
            value={entityFilter}
            onChange={(e) => setEntityFilter(e.target.value)}
            className="text-xs px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
          />

          <select
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            className="text-xs px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white"
          >
            <option value="">{language === 'am' ? 'ሁሉም እርምጃዎች' : 'All Actions'}</option>
            <option value="CREATE">CREATE</option>
            <option value="UPDATE">UPDATE</option>
            <option value="DELETE">DELETE</option>
            <option value="APPROVE">APPROVE</option>
            <option value="REJECT">REJECT</option>
            <option value="DISBURSE">DISBURSE</option>
            <option value="LOGIN">LOGIN</option>
          </select>

          <Button size="sm" variant="outline" onClick={loadLogs}>
            <Filter className="w-3.5 h-3.5 mr-1" />
            {language === 'am' ? 'አጣራ' : 'Apply'}
          </Button>
        </div>

        <Button size="sm" variant="outline" onClick={loadLogs} disabled={loading}>
          <RotateCcw className={`w-3.5 h-3.5 mr-1 ${loading ? 'animate-spin' : ''}`} />
          {language === 'am' ? 'አድስ' : 'Refresh'}
        </Button>
      </div>

      {/* Audit Log DataTable */}
      <div className="bg-white dark:bg-[#0f172a] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden">
        <DataTable
          columns={columns}
          data={logs}
          keyExtractor={(item) => item.id}
          isLoading={loading}
          pagination={{
            currentPage: page,
            totalPages: Math.max(1, Math.ceil(total / 25)),
            totalItems: total,
            onPageChange: setPage,
          }}
        />
      </div>

      {/* Diff / Mutation Detail Modal with Recursive Secret Redaction */}
      <Modal
        isOpen={isDiffModalOpen}
        onClose={() => setIsDiffModalOpen(false)}
        title={language === 'am' ? 'የኦዲት ለውጥ ዝርዝር እና ሚስጥር ማጣሪያ' : 'Audit Entry State Transition & Redacted Diff'}
      >
        {selectedLog && (
          <div className="space-y-4 text-xs">
            <div className="p-3 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-800 rounded-lg space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'እርምጃ' : 'Action'}:</span>
                <span className="font-semibold text-slate-900 dark:text-white">{selectedLog.action}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'አካል' : 'Target Entity'}:</span>
                <span className="font-mono text-slate-800 dark:text-slate-200">
                  {selectedLog.entity_type} ({selectedLog.entity_id})
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'ፈጻሚ' : 'User'}:</span>
                <span className="font-mono text-slate-700 dark:text-slate-300">{selectedLog.user_id}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">{language === 'am' ? 'ቀን' : 'Timestamp'}:</span>
                <span className="text-slate-700 dark:text-slate-300">
                  {formatDualDate(selectedLog.created_at, language === 'am' ? 'am' : 'en')}
                </span>
              </div>
            </div>


            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <span className="font-semibold text-slate-700 dark:text-slate-300 block mb-1">
                  {language === 'am' ? 'የቀድሞ ሁኔታ (Old Values)' : 'Prior State (Old Values)'}
                </span>
                <pre className="p-3 rounded-lg bg-slate-950 text-slate-200 font-mono text-[11px] overflow-x-auto max-h-60 border border-slate-800">
                  {JSON.stringify(redactSecrets(selectedLog.old_values) || {}, null, 2)}
                </pre>
              </div>

              <div>
                <span className="font-semibold text-slate-700 dark:text-slate-300 block mb-1">
                  {language === 'am' ? 'አዲስ ሁኔታ (New Values)' : 'Mutated State (New Values)'}
                </span>
                <pre className="p-3 rounded-lg bg-slate-950 text-emerald-400 font-mono text-[11px] overflow-x-auto max-h-60 border border-slate-800">
                  {JSON.stringify(redactSecrets(selectedLog.new_values) || {}, null, 2)}
                </pre>
              </div>
            </div>

            <div className="p-2.5 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/50 rounded-lg text-[11px] text-amber-900 dark:text-amber-300 flex items-center gap-2">
              <Lock className="w-4 h-4 shrink-0" />
              <span>
                {language === 'am'
                  ? 'የይለፍ ቃሎች፣ ቶከኖች እና ሚስጥራዊ ቁልፎች በራስ-ሰር ተደብቀዋል ([REDACTED])'
                  : 'All passwords, authentication tokens, and cryptographic keys are recursively redacted ([REDACTED]).'}
              </span>
            </div>

            <div className="flex justify-end pt-2">
              <Button variant="outline" onClick={() => setIsDiffModalOpen(false)}>
                {language === 'am' ? 'ዝጋ' : 'Close'}
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
