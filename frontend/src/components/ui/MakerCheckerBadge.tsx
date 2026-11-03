import React from 'react';
import { useAuth } from '../../context/AuthContext';
import { cn } from '../../utils/cn';
import { ShieldAlert, ShieldCheck } from 'lucide-react';

export interface MakerCheckerBadgeProps {
  createdBy: string;
  className?: string;
}

export const MakerCheckerBadge: React.FC<MakerCheckerBadgeProps> = ({
  createdBy,
  className,
}) => {
  const { user } = useAuth();
  const isCreator = user?.id === createdBy;

  if (isCreator) {
    return (
      <span
        className={cn(
          'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium bg-amber-50 text-amber-800 border border-amber-200',
          className
        )}
        title="Segregation of Duties: Creator cannot approve their own record"
      >
        <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
        Maker (Self-Approval Prohibited)
      </span>
    );
  }

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium bg-emerald-50 text-emerald-800 border border-emerald-200',
        className
      )}
      title="Segregation of Duties: Non-creator authorized for approval"
    >
      <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
      Independent Reviewer
    </span>
  );
};
