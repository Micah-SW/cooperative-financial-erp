import React, { useId } from 'react';
import { cn } from '../../utils/cn';

export interface FormFieldProps {
  id?: string;
  htmlFor?: string;
  label?: string;
  required?: boolean;
  error?: string;
  helperText?: string;
  className?: string;
  children: React.ReactNode;
}

export const FormField: React.FC<FormFieldProps> = ({
  id,
  htmlFor,
  label,
  required,
  error,
  helperText,
  className,
  children,
}) => {
  const generatedId = useId();
  const fieldId = (React.isValidElement<{id?: string}>(children) && children.props.id) || id || htmlFor || generatedId;
  const errorId = error ? `${fieldId}-error` : undefined;
  const helperId = helperText ? `${fieldId}-helper` : undefined;

  const describedBy = [errorId, helperId].filter(Boolean).join(' ') || undefined;

  // Enhance single React input element with accessibility props if applicable
  const enhancedChildren = React.isValidElement(children)
    ? React.cloneElement(children as React.ReactElement<any>, {
        id: (children as React.ReactElement<any>).props.id || fieldId,
        'aria-invalid':
          (children as React.ReactElement<any>).props['aria-invalid'] ?? (error ? 'true' : undefined),
        'aria-describedby':
          (children as React.ReactElement<any>).props['aria-describedby'] || describedBy,
      })
    : children;

  return (
    <div className={cn('space-y-1.5', className)}>
      {label && (
        <label
          htmlFor={fieldId}
          className="block text-sm font-medium text-slate-700 dark:text-slate-300"
        >
          {label}
          {required && (
            <span className="text-rose-500 dark:text-rose-400 ml-1" aria-hidden="true">
              *
            </span>
          )}
        </label>
      )}
      {enhancedChildren}
      {error ? (
        <p id={errorId} role="alert" className="text-xs text-rose-600 dark:text-rose-400 font-medium">
          {error}
        </p>
      ) : helperText ? (
        <p id={helperId} className="text-xs text-slate-500 dark:text-slate-400">
          {helperText}
        </p>
      ) : null}
    </div>
  );
};
