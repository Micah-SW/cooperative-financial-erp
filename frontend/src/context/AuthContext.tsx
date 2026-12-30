import React, { createContext, useContext, useEffect, useState, useCallback } from 'react';
import { authApi } from '../api/auth';
import { LoginRequest, LoginResponse, UserResponse, UserRole } from '../types';

export interface AuthContextType {
  user: UserResponse | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (credentials: LoginRequest) => Promise<LoginResponse>;
  logout: () => void;
  hasRole: (...roles: UserRole[]) => boolean;
  hasAnyRole: (roles: UserRole[]) => boolean;
  refreshUser: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [token, setToken] = useState(() => sessionStorage.getItem('coop_token'));

  const [isLoading, setIsLoading] = useState<boolean>(true);

  const refreshUser = useCallback(async () => {
    const activeToken = sessionStorage.getItem('coop_token');
    if (!activeToken) {
      setUser(null);
      setToken(null);
      setIsLoading(false);
      return;
    }

    try {
      const userData = await authApi.getMe();
      if (sessionStorage.getItem('coop_token') === activeToken) setUser(userData);
    } catch (err) {
      if (sessionStorage.getItem('coop_token') !== activeToken) return;
      sessionStorage.removeItem('coop_token');
      setUser(null);
      setToken(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    // Retire credentials and profiles retained by older releases.
    for (const key of ['coop_token', 'coop_user', 'access_token', 'user']) localStorage.removeItem(key);
    refreshUser();
  }, [refreshUser]);

  const login = async (credentials: LoginRequest): Promise<LoginResponse> => {
    const res = await authApi.login(credentials);
    const accessToken = res.access_token;
    const userData = res.user;

    sessionStorage.setItem('coop_token', accessToken);
    setToken(accessToken);
    setUser(userData);
    return res;
  };

  const logout = async () => {
    try {
      await authApi.logout();
    } catch {
      // Clear local credentials even when offline.
    }
    sessionStorage.removeItem('coop_token');
    setToken(null);
    setUser(null);
    window.location.href = '/login';
  };

  const hasRole = useCallback(
    (...roles: UserRole[]): boolean => {
      if (!user) return false;
      return roles.includes(user.role);
    },
    [user],
  );

  const hasAnyRole = useCallback(
    (roles: UserRole[]): boolean => {
      if (!user) return false;
      return roles.includes(user.role);
    },
    [user],
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: !!token && !!user,
        isLoading,
        login,
        logout,
        hasRole,
        hasAnyRole,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
