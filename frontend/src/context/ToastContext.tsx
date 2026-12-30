import React, { createContext, useContext, useState, useCallback, useEffect } from 'react';
import { setApiNotificationHandler } from '../api/client';

export type ToastType = 'success' | 'error' | 'warning' | 'info';

export interface ToastItem {
  id: string;
  type: ToastType;
  title?: string;
  message: string;
  duration?: number;
}

interface ToastMethod {
  (message: string, type?: ToastType, title?: string, duration?: number): void;
  success: (message: string, title?: string, duration?: number) => void;
  error: (message: string, title?: string, duration?: number) => void;
  warning: (message: string, title?: string, duration?: number) => void;
  info: (message: string, title?: string, duration?: number) => void;
  dismiss: (id: string) => void;
}

interface ToastContextType {
  toasts: ToastItem[];
  toast: ToastMethod;
  dismissToast: (id: string) => void;
}

const ToastContext = createContext<ToastContextType | undefined>(undefined);

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const addToast = useCallback(
    (message: string, type: ToastType = 'info', title?: string, duration: number = 4500) => {
      const id = `toast-${Date.now()}-${Math.random().toString(36).substring(2, 7)}`;
      const newToast: ToastItem = { id, type, title, message, duration };

      setToasts((prev) => [...prev.slice(-4), newToast]); // Keep maximum 5 active toasts

      if (duration > 0) {
        setTimeout(() => {
          dismissToast(id);
        }, duration);
      }
    },
    [dismissToast]
  );

  // Wire Axios client notification handler directly to toast engine
  useEffect(() => {
    setApiNotificationHandler((type, msg) => {
      let title = '';
      if (type === 'warning') title = 'Maker-Checker / Policy Warning';
      else if (type === 'error') title = 'Operation Failed';
      else if (type === 'success') title = 'Verified Successfully';
      else title = 'System Notice';

      addToast(msg, type, title);
    });

    return () => {
      setApiNotificationHandler(null);
    };
  }, [addToast]);

  const toastMethod: ToastMethod = React.useMemo(() => Object.assign(
    (message: string, type: ToastType = 'info', title?: string, duration?: number) => {
      addToast(message, type, title, duration);
    },
    {
      success: (message: string, title?: string, duration?: number) =>
        addToast(message, 'success', title, duration),
      error: (message: string, title?: string, duration?: number) =>
        addToast(message, 'error', title, duration),
      warning: (message: string, title?: string, duration?: number) =>
        addToast(message, 'warning', title, duration),
      info: (message: string, title?: string, duration?: number) =>
        addToast(message, 'info', title, duration),
      dismiss: (id: string) => dismissToast(id),
    }
  ), [addToast, dismissToast]);

  return (
    <ToastContext.Provider value={{ toasts, toast: toastMethod, dismissToast }}>
      {children}
    </ToastContext.Provider>
  );
};

export const useToast = (): ToastContextType => {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error('useToast must be used within a ToastProvider');
  }
  return context;
};
