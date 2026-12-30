import { useState, type FormEvent } from 'react';
import { ShieldCheck } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { apiPost, getErrorMessage } from '../../api/client';
import { authApi } from '../../api/auth';
import { Modal } from './Modal';
import { Button } from './Button';

export function AccountSecurity() {
  const { user, logout } = useAuth();
  const { language } = useLanguage();
  const title = language === 'am' ? 'የመለያ ደህንነት' : 'Account security';
  const [open, setOpen] = useState(false);
  const [secret, setSecret] = useState('');
  const [codes, setCodes] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  function close() {
    if (busy || codes.length) return;
    setSecret('');
    setError('');
    setOpen(false);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      if (secret) {
        const res = await apiPost<{ recovery_codes: string[] }>('/auth/mfa/enable', {
          secret,
          totp_code: data.get('code'),
        });
        setCodes(res.recovery_codes);
        setSecret('');
      } else {
        await authApi.changePassword({
          current_password: String(data.get('current')),
          new_password: String(data.get('next')),
        });
        logout();
      }
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function enroll() {
    setBusy(true);
    setError('');
    try {
      const res = await apiPost<{ secret: string }>('/auth/mfa/setup');
      setSecret(res.secret);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        title={title}
        aria-label={title}
        className="p-2 text-emerald-700 dark:text-emerald-300"
        onClick={() => setOpen(true)}
      >
        <ShieldCheck size={18} />
      </button>
      <Modal isOpen={open} onClose={close} title={title}>
        <div className="space-y-5 text-sm">
          {error && (
            <p role="alert" className="text-rose-700 dark:text-rose-300">
              {error}
            </p>
          )}
          {codes.length ? (
            <>
              <p>
                Two-step sign-in is on. Save these single-use recovery codes privately. They will not be
                shown again.
              </p>
              <div className="grid sm:grid-cols-2 gap-3 font-mono select-all">
                {codes.map((code) => (
                  <span key={code}>{code}</span>
                ))}
              </div>
              <Button onClick={logout}>I saved my codes · Sign out</Button>
            </>
          ) : secret ? (
            <form key="enroll" className="space-y-4" onSubmit={submit}>
              <p>
                Add a time-based account to your authenticator using this setup key for @{user?.username}
                .
              </p>
              <code className="block break-all select-all">{secret}</code>
              <label className="block">
                Six-digit code
                <input
                  className="block w-full border rounded-lg p-3 mt-1"
                  required
                  name="code"
                  pattern="[0-9]{6}"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                />
              </label>
              <Button type="submit" isLoading={busy}>
                Enable two-step sign-in
              </Button>
            </form>
          ) : (
            <>
              <div className="flex flex-wrap justify-between gap-3 items-center">
                <strong>Two-step sign-in</strong>
                {user?.is_mfa_enabled ? (
                  <span>Enabled</span>
                ) : (
                  <Button variant="outline" isLoading={busy} onClick={enroll}>
                    Set up authenticator
                  </Button>
                )}
              </div>
              <form key="password" onSubmit={submit} className="space-y-4 border-t pt-5">
                <strong>Change password</strong>
                <label className="block">
                  Current password
                  <input
                    className="block w-full border rounded-lg p-3 mt-1"
                    name="current"
                    type="password"
                    autoComplete="current-password"
                    required
                  />
                </label>
                <label className="block">
                  New password
                  <input
                    className="block w-full border rounded-lg p-3 mt-1"
                    name="next"
                    type="password"
                    autoComplete="new-password"
                    minLength={8}
                    required
                  />
                </label>
                <Button type="submit" isLoading={busy}>
                  Update password and sign out
                </Button>
              </form>
            </>
          )}
        </div>
      </Modal>
    </>
  );
}
