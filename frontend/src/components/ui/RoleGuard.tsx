import React from 'react';
import { useAuth } from '../../context/AuthContext';
import { UserRole } from '../../types';
import { Alert } from './Alert';

export interface RoleGuardProps {
  allowedRoles: UserRole[];
  fallback?: React.ReactNode;
  showForbiddenAlert?: boolean;
  children: React.ReactNode;
}

export const RoleGuard: React.FC<RoleGuardProps> = ({
  allowedRoles,
  fallback = null,
  showForbiddenAlert = false,
  children,
}) => {
  const { user } = useAuth();

  if (!user || !allowedRoles.includes(user.role)) {
    if (showForbiddenAlert) {
      return (
        <Alert variant="error" title="Access Denied">
          Your role ({user?.role || 'Guest'}) does not have permission to view or execute this action.
        </Alert>
      );
    }
    return <>{fallback}</>;
  }

  return <>{children}</>;
};
