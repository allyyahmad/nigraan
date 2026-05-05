import { useState, type FormEvent } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ShieldCheck, Loader2 } from 'lucide-react';

import { useLoginMutation } from '../store/api/authApi';
import { setSession } from '../store/authSlice';
import { useAppDispatch } from '../store';
import { HOME_ROUTE_BY_ROLE } from '../lib/utils';

export default function LoginPage() {
  const [email, setEmail] = useState('operator@nigraan.local');
  const [password, setPassword] = useState('demo');
  const [error, setError] = useState<string | null>(null);

  const [login, { isLoading }] = useLoginMutation();
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const location = useLocation();

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const result = await login({ email, password }).unwrap();
      dispatch(setSession(result));
      const intended = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      const target = intended && intended !== '/login' ? intended : HOME_ROUTE_BY_ROLE[result.user.role];
      navigate(target, { replace: true });
    } catch (err) {
      const msg =
        err && typeof err === 'object' && 'data' in err && err.data && typeof err.data === 'object' && 'message' in err.data
          ? String((err.data as { message: unknown }).message)
          : 'Login failed';
      setError(msg);
    }
  };

  return (
    <div className="min-h-full flex items-center justify-center bg-background px-4">
      <div className="w-full max-w-sm">
        <div className="flex items-center justify-center gap-2 mb-8">
          <ShieldCheck className="h-7 w-7 text-primary" />
          <h1 className="text-2xl font-semibold tracking-tight">Nigraan</h1>
        </div>
        <div className="rounded-lg border border-border bg-card p-6 shadow-lg">
          <h2 className="text-lg font-semibold mb-1">Sign in</h2>
          <p className="text-sm text-muted-foreground mb-6">
            Surveillance &amp; dispatch platform
          </p>
          <form onSubmit={onSubmit} className="space-y-4">
            <div>
              <label htmlFor="email" className="block text-sm font-medium mb-1.5">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
            </div>
            <div>
              <label htmlFor="password" className="block text-sm font-medium mb-1.5">
                Password
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
            </div>
            {error && (
              <div className="rounded-md bg-destructive/10 border border-destructive/30 px-3 py-2 text-sm text-destructive">
                {error}
              </div>
            )}
            <button
              type="submit"
              disabled={isLoading}
              className="w-full inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {isLoading && <Loader2 className="h-4 w-4 animate-spin" />}
              Sign in
            </button>
          </form>
          <div className="mt-6 pt-4 border-t border-border text-xs text-muted-foreground space-y-0.5">
            <p className="font-medium text-foreground">Demo accounts (password: demo)</p>
            <p>operator@nigraan.local · command@nigraan.local</p>
            <p>admin@nigraan.local · manager@nigraan.local</p>
          </div>
        </div>
      </div>
    </div>
  );
}
