import React, { useEffect, useState, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { fundsApi } from '../api';
import { FundResponse } from '../types';
import { useLanguage } from '../context/LanguageContext';
import {
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  Badge,
  KpiCard,
  LoadingSpinner,
  Alert,
} from '../components/ui';
import { ArrowLeft, PiggyBank, ShieldCheck, Landmark, Calendar, FileText } from 'lucide-react';
import { getErrorMessage } from '../api/client';
import { formatMoney } from '../utils/currency';
import { formatDualDate } from '../utils/ethiopianDate';

export const FundDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { language } = useLanguage();

  const [fund, setFund] = useState<FundResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadFund = useCallback(async () => {
    if (!id) return;
    setIsLoading(true);
    setError(null);
    try {
      const res = await fundsApi.getFund(id);
      setFund(res);
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadFund();
  }, [loadFund]);

  if (isLoading) {
    return <LoadingSpinner size="lg" text={language === 'am' ? 'የተከለለ ፈንድ መረጃ በመጫን ላይ...' : 'Loading fund ledger...'} />;
  }

  if (error || !fund) {
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => navigate('/funds')} className="gap-2">
          <ArrowLeft className="h-4 w-4" /> {language === 'am' ? 'ወደ ፈንዶች ተመለስ' : 'Back to Funds'}
        </Button>
        <Alert variant="error">{error || (language === 'am' ? 'ፈንዱ አልተገኘም' : 'Fund not found.')}</Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-5">
        <div className="flex items-center gap-3">
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate('/funds')}
            className="gap-1.5"
          >
            <ArrowLeft className="h-4 w-4" /> {language === 'am' ? 'ተመለስ' : 'Back'}
          </Button>
          <div>
            <div className="flex items-center gap-3">
              <h1 className="text-2xl font-serif font-bold tracking-tight text-slate-900 dark:text-white">
                {fund.name}
              </h1>
              <Badge status={fund.is_active ? 'ACTIVE' : 'LOCKED'} />
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              {language === 'am' ? 'መለያ' : 'Category'}: <span className="font-mono font-medium text-slate-700 dark:text-slate-300">{fund.fund_type}</span> • {language === 'am' ? 'በህግ የተከለለ ማህበር ፈንድ' : 'Ring-Fenced Statutory Cooperative Fund'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate('/funds')}
            className="text-xs"
          >
            <Landmark className="h-3.5 w-3.5 mr-1.5" />
            {language === 'am' ? 'የፈንድ ዝውውሮች' : 'Inter-Fund Transfers'}
          </Button>
        </div>
      </div>

      {/* Institutional KPI Strip */}
      <div className="metrics grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title={language === 'am' ? 'የተረጋገጠ የሂሳብ ሚዛን' : 'Verified GL Balance'}
          value={formatMoney(fund.current_balance)}
          icon={PiggyBank}
          variant="primary"
          subtitle={language === 'am' ? 'አጠቃላይ የፈንድ ሀብት' : 'Ring-fenced statutory capital'}
        />
        <KpiCard
          title={language === 'am' ? 'የፈንድ ምድብ' : 'Fund Classification'}
          value={fund.fund_type}
          icon={Landmark}
          variant="default"
          subtitle={language === 'am' ? 'የተለየ የፈንድ ዓይነት' : 'Dedicated ledger segregation'}
        />
        <KpiCard
          title={language === 'am' ? 'የአሰራር ሁኔታ' : 'Operational Status'}
          value={fund.is_active ? (language === 'am' ? 'ንቁ / አገልግሎት ላይ' : 'ACTIVE') : (language === 'am' ? 'የታገደ' : 'SUSPENDED')}
          icon={ShieldCheck}
          variant={fund.is_active ? 'success' : 'warning'}
          subtitle={language === 'am' ? 'ግብይቶችን ይቀበላል' : 'Accepts general ledger postings'}
        />
        <KpiCard
          title={language === 'am' ? 'የተመዘገበበት ቀን' : 'Establishment Date'}
          value={formatDualDate(fund.created_at, language === 'am' ? 'am' : 'en')}
          icon={Calendar}
          variant="default"
          subtitle={language === 'am' ? 'የመመስረቻ መዝገብ' : 'Statutory audit charter'}
        />
      </div>

      {/* Statutory Mandate Callout */}
      <div className="p-4 bg-emerald-50/70 dark:bg-emerald-950/20 border border-emerald-200/80 dark:border-emerald-800/60 rounded-xl flex items-start gap-3 text-xs text-emerald-950 dark:text-emerald-200">
        <ShieldCheck className="h-5 w-5 text-emerald-700 dark:text-emerald-400 shrink-0 mt-0.5" />
        <div className="space-y-0.5">
          <p className="font-bold text-sm text-emerald-900 dark:text-emerald-300">
            {language === 'am'
              ? 'በአዋጅ ቁጥር 985/2016 የተረጋገጠ የህብረት ሥራ ፈንድ ጥበቃ'
              : 'Statutory Ring-Fencing Mandate (Cooperative Proclamation 985/2016)'}
          </p>
          <p className="leading-relaxed opacity-90">
            {language === 'am'
              ? 'ይህ ፈንድ በህብረት ሥራ ማህበራት አዋጅ መሰረት የተከለለ ሲሆን ከዋናው የስራ ማስኬጃ ወይም የትርፍ ክፍፍል ጋር ሊቀላቀል አይችልም። ማንኛውም የገንዘብ ዝውውር በቦርድ ውሳኔ ብቻ ይፈጸማል።'
              : 'This dedicated fund is strictly ring-fenced under Ethiopian Cooperative Law. Capital in this account cannot be commingled with operating cash or liquidated for member dividends without audited board resolution.'}
          </p>
        </div>
      </div>

      {/* Fund Details and Ledger Profile */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card className="bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base text-slate-900 dark:text-white">
              <FileText className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              {language === 'am' ? 'የፈንዱ ህጋዊ ዓላማ እና ገለጻ' : 'Designated Statutory Purpose'}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
            <p className="text-sm bg-slate-50 dark:bg-slate-800/50 p-4 rounded-lg border border-slate-200 dark:border-slate-700/60 font-sans">
              {fund.description || (language === 'am' ? 'ምንም ተጨማሪ ማብራሪያ አልተሰጠም።' : 'No designated purpose narrative recorded.')}
            </p>
            <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
              <span>{language === 'am' ? 'የመዝገብ መለያ (UUID)' : 'System Identifier'}</span>
              <span className="font-mono text-[11px] text-slate-700 dark:text-slate-300">{fund.id}</span>
            </div>
          </CardContent>
        </Card>

        <Card className="bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base text-slate-900 dark:text-white">
              <Landmark className="h-4 w-4 text-amber-600 dark:text-amber-400" />
              {language === 'am' ? 'የኦዲት እና ቁጥጥር መረጃ' : 'Audit & Governance Controls'}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex justify-between items-center py-2 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500 dark:text-slate-400">{language === 'am' ? 'የፈንድ ሁኔታ' : 'Fund Status'}</span>
              <Badge status={fund.is_active ? 'ACTIVE' : 'LOCKED'} />
            </div>
            <div className="flex justify-between items-center py-2 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500 dark:text-slate-400">{language === 'am' ? 'የፈንድ ምድብ' : 'Category'}</span>
              <span className="font-semibold text-slate-900 dark:text-white font-mono">{fund.fund_type}</span>
            </div>
            <div className="flex justify-between items-center py-2 border-b border-slate-100 dark:border-slate-800">
              <span className="text-slate-500 dark:text-slate-400">{language === 'am' ? 'የመመዝገቢያ ቀን (ድርብ የቀን መቁጠሪያ)' : 'Creation Date'}</span>
              <span className="font-mono text-slate-800 dark:text-slate-200">
                {formatDualDate(fund.created_at, language === 'am' ? 'am' : 'en')}
              </span>
            </div>
            <div className="flex justify-between items-center py-2">
              <span className="text-slate-500 dark:text-slate-400">{language === 'am' ? 'የሂሳብ መዝገብ አይነት' : 'Ledger Integrity'}</span>
              <span className="font-semibold text-emerald-700 dark:text-emerald-400 flex items-center gap-1">
                <ShieldCheck className="h-3.5 w-3.5" /> {language === 'am' ? 'በድርብ ሂሳብ መዝገብ የተረጋገጠ' : 'Double-Entry Verified'}
              </span>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
