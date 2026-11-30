'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { SpinnerGap } from '@phosphor-icons/react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { PageFrame } from '@/components/ui/page-frame';
import { CREATOR_CREDIT } from '@/components/common/community-links';
import { adminLogin, login, signup } from '@/lib/api/auth';

/** Only same-site paths, so a crafted ?next= link cannot send people elsewhere. */
export function safeNext(next: string | null): string {
  return next && next.startsWith('/') && !next.startsWith('//') ? next : '/dashboard';
}

export function AuthForm({ mode }: { mode: 'login' | 'signup' | 'admin' }) {
  const router = useRouter();
  const params = useSearchParams();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isSignup = mode === 'signup';
  const isAdmin = mode === 'admin';

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (isSignup) await signup(name, email, password);
      else if (isAdmin) await adminLogin(email, password);
      else await login(email, password);
      router.replace(isAdmin ? '/admin' : safeNext(params.get('next')));
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.');
      setBusy(false);
    }
  };

  return (
    <PageFrame width="narrow">
      <div className="mx-auto w-full max-w-md p-8 md:p-12">
        <p className="font-mono text-xs font-bold uppercase tracking-wide text-primary">
          Job Resume Creator
        </p>
        <h1 className="mt-3 font-serif text-4xl font-bold uppercase leading-none tracking-tight text-ink">
          {isSignup ? 'Create account' : isAdmin ? 'Admin login' : 'Log in'}
        </h1>
        <p className="mt-3 text-sm text-ink-soft">
          {isSignup
            ? 'Tailored resumes and cover letters for every job you apply to.'
            : isAdmin
              ? 'Site administration. Customers log in on the main login page.'
              : 'Welcome back. Log in to see your jobs and resumes.'}
        </p>

        <form onSubmit={(e) => void submit(e)} className="mt-8 space-y-4" noValidate>
          {isSignup && (
            <div className="space-y-2">
              <Label htmlFor="name">Name</Label>
              <Input
                id="name"
                autoComplete="name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="bg-white"
              />
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="email">Email</Label>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="bg-white"
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="password">Password</Label>
            <Input
              id="password"
              type="password"
              autoComplete={isSignup ? 'new-password' : 'current-password'}
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="bg-white"
            />
            {isSignup && <p className="text-xs text-steel">At least 8 characters.</p>}
          </div>
          {error && <Alert tone="error">{error}</Alert>}
          <Button type="submit" className="w-full" disabled={busy || !email || !password}>
            {busy ? <SpinnerGap aria-hidden="true" className="animate-spin" /> : null}
            {isSignup ? 'Create account' : 'Log in'}
          </Button>
        </form>

        {!isAdmin && (
          <p className="mt-6 text-sm text-ink-soft">
            {isSignup ? 'Already have an account? ' : 'New here? '}
            <Link
              href={isSignup ? '/login' : '/signup'}
              className="font-bold text-primary underline-offset-4 hover:underline"
            >
              {isSignup ? 'Log in' : 'Create an account'}
            </Link>
          </p>
        )}
        <p className="mt-12 font-mono text-xs uppercase tracking-wide text-steel">
          {CREATOR_CREDIT}
        </p>
      </div>
    </PageFrame>
  );
}
