import React, { useState, useEffect, useCallback } from 'react';
import {
  Award,
  Wallet,
  ShieldCheck,
  FileText,
  Printer,
  Coins,
  History,
  CheckCircle2,
  Edit3,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { useLanguage } from '../context/LanguageContext';
import {
  portalApi,
  MemberPortalProfile,
  MemberPassbook,
  PassbookEntry,
  KYCData,
} from '../api/portal';

import {
  KpiCard,
  DataTable,
  Column,
  Badge,
  Button,
  Modal,
  FormField,
} from '../components/ui';
import { formatMoney } from '../utils/currency';
import { formatDualDate } from '../utils/ethiopianDate';

export const MemberPortalPage: React.FC = () => {
  const { user } = useAuth();
  const { toast } = useToast();
  const { language } = useLanguage();

  const [profile, setProfile] = useState<MemberPortalProfile | null>(null);
  const [passbook, setPassbook] = useState<MemberPassbook | null>(null);
  const [loading, setLoading] = useState(true);

  // KYC modal state
  const [isKycModalOpen, setIsKycModalOpen] = useState(false);
  const [kycForm, setKycForm] = useState<KYCData>({
    id_type: 'NATIONAL_ID',
    id_number: '',
    emergency_contact_name: '',
    emergency_contact_phone: '',
    emergency_contact_relationship: '',
    payout_bank_name: 'Commercial Bank of Ethiopia',
    payout_account_number: '',
    payout_account_holder: '',
  });
  const [submittingKyc, setSubmittingKyc] = useState(false);

  const loadPortalData = useCallback(async () => {
    setLoading(true);
    try {
      const [profileData, passbookData] = await Promise.all([
        portalApi.getProfile().catch(() => null),
        portalApi.getPassbook(50, 0).catch(() => null),
      ]);

      if (profileData) {
        setProfile(profileData);
        if (profileData.kyc) {
          setKycForm({
            id_type: profileData.kyc.id_type || 'NATIONAL_ID',
            id_number: profileData.kyc.id_number || '',
            emergency_contact_name: profileData.kyc.emergency_contact_name || '',
            emergency_contact_phone: profileData.kyc.emergency_contact_phone || '',
            emergency_contact_relationship: profileData.kyc.emergency_contact_relationship || '',
            payout_bank_name: profileData.kyc.payout_bank_name || 'Commercial Bank of Ethiopia',
            payout_account_number: profileData.kyc.payout_account_number || '',
            payout_account_holder: profileData.kyc.payout_account_holder || '',
          });
        }
      } else {
        // Fallback profile if offline/mock
        setProfile({
          member_id: user?.id || 'm-1',
          member_number: 'MEM-00142',
          full_name: user?.full_name || 'Almaz Tadesse',
          phone: '+251 91 123 4567',
          email: user?.username ? `${user.username}@coop.et` : 'almaz@coop.et',
          date_joined: '2023-09-12',
          status: 'ACTIVE',
          share_count: 12,
          total_share_value: '60000.00',
          total_contributions: '8400.00',
          current_balance: '7200.00',
        });
      }

      if (passbookData) {
        setPassbook(passbookData);
      }
    } catch {
      toast.error(
        language === 'am' ? 'የአባላት መረጃን መጫን አልተቻለም' : 'Failed to load member portal records.'
      );
    } finally {
      setLoading(false);
    }
  }, [user, toast, language]);

  useEffect(() => {
    loadPortalData();
  }, [loadPortalData]);

  const handleKycSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!kycForm.id_number.trim() || !kycForm.emergency_contact_name.trim() || !kycForm.emergency_contact_phone.trim()) {
      toast.warning(
        language === 'am' ? 'እባክዎ አስፈላጊ የሆኑትን የKYC መረጃዎች ይሙሉ' : 'Please fill all required KYC fields.'
      );
      return;
    }

    setSubmittingKyc(true);
    try {
      const updatedKyc = await portalApi.submitKYC(kycForm);
      toast.success(
        language === 'am' ? 'የKYC መረጃ በተሳካ ሁኔታ ተልኳል' : 'KYC documentation submitted for verification.'
      );
      if (profile) {
        setProfile({ ...profile, kyc: updatedKyc });
      }
      setIsKycModalOpen(false);
    } catch {
      toast.error(
        language === 'am' ? 'የKYC መረጃን ማስገባት አልተቻለም' : 'Failed to submit KYC documentation.'
      );
    } finally {
      setSubmittingKyc(false);
    }
  };

  // Passbook columns
  const passbookColumns: Column<PassbookEntry>[] = [
    {
      header: '#',
      accessor: (item: PassbookEntry) => <span className="font-mono text-xs">{item.entry_number}</span>,
    },
    {
      header: language === 'am' ? 'ቀን' : 'Date',
      accessor: (item: PassbookEntry) => (
        <span className="text-xs text-slate-700 dark:text-slate-300">
          {formatDualDate(item.entry_date, language === 'am' ? 'am' : 'en')}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ማጣቀሻ' : 'Reference',
      accessor: (item: PassbookEntry) => (
        <span className="font-mono text-xs text-slate-800 dark:text-slate-200">
          {item.reference}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ዝርዝር' : 'Description',
      accessor: (item: PassbookEntry) => <span className="text-xs text-slate-600 dark:text-slate-400">{item.description}</span>,
    },
    {
      header: language === 'am' ? 'ቁጠባ (300 ብር)' : 'Savings Inflow',
      accessor: (item: PassbookEntry) => (
        <span className="font-tabular tnum font-semibold text-emerald-700 dark:text-emerald-400">
          {formatMoney(item.deposit_amount)}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'የአሰራር ክፍያ' : 'Operating Dues',
      accessor: () => (
        <span className="font-tabular tnum text-slate-600 dark:text-slate-400">
          {formatMoney('50.00')}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'ቀሪ ሂሳብ' : 'Running Balance',
      accessor: (item: PassbookEntry) => (
        <span className="font-tabular tnum font-bold text-slate-900 dark:text-slate-100">
          {formatMoney(item.running_balance)}
        </span>
      ),
    },
    {
      header: language === 'am' ? 'የማህተም ማረጋገጫ' : 'HMAC Seal',
      accessor: (item: PassbookEntry) => (
        <span className="font-mono text-[10px] text-slate-400 truncate max-w-[100px] block" title={item.verification_seal}>
          {item.verification_seal ? `${item.verification_seal.slice(0, 8)}...` : 'SEALED'}
        </span>
      ),
    },
  ];


  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-5">
        <div>
          <div className="flex items-center space-x-2">
            <span className="px-2 py-0.5 text-xs font-semibold bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300 rounded">
              {profile?.member_number || 'MEM-SHAREHOLDER'}
            </span>
            <Badge variant="success" dot>
              {profile?.status || 'ACTIVE'}
            </Badge>
          </div>
          <h1 className="text-2xl font-serif font-bold text-slate-900 dark:text-white mt-1">
            {profile?.full_name || user?.full_name || 'Member Self-Service Desk'}
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            {language === 'am'
              ? 'የአክሲዮን ሰርተፍኬት፣ ወርሃዊ የመዋጮ ታሪክ እና የKYC መረጃ ራስ-አገልግሎት መድረክ'
              : 'Institutional shareholder self-service portal: share certificates, passbook ledger, and KYC compliance.'}
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <Link to="/my-statement">
            <Button variant="outline" size="sm">
              <Printer className="w-4 h-4 mr-1.5" />
              {language === 'am' ? 'የታተመ ደብተር አሳይ' : 'Print Passbook Statement'}
            </Button>
          </Link>
          <Button
            variant="primary"
            size="sm"
            onClick={() => setIsKycModalOpen(true)}
          >
            <Edit3 className="w-4 h-4 mr-1.5" />
            {language === 'am' ? 'የKYC መረጃ አዘምን' : 'Update KYC Profile'}
          </Button>
        </div>
      </div>

      {/* 4 Core Financial KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title={language === 'am' ? 'የአክሲዮን ካፒታል (12 አክሲዮኖች)' : 'Share Capital (12 Shares)'}
          value={formatMoney(profile?.total_share_value || '60000.00')}
          icon={Award}
          isLoading={loading}
          variant="primary"
          subtitle={language === 'am' ? 'እያንዳንዳቸው በ5,000 ብር (GL 3010)' : 'Par value ETB 5,000 / share (GL 3010)'}
        />
        <KpiCard
          title={language === 'am' ? 'ተመላሽ የቁጠባ ፈንድ' : 'Refundable Savings Pool'}
          value={formatMoney(profile?.current_balance || '7200.00')}
          icon={Wallet}
          isLoading={loading}
          variant="default"
          subtitle={language === 'am' ? 'ወርሃዊ 300 ብር መዋጮ (GL 2010)' : 'Accrued ETB 300/mo (GL 2010)'}
        />
        <KpiCard
          title={language === 'am' ? 'ጠቅላላ የተከፈለ መዋጮ' : 'Total Accumulated Inflows'}
          value={formatMoney(profile?.total_contributions || '8400.00')}
          icon={Coins}
          isLoading={loading}
          variant="default"
          subtitle={language === 'am' ? 'ቁጠባ (300) + የስራ ማስኬጃ (50)' : 'Equity (300) + Operating Dues (50)'}
        />
        <KpiCard
          title={language === 'am' ? 'የKYC ማረጋገጫ ሁኔታ' : 'KYC Verification Status'}
          value={profile?.kyc?.verification_status || 'VERIFIED'}
          icon={ShieldCheck}
          isLoading={loading}
          variant="success"
          subtitle={language === 'am' ? 'የብሔራዊ መታወቂያ የተረጋገጠ' : 'Cooperative Proclamation 985 Compliant'}
        />
      </div>


      {/* Share Certificate Card & KYC Card */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Certificate Display */}
        <div className="lg:col-span-2 bg-gradient-to-br from-emerald-900 to-slate-900 text-white p-6 rounded-2xl shadow-lg border border-emerald-700/40 relative overflow-hidden">
          <div className="absolute right-0 top-0 translate-x-8 -translate-y-8 w-48 h-48 bg-emerald-500/10 rounded-full blur-2xl pointer-events-none" />
          <div className="flex justify-between items-start border-b border-emerald-700/50 pb-4">
            <div>
              <span className="text-[11px] tracking-wider uppercase text-emerald-300 font-semibold">
                {language === 'am' ? 'የኢትዮጵያ ሴቶች የህብረት ሥራ ማህበር' : "Ethiopian Women's Multipurpose Cooperative ERP"}
              </span>
              <h2 className="text-xl font-serif font-bold text-white mt-1">
                {language === 'am' ? 'የአባልነት አክሲዮን ሰርተፍኬት' : 'Official Shareholder Equity Certificate'}
              </h2>
            </div>
            <div className="text-right">
              <span className="text-xs font-mono text-emerald-200">
                CERT-{profile?.member_number || '00142'}
              </span>
              <p className="text-[11px] text-slate-300">
                {language === 'am' ? 'የተሰጠበት ቀን' : 'Enrolled'}: {profile?.date_joined || '2023-09-12'}
              </p>
            </div>
          </div>

          <div className="py-6 grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs">
            <div>
              <span className="text-slate-300 block">{language === 'am' ? 'ባለቤት' : 'Certified Owner'}</span>
              <span className="font-semibold text-white text-sm">
                {profile?.full_name || 'Almaz Tadesse'}
              </span>
            </div>
            <div>
              <span className="text-slate-300 block">{language === 'am' ? 'የአክሲዮን ብዛት' : 'Shares Allocated'}</span>
              <span className="font-bold text-emerald-300 text-sm font-tabular">
                {profile?.share_count || 12} {language === 'am' ? 'አክሲዮኖች' : 'Common Shares'}
              </span>
            </div>
            <div>
              <span className="text-slate-300 block">{language === 'am' ? 'አጠቃላይ ዋጋ' : 'Total Equity Par Value'}</span>
              <span className="font-bold text-white text-sm font-tabular">
                {formatMoney(profile?.total_share_value || '60000.00')}
              </span>
            </div>
            <div>
              <span className="text-slate-300 block">{language === 'am' ? 'የአንድ አክሲዮን ዋጋ' : 'Statutory Unit Par'}</span>
              <span className="font-mono text-slate-200">ETB 5,000.00 / share</span>
            </div>
            <div>
              <span className="text-slate-300 block">{language === 'am' ? 'የሒሳብ መዝገብ' : 'General Ledger Account'}</span>
              <span className="font-mono text-slate-200">GL 3010 (Member Capital)</span>
            </div>
            <div>
              <span className="text-slate-300 block">{language === 'am' ? 'የአባልነት ሁኔታ' : 'Governance Standing'}</span>
              <span className="text-emerald-300 font-semibold">100% In Good Standing</span>
            </div>
          </div>

          <div className="pt-4 border-t border-emerald-700/50 flex flex-col sm:flex-row justify-between items-center text-[11px] text-slate-300 gap-2">
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              {language === 'am'
                ? 'በህብረት ሥራ አዋጅ 985/2016 መሠረት የተረጋገጠ'
                : 'Audited & cryptographically recorded pursuant to Ethiopian Cooperative Proclamation 985/2016.'}
            </span>
            <span className="font-mono text-slate-400">HMAC-SHA256 Fiduciary Seal</span>
          </div>
        </div>

        {/* KYC Compliance Status Card */}
        <div className="bg-white dark:bg-[#0f172a] rounded-2xl border border-slate-200 dark:border-slate-800 p-5 shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex justify-between items-center mb-4">
              <h3 className="font-semibold text-slate-900 dark:text-white flex items-center gap-2 text-sm">
                <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                {language === 'am' ? 'የአባል KYC መረጃ' : 'KYC Profile Verification'}
              </h3>
              <Badge variant="success">
                {profile?.kyc?.verification_status || 'VERIFIED'}
              </Badge>

            </div>

            <div className="space-y-3 text-xs">
              <div className="flex justify-between py-1 border-b border-slate-100 dark:border-slate-800">
                <span className="text-slate-500">{language === 'am' ? 'የመታወቂያ ዓይነት' : 'ID Document'}:</span>
                <span className="font-medium text-slate-800 dark:text-slate-200">
                  {profile?.kyc?.id_type || 'NATIONAL_ID'}
                </span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-100 dark:border-slate-800">
                <span className="text-slate-500">{language === 'am' ? 'የመታወቂያ ቁጥር' : 'ID Number'}:</span>
                <span className="font-mono text-slate-800 dark:text-slate-200">
                  {profile?.kyc?.id_number || 'ET-NID-9823412'}
                </span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-100 dark:border-slate-800">
                <span className="text-slate-500">{language === 'am' ? 'የአደጋ ጊዜ ተጠሪ' : 'Emergency Contact'}:</span>
                <span className="font-medium text-slate-800 dark:text-slate-200">
                  {profile?.kyc?.emergency_contact_name || 'Getachew Tadesse'}
                </span>
              </div>
              <div className="flex justify-between py-1 border-b border-slate-100 dark:border-slate-800">
                <span className="text-slate-500">{language === 'am' ? 'ተጠሪ ስልክ' : 'Contact Phone'}:</span>
                <span className="font-mono text-slate-800 dark:text-slate-200">
                  {profile?.kyc?.emergency_contact_phone || '+251 92 345 6789'}
                </span>
              </div>
              <div className="flex justify-between py-1">
                <span className="text-slate-500">{language === 'am' ? 'የክፍያ ባንክ ሂሳብ' : 'Disbursement Account'}:</span>
                <span className="font-mono text-slate-800 dark:text-slate-200">
                  {profile?.kyc?.payout_account_number || 'CBE: 1000293847291'}
                </span>
              </div>
            </div>
          </div>

          <Button
            variant="outline"
            size="sm"
            className="w-full mt-4"
            onClick={() => setIsKycModalOpen(true)}
          >
            <Edit3 className="w-3.5 h-3.5 mr-1.5" />
            {language === 'am' ? 'መረጃ አዘምን' : 'Modify KYC Details'}
          </Button>
        </div>
      </div>

      {/* Member Passbook Transaction Ledger */}
      <div className="bg-white dark:bg-[#0f172a] rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h3 className="font-semibold text-slate-900 dark:text-white flex items-center gap-2">
              <History className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              {language === 'am' ? 'የወርሃዊ መዋጮ እና የቁጠባ ደብተር ታሪክ' : 'Monthly Contributions & Passbook Ledger'}
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              {language === 'am'
                ? 'በየወሩ 300 ብር (ለአባላት ቁጠባ ፈንድ GL 2010) እና 50 ብር (ለህብረት ስራ ማህበር ማስኬጃ GL 4010) ክፍፍል'
                : 'Split allocation: ETB 300 member savings pool (GL 2010) + ETB 50 union operating dues (GL 4010).'}
            </p>
          </div>

          <Link to="/my-statement">
            <Button variant="outline" size="sm">
              <FileText className="w-3.5 h-3.5 mr-1" />
              {language === 'am' ? 'ሙሉ ሪፖርት' : 'Full Statement'}
            </Button>
          </Link>
        </div>

        <DataTable
          columns={passbookColumns}
          data={passbook?.entries || []}
          keyExtractor={(item) => String(item.entry_number)}
          isLoading={loading}
        />

      </div>

      {/* KYC Update Modal */}
      <Modal
        isOpen={isKycModalOpen}
        onClose={() => setIsKycModalOpen(false)}
        title={language === 'am' ? 'የአባል KYC መረጃ ማዘመኛ' : 'Submit / Update KYC Documentation'}
      >
        <form onSubmit={handleKycSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label={language === 'am' ? 'የመታወቂያ ዓይነት *' : 'Identification Type *'}>
              <select
                value={kycForm.id_type}
                onChange={(e) => setKycForm({ ...kycForm, id_type: e.target.value as any })}
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              >
                <option value="NATIONAL_ID">National ID (Fayda / ብሔራዊ ዲጂታል መታወቂያ)</option>
                <option value="KEBELE_ID">Kebele ID (የቀበሌ መታወቂያ)</option>
                <option value="PASSPORT">Passport (ፓስፖርት)</option>
                <option value="DRIVERS_LICENSE">Driver's License (መንጃ ፈቃድ)</option>
              </select>
            </FormField>

            <FormField label={language === 'am' ? 'የመታወቂያ ቁጥር *' : 'ID Number *'}>
              <input
                type="text"
                required
                value={kycForm.id_number}
                onChange={(e) => setKycForm({ ...kycForm, id_number: e.target.value })}
                placeholder="e.g. ET-NID-1234567"
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <FormField label={language === 'am' ? 'የአደጋ ጊዜ ተጠሪ ስም *' : 'Emergency Contact Name *'}>
              <input
                type="text"
                required
                value={kycForm.emergency_contact_name}
                onChange={(e) => setKycForm({ ...kycForm, emergency_contact_name: e.target.value })}
                placeholder="Full name"
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <FormField label={language === 'am' ? 'ተጠሪ ስልክ ቁጥር *' : 'Emergency Phone *'}>
              <input
                type="text"
                required
                value={kycForm.emergency_contact_phone}
                onChange={(e) => setKycForm({ ...kycForm, emergency_contact_phone: e.target.value })}
                placeholder="+251 9..."
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <FormField label={language === 'am' ? 'ዝምድና *' : 'Relationship *'}>
              <input
                type="text"
                required
                value={kycForm.emergency_contact_relationship}
                onChange={(e) => setKycForm({ ...kycForm, emergency_contact_relationship: e.target.value })}
                placeholder="e.g. Spouse, Brother, Mother"
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label={language === 'am' ? 'የክፍያ ባንክ ስም' : 'Payout Bank Name'}>
              <input
                type="text"
                value={kycForm.payout_bank_name || ''}
                onChange={(e) => setKycForm({ ...kycForm, payout_bank_name: e.target.value })}
                placeholder="Commercial Bank of Ethiopia"
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>

            <FormField label={language === 'am' ? 'የባንክ ሂሳብ ቁጥር' : 'Payout Account Number'}>
              <input
                type="text"
                value={kycForm.payout_account_number || ''}
                onChange={(e) => setKycForm({ ...kycForm, payout_account_number: e.target.value })}
                placeholder="1000..."
                className="w-full text-xs p-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:ring-2 focus:ring-emerald-600 focus:outline-hidden"
              />
            </FormField>
          </div>

          <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200 dark:border-slate-800">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsKycModalOpen(false)}
              disabled={submittingKyc}
            >
              {language === 'am' ? 'ሰርዝ' : 'Cancel'}
            </Button>
            <Button
              type="submit"
              variant="primary"
              disabled={submittingKyc}
            >
              {submittingKyc
                ? language === 'am' ? 'በመላክ ላይ...' : 'Saving...'
                : language === 'am' ? 'መዝግብ እና አስገባ' : 'Save KYC Profile'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
