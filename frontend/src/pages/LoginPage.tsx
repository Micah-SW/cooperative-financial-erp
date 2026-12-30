import { useState, type FormEvent } from 'react';
import { Navigate } from 'react-router-dom';
import {
  ArrowRight,
  Eye,
  EyeOff,
  Globe2,
  LockKeyhole,
  UserRound,
  LoaderCircle,
  CircleHelp,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { useTheme } from '../context/ThemeContext';
import './login.css';

export function LoginPage() {
  const { effectiveTheme, toggleTheme } = useTheme();
  const [stone, setStone] = useState(() => localStorage.getItem('coop_finish') !== 'classic');
  const { login, isAuthenticated } = useAuth();
  const { language, toggleLanguage } = useLanguage();
  const am = language === 'am';
  const [challenge, setChallenge] = useState(false);
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (isAuthenticated) return <Navigate replace to="/dashboard" />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      await login({
        username: String(data.get('username')).trim(),
        password: String(data.get('password')),
        second_factor: challenge ? String(data.get('factor')).trim() : undefined,
      });
    } catch (err) {
      const response = (
        err as { response?: { status: number; data?: { detail?: { error_code?: string } } } }
      ).response;
      if (response?.data?.detail?.error_code === 'MFA_REQUIRED') {
        setChallenge(true);
        setVisible(false);
        if (challenge) setError(am ? 'ኮዱን ያረጋግጡ።' : 'Check your code and try again.');
        return;
      }
      const status = response?.status;
      setError(
        !status || status >= 500
          ? am
            ? 'አገልግሎቱ አልተገኘም። እንደገና ይሞክሩ።'
            : 'Cannot reach the service. Please try again shortly.'
          : status === 429
            ? am
              ? 'ቆይተው ይሞክሩ።'
              : 'Too many attempts. Please wait before trying again.'
            : am
              ? 'መግባት አልተቻለም። መረጃዎን ያረጋግጡ።'
              : 'Sign-in failed. Check your username and password.',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="signin" data-stone={stone}>
      <div className="highlands">
        <div className="wordmark">
          <img src="/mark.svg" width="54" height="54" alt="" />
          <div>
            Ethiopian Women’s<span>Multipurpose Cooperative</span>
          </div>
        </div>
      </div>
      <section>
        <div className="login-tools">
          <button type="button" onClick={toggleTheme}>
            {effectiveTheme === 'light' ? 'Dark' : 'Light'}
          </button>
          <button
            type="button"
            aria-pressed={stone}
            onClick={() => {
              localStorage.setItem('coop_finish', stone ? 'classic' : 'marble');
              setStone(!stone);
            }}
          >
            {stone ? 'Classic' : 'Marble'}
          </button>
          <button className="locale" onClick={toggleLanguage}>
            <Globe2 size={17} />
            {am ? 'English' : 'አማርኛ'}
          </button>
        </div>
        <form onSubmit={submit}>
          <div className="eyebrow">{am ? 'የማህበሩ መግቢያ' : 'Cooperative ERP'}</div>
          <h1>{am ? 'እንኳን ደህና መጡ' : 'Welcome back'}</h1>
          <p>{am ? 'ወደ ሥራ ቦታዎ ለመግባት ይግቡ።' : 'Sign in to your cooperative workspace.'}</p>
          {error && <p role="alert">{error}</p>}
          <label htmlFor="username">{am ? 'የተጠቃሚ ስም' : 'Username'}</label>
          <div className="credential">
            <UserRound size={19} />
            <input
              name="username"
              id="username"
              required
              pattern=".*\S.*"
              autoComplete="username"
              placeholder={am ? 'የተጠቃሚ ስምዎን ያስገቡ' : 'Enter your username'}
            />
          </div>
          <label htmlFor="password">{am ? 'የይለፍ ቃል' : 'Password'}</label>
          <div className="credential">
            <LockKeyhole size={18} />
            <input
              type={visible ? 'text' : 'password'}
              name="password"
              id="password"
              required
              autoComplete="current-password"
              placeholder={am ? 'የይለፍ ቃልዎን ያስገቡ' : 'Enter your password'}
            />
            <button
              type="button"
              aria-label={visible ? (am ? 'ደብቅ' : 'Hide password') : am ? 'አሳይ' : 'Show password'}
              onClick={() => setVisible(!visible)}
            >
              {visible ? <EyeOff size={19} /> : <Eye size={19} />}
            </button>
          </div>
          {challenge && (
            <>
              <label htmlFor="factor">{am ? 'የማረጋገጫ ኮድ' : 'Authenticator or recovery code'}</label>
              <div className="credential">
                <LockKeyhole size={18} />
                <input
                  autoFocus
                  required
                  name="factor"
                  id="factor"
                  maxLength={32}
                  autoComplete="one-time-code"
                />
              </div>
            </>
          )}
          <button className="enter" disabled={busy}>
            {am ? 'ይግቡ' : 'Sign in'}
            {busy ? <LoaderCircle size={19} className="animate-spin" /> : <ArrowRight size={19} />}
          </button>
          <details>
            <summary>
              <CircleHelp size={16} />
              {am ? 'እርዳታ ይፈልጋሉ?' : 'Need help signing in?'}
            </summary>
            {am
              ? 'የይለፍ ቃልዎን ለመቀየር የማህበሩን አስተዳዳሪ ያነጋግሩ።'
              : 'Check Caps Lock and use your assigned username. Contact the cooperative administrator for account access or a password reset.'}
          </details>
        </form>
        <footer lang="am">የኢትዮጵያ ሴቶች ህብረት ሥራ ማህበር</footer>
      </section>
    </main>
  );
}
