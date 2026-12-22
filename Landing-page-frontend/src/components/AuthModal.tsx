import { LogOut, Package, X } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import type { OrderRecord, UserProfile } from '../types';
import { formatCurrency, validateAuthForm } from '../utils/cart';

interface AuthModalProps {
  open: boolean;
  user: UserProfile | null;
  orders: OrderRecord[];
  onClose: () => void;
  onLogout: () => void;
}

export function AuthModal({
  open,
  user,
  orders,
  onClose,
  onLogout,
}: AuthModalProps) {
  const [mode, setMode] = useState<'login' | 'signup'>('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    const nextErrors = validateAuthForm({ mode, name, email, password });
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setSubmitting(true);
    try {
      const credentials = { email: email.trim(), password };
      const body = mode === 'signup'
        ? { ...credentials, name: name.trim(), city: 'Bengaluru', diet: 'veg' }
        : credentials;
      const response = await fetch(`/api/auth/${mode}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (response.status === 401) {
        setErrors({ password: 'Incorrect email or password.' });
        return;
      }
      if (mode === 'signup' && (response.status === 400 || response.status === 409)) {
        const data = await response.json();
        if (data.detail?.code === 'EMAIL_EXISTS') {
          setErrors({ email: 'An account already exists for this email. Please log in.' });
          return;
        }
      }
      if (!response.ok) throw new Error();
      const { token } = await response.json();
      if (typeof token !== 'string' || !token) throw new Error();
      sessionStorage.setItem('twiggyToken', token);
      window.location.assign('/genie');
    } catch {
      setErrors({ form: 'Couldn’t connect to Twiggy. Please try again.' });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/72 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
      onClick={onClose}
    >
      <div
        className="w-full max-w-[440px] rounded-2xl bg-[#12240d] border border-white/[0.14] p-6 sm:p-7 shadow-[0_32px_90px_rgba(0,0,0,0.65)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 mb-6">
          <div>
            <h2
              id="auth-modal-title"
              className="font-display-serif text-[28px] leading-tight text-[#f5f8f2]"
            >
              {user
                ? `Welcome, ${user.name.split(' ')[0]}`
                : mode === 'login'
                  ? 'Welcome back'
                  : 'Create account'}
            </h2>
            <p className="text-[13.5px] text-[#b2c2a7] mt-1">
              {user
                ? user.email
                : 'Sign in to open Twiggy Genie.'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close account modal"
            className="w-9 h-9 rounded-xl hover:bg-white/10 text-[#dce6d5] flex items-center justify-center shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {user ? (
          <div className="space-y-5">
            <div>
              <h3 className="text-[13.5px] font-semibold text-[#e6efe0] flex items-center gap-2 mb-3">
                <Package className="w-4 h-4 text-[#95b87e]" />
                <span>Recent Orders</span>
              </h3>
              {orders.length === 0 ? (
                <div className="rounded-xl bg-[#172b11] border border-white/[0.08] p-5 text-[13.5px] text-[#b4c3a9] text-center">
                  No orders placed yet. Start a sample order from the synthetic
                  catalogue.
                </div>
              ) : (
                <ul className="space-y-2.5 max-h-[240px] overflow-y-auto pr-1">
                  {orders.map((order) => (
                    <li
                      key={order.id}
                      className="rounded-xl bg-[#172b11] border border-white/[0.08] p-4 flex items-center justify-between gap-3"
                    >
                      <div>
                        <p className="text-[14px] font-semibold text-white tabular-nums">
                          {order.id}
                        </p>
                        <p className="text-[12.5px] text-[#9eb290]">
                          {order.totals.itemCount}{' '}
                          {order.totals.itemCount === 1 ? 'item' : 'items'} ·{' '}
                          <span className="capitalize">{order.fulfillment}</span>
                        </p>
                      </div>
                      <span className="text-[14.5px] font-semibold tabular-nums text-[#f5f8f2]">
                        {formatCurrency(order.totals.total)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <a href="/genie" className="flex h-11 items-center justify-center rounded-xl bg-white text-[#102209] font-semibold">
              Open Genie
            </a>
            <button
              type="button"
              onClick={() => {
                onLogout();
                onClose();
              }}
              className="w-full h-11 rounded-xl bg-white/[0.08] hover:bg-white/[0.14] border border-white/[0.12] text-white text-[14px] font-medium flex items-center justify-center gap-2 transition-colors"
            >
              <LogOut className="w-4 h-4" />
              <span>Sign out</span>
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-[#172a11] border border-white/[0.08]">
              {(['login', 'signup'] as const).map((tab) => {
                const active = mode === tab;
                return (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => {
                      setMode(tab);
                      setErrors({});
                    }}
                    className={`h-9 rounded-lg text-[13.5px] font-medium transition-colors ${
                      active
                        ? 'bg-white text-[#102209] font-semibold'
                        : 'text-[#c2ceb8] hover:text-white'
                    }`}
                  >
                    {tab === 'login' ? 'Log in' : 'Sign up'}
                  </button>
                );
              })}
            </div>

            {mode === 'signup' && (
              <div>
                <label
                  htmlFor="auth-name"
                  className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
                >
                  Full Name
                </label>
                <input
                  id="auth-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Your name"
                  className="w-full h-11 px-3.5 rounded-xl bg-[#0d1c08] border border-white/[0.12] text-[14px] text-white placeholder:text-[#7c8e70] focus:outline-none focus:border-[#78ab5a]"
                />
                {errors.name && (
                  <p className="mt-1 text-[12.5px] text-[#f3a683]">{errors.name}</p>
                )}
              </div>
            )}

            <div>
              <label
                htmlFor="auth-email"
                className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
              >
                Email Address
              </label>
              <input
                id="auth-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full h-11 px-3.5 rounded-xl bg-[#0d1c08] border border-white/[0.12] text-[14px] text-white placeholder:text-[#7c8e70] focus:outline-none focus:border-[#78ab5a]"
              />
              {errors.email && (
                <p className="mt-1 text-[12.5px] text-[#f3a683]">{errors.email}</p>
              )}
            </div>

            <div>
              <label
                htmlFor="auth-password"
                className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
              >
                Password
              </label>
              <input
                id="auth-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === 'signup' ? 'At least 8 characters' : 'Your password'}
                className="w-full h-11 px-3.5 rounded-xl bg-[#0d1c08] border border-white/[0.12] text-[14px] text-white placeholder:text-[#7c8e70] focus:outline-none focus:border-[#78ab5a]"
              />
              {errors.password && (
                <p className="mt-1 text-[12.5px] text-[#f3a683]">
                  {errors.password}
                </p>
              )}
            </div>

            {errors.form && <p role="alert" className="text-[13px] text-[#f3a683]">{errors.form}</p>}
            <button
              type="submit"
              disabled={submitting}
              className="w-full h-11 rounded-xl bg-white text-[#102209] hover:bg-[#e8f1e0] font-semibold text-[14.5px] transition-colors mt-1"
            >
              {submitting ? 'Please wait…' : mode === 'login' ? 'Log in' : 'Create Account'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
