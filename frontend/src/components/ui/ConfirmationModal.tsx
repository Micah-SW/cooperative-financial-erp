import React from 'react';
import { Modal } from './Modal';
import { Button } from './Button';
import { AlertTriangle, AlertCircle, HelpCircle, LucideIcon } from 'lucide-react';
import { cn } from '../../utils/cn';

export interface ConfirmationModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void | Promise<void>;
  title: string;
  message?: React.ReactNode;
  confirmText?: string;
  confirmLabel?: string;
  cancelText?: string;
  cancelLabel?: string;
  variant?: 'danger' | 'warning' | 'primary';
  isLoading?: boolean;
  icon?: LucideIcon;
  children?: React.ReactNode;
}

export const ConfirmationModal: React.FC<ConfirmationModalProps> = ({
  isOpen,
  onClose,
  onConfirm,
  title,
  message,
  confirmText: propConfirmText,
  confirmLabel,
  cancelText: propCancelText,
  cancelLabel,
  variant = 'primary',
  isLoading = false,
  icon,
  children,
}) => {
  const confirmText = confirmLabel || propConfirmText || 'Confirm';
  const cancelText = cancelLabel || propCancelText || 'Cancel';
  const DefaultIcon =
    variant === 'danger'
      ? AlertTriangle
      : variant === 'warning'
      ? AlertCircle
      : HelpCircle;

  const IconComponent = icon || DefaultIcon;

  const iconStyles = {
    danger:
      'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800',
    warning:
      'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800',
    primary:
      'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-200 dark:border-emerald-800',
  };

  const buttonVariant =
    variant === 'danger'
      ? 'danger'
      : variant === 'warning'
      ? 'primary'
      : 'primary';

  return (
    <Modal
      isOpen={isOpen}
      onClose={isLoading ? () => {} : onClose}
      title={title}
      maxWidth="md"
      role="alertdialog"
      footer={
        <div className="flex items-center justify-end gap-3 w-full sm:w-auto">
          <Button
            variant="outline"
            size="sm"
            onClick={onClose}
            disabled={isLoading}
          >
            {cancelText}
          </Button>
          <Button
            variant={buttonVariant}
            size="sm"
            onClick={onConfirm}
            isLoading={isLoading}
          >
            {confirmText}
          </Button>
        </div>
      }
    >
      <div className="flex items-start gap-4">
        <div
          className={cn(
            'p-3 rounded-full border shrink-0',
            iconStyles[variant]
          )}
          aria-hidden="true"
        >
          <IconComponent className="h-6 w-6" />
        </div>
        <div className="text-sm text-slate-600 dark:text-slate-300 pt-1 leading-relaxed">
          {children || message}
        </div>
      </div>
    </Modal>
  );
};
