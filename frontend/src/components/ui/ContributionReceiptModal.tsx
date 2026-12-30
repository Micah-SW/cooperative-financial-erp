import React from 'react';
import { ContributionResponse } from '../../types';
import { Modal } from './Modal';
import { Button } from './Button';
import { Printer } from 'lucide-react';
import { formatMoney } from '../../utils/currency';
import { formatDualDate } from '../../utils/ethiopianDate';

export interface ContributionReceiptModalProps {
  isOpen: boolean;
  onClose: () => void;
  contribution: ContributionResponse | null;
}

export const ContributionReceiptModal: React.FC<ContributionReceiptModalProps> = ({
  isOpen,
  onClose,
  contribution,
}) => {
  if (!contribution) return null;

  const final = contribution.status === 'VERIFIED' && contribution.journal_entry_id && contribution.receipt_number;
  const label = final ? 'Verified contribution receipt' : ['DISPUTED','REVERSED'].includes(contribution.status) ? 'Cancelled · Reversed' : 'Provisional · Not a receipt';
  const handlePrint = () => {
    window.print();
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={label}
      maxWidth="2xl"
      footer={
        <div className="flex items-center gap-3 print:hidden">
          <Button variant="outline" onClick={onClose}>
            Close
          </Button>
          <Button variant="primary" onClick={handlePrint} className="gap-2">
            <Printer className="h-4 w-4" />
            {final ? 'Print receipt' : 'Print status'}
          </Button>
        </div>
      }
    >
      <div className="p-4 bg-white text-gray-900 print:p-0">
        {/* Receipt Header */}
        <div className="text-center border-b-2 border-emerald-800 pb-4 mb-4">
          <h2 className="text-xl font-bold tracking-tight text-emerald-900">
            የኢትዮጵያ ሴቶች ሁለገብ የህብረት ሥራ ማህበር
          </h2>
          <h3 className="text-sm font-semibold tracking-wide text-gray-700 uppercase mt-0.5">
            Ethiopian Women's Multipurpose Cooperative ERP
          </h3>
          <p className="text-xs text-gray-500 mt-1">
            {label}
          </p>
        </div>

        {/* Receipt Metadata */}
        <div className="grid grid-cols-2 gap-4 text-xs mb-6 bg-gray-50 p-3 rounded-lg border border-gray-100 print:bg-transparent">
          <div>
            <span className="font-semibold text-gray-500 block">Receipt Number:</span>
            <span className="font-mono font-bold text-gray-900 text-sm break-all">
              {contribution.receipt_number || 'Not issued'}
            </span>
          </div>
          <div className="text-right">
            <span className="font-semibold text-gray-500 block">Date of Deposit:</span>
            <span className="font-medium text-gray-900">
              {formatDualDate(contribution.contribution_date)}
            </span>
          </div>
          <div>
            <span className="font-semibold text-gray-500 block">Member Name:</span>
            <span className="font-bold text-gray-900">
              {contribution.member_name || '—'}
            </span>
            <span className="text-gray-500 ml-1">({contribution.member_number || 'N/A'})</span>
          </div>
          <div className="text-right">
            <span className="font-semibold text-gray-500 block">Bank Reference:</span>
            <span className="font-mono text-gray-900">{contribution.bank_reference}</span>
          </div>
        </div>

        {/* Breakdown Table */}
        <table className="w-full text-xs text-left mb-6 border border-gray-200">
          <thead className="bg-emerald-50 text-emerald-950 font-semibold border-b border-gray-200">
            <tr>
              <th className="px-3 py-2">GL Account Code</th>
              <th className="px-3 py-2">Allocation Fund Description</th>
              <th className="px-3 py-2 text-right">Amount (ETB)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            <tr>
              <td className="px-3 py-2.5 font-mono text-gray-500">2010</td>
              <td className="px-3 py-2.5 font-medium text-gray-800">
                Member Refundable Savings (ተመላሽ ቁጠባ)
              </td>
              <td className="px-3 py-2.5 text-right font-mono font-semibold text-gray-900">
                {formatMoney(contribution.member_amount)}
              </td>
            </tr>
            <tr>
              <td className="px-3 py-2.5 font-mono text-gray-500">4010</td>
              <td className="px-3 py-2.5 font-medium text-gray-800">
                Cooperative Operating Fund Contribution (የአሰራር አስተዋጽኦ)
              </td>
              <td className="px-3 py-2.5 text-right font-mono font-semibold text-gray-900">
                {formatMoney(contribution.operating_amount)}
              </td>
            </tr>
          </tbody>
          <tfoot className="bg-gray-50 font-bold border-t-2 border-gray-200 text-gray-900">
            <tr>
              <td colSpan={2} className="px-3 py-2 text-right uppercase tracking-wider">
                Total Amount Received:
              </td>
              <td className="px-3 py-2 text-right font-mono text-emerald-700 text-sm">
                {formatMoney(contribution.total_amount)}
              </td>
            </tr>
          </tfoot>
        </table>

        {/* Verification & Sign-off Stamp */}
        <div className="pt-4 border-t border-dashed border-gray-200 flex items-center justify-between text-xs text-gray-600">
          <div>
            <p className="font-semibold text-emerald-800 uppercase">
              Status: {contribution.status}
            </p>
            {contribution.verified_at && (
              <p className="text-[11px] text-gray-400">
                Verified: {new Date(contribution.verified_at).toLocaleDateString()}
              </p>
            )}
          </div>
          <div className="text-right">
            <div className="w-36 border-b border-gray-400 mb-1"></div>
            <p className="text-[10px] text-gray-500">Authorized Officer Signature</p>
          </div>
        </div>
      </div>
    </Modal>
  );
};
