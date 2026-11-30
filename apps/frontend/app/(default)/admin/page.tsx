'use client';

import { useCallback, useEffect, useState } from 'react';
import { SignOut, SpinnerGap } from '@phosphor-icons/react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { PageFrame } from '@/components/ui/page-frame';
import { StatusIndicator } from '@/components/ui/status-indicator';
import { ToggleSwitch } from '@/components/ui/toggle-switch';
import { CREATOR_CREDIT } from '@/components/common/community-links';
import { fetchMe, logout } from '@/lib/api/auth';
import {
  fetchAdminSettings,
  fetchCustomers,
  fetchLogins,
  fetchOverview,
  fetchPayments,
  formatMoney,
  logoutCustomer,
  recordPayment,
  saveAdminSettings,
  setCustomerActive,
  testAi,
  type AdminCustomer,
  type AdminLogin,
  type AdminOverview,
  type AdminPayment,
  type AdminSettings,
  type AiProviderId,
} from '@/lib/api/admin';
import { cn } from '@/lib/utils';

const when = (iso: string | null) =>
  iso
    ? new Date(iso).toLocaleString(undefined, {
        day: '2-digit',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
      })
    : '—';

const TH =
  'border-b border-ink px-3 py-2 text-left font-mono text-xs uppercase tracking-wide text-ink-soft';
const TD = 'border-b border-panel-hover px-3 py-2 align-top text-sm text-ink';

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-b border-ink p-6 md:p-8">
      <h2 className="mb-6 font-serif text-2xl font-bold text-ink">{title}</h2>
      {children}
    </section>
  );
}

export default function AdminPage() {
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [customers, setCustomers] = useState<AdminCustomer[]>([]);
  const [logins, setLogins] = useState<AdminLogin[]>([]);
  const [payments, setPayments] = useState<AdminPayment[]>([]);
  const [settings, setSettings] = useState<AdminSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [aiTest, setAiTest] = useState<{ busy: boolean; result?: string; ok?: boolean }>({
    busy: false,
  });
  const [paying, setPaying] = useState<AdminCustomer | null>(null);

  const load = useCallback(async () => {
    try {
      const [o, c, l, p, s] = await Promise.all([
        fetchOverview(),
        fetchCustomers(),
        fetchLogins(),
        fetchPayments(),
        fetchAdminSettings(),
      ]);
      setOverview(o);
      setCustomers(c);
      setLogins(l);
      setPayments(p);
      setSettings(s);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load the admin dashboard.');
    }
  }, []);

  useEffect(() => {
    // Customers who open /admin go to the admin login instead.
    fetchMe()
      .then((me) => {
        if (me.user?.role === 'admin') void load();
        else window.location.assign('/admin/login');
      })
      .catch(() => window.location.assign('/admin/login'));
  }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong.');
    }
  };

  const toggleFeature = (key: string, enabled: boolean) =>
    act(async () => setSettings(await saveAdminSettings({ features: { [key]: enabled } })));

  const chooseAi = (provider: AiProviderId) =>
    act(async () => setSettings(await saveAdminSettings({ ai_provider: provider })));

  const runAiTest = async () => {
    setAiTest({ busy: true });
    try {
      const r = await testAi();
      setAiTest({
        busy: false,
        ok: r.ok,
        result: r.ok ? `${r.provider} · ${r.model ?? ''} answered` : r.detail,
      });
    } catch (e) {
      setAiTest({ busy: false, ok: false, result: e instanceof Error ? e.message : 'Failed.' });
    }
  };

  const signOut = async () => {
    await logout().catch(() => undefined);
    window.location.assign('/admin/login');
  };

  const money = (minor: number) => formatMoney(minor, overview?.currency ?? 'INR');
  const stats = overview
    ? [
        { label: 'Revenue', value: money(overview.revenue_minor) },
        { label: 'Revenue, 30 days', value: money(overview.revenue_30d_minor) },
        { label: 'Payments', value: overview.payments },
        { label: 'Customers', value: overview.customers },
        { label: 'Active customers', value: overview.active_customers },
        { label: 'Sign-ups, 7 days', value: overview.signups_7d },
        { label: 'Sign-ups, 30 days', value: overview.signups_30d },
        { label: 'Logins, 24 hours', value: overview.logins_24h },
        { label: 'Logged in now', value: overview.active_sessions },
        { label: 'Resumes built', value: overview.resumes_built },
      ]
    : [];

  return (
    <PageFrame width="wide">
      <header className="flex flex-wrap items-end justify-between gap-6 border-b border-ink p-8 md:p-12">
        <div>
          <h1 className="font-serif text-4xl font-bold uppercase leading-none tracking-tight text-ink md:text-5xl">
            Admin
          </h1>
          <p className="mt-4 font-mono text-sm font-bold uppercase tracking-wide text-steel">
            {'// Job Resume Creator · '}
            {CREATOR_CREDIT}
          </p>
        </div>
        <Button type="button" variant="outline" onClick={() => void signOut()}>
          <SignOut aria-hidden="true" />
          Log out
        </Button>
      </header>

      {error && (
        <div className="border-b border-ink p-6">
          <Alert tone="error">{error}</Alert>
        </div>
      )}

      <section
        aria-label="Overview"
        className="grid grid-cols-2 border-b border-ink md:grid-cols-5"
      >
        {stats.map((s) => (
          <div key={s.label} className="border-b border-r border-panel-hover p-6">
            <p className="font-mono text-xs font-bold uppercase tracking-wide text-steel">
              {s.label}
            </p>
            <p className="mt-2 font-serif text-3xl font-bold leading-none text-ink">{s.value}</p>
          </div>
        ))}
        {!overview && !error && (
          <p className="col-span-full p-6 font-mono text-sm uppercase text-steel">Loading…</p>
        )}
      </section>

      <div className="grid border-b border-ink md:grid-cols-2">
        <section className="border-b border-ink p-6 md:border-b-0 md:border-r md:p-8">
          <h2 className="mb-2 font-serif text-2xl font-bold text-ink">AI</h2>
          <p className="mb-6 text-sm text-ink-soft">
            Which free AI writes resumes and cover letters. Each one is set up in the backend .env
            with its own NAME_API_KEY, NAME_API_BASE and NAME_MODEL.
          </p>
          {settings && (
            <div role="radiogroup" aria-label="AI provider" className="space-y-3">
              {settings.ai.providers.map((p) => {
                const chosen = settings.ai.provider === p.id;
                return (
                  <button
                    key={p.id}
                    type="button"
                    role="radio"
                    aria-checked={chosen}
                    disabled={!p.ready}
                    onClick={() => void chooseAi(p.id)}
                    className={cn(
                      'flex w-full items-center justify-between gap-3 border border-ink px-4 py-3 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50',
                      chosen ? 'bg-ink text-white' : 'bg-white text-ink hover:bg-panel'
                    )}
                  >
                    <span className="font-mono text-sm font-bold uppercase tracking-wide">
                      {p.label}
                    </span>
                    <span className="truncate font-mono text-xs">
                      {p.ready ? p.model : `Set ${p.env_prefix}_… in .env`}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void runAiTest()}
              disabled={aiTest.busy || !settings?.ai.provider}
            >
              {aiTest.busy ? <SpinnerGap aria-hidden="true" className="animate-spin" /> : null}
              Test AI
            </Button>
            {aiTest.result && (
              <StatusIndicator tone={aiTest.ok ? 'ready' : 'error'} live={false}>
                {aiTest.result}
              </StatusIndicator>
            )}
          </div>
        </section>

        <section className="p-6 md:p-8">
          <h2 className="mb-2 font-serif text-2xl font-bold text-ink">Features</h2>
          <p className="mb-6 text-sm text-ink-soft">
            Turn parts of the site on or off for customers.
          </p>
          <div className="space-y-3">
            {settings?.features.map((f) => (
              <ToggleSwitch
                key={f.key}
                variant="card"
                checked={f.enabled}
                onCheckedChange={(v) => void toggleFeature(f.key, v)}
                label={f.label}
              />
            ))}
          </div>
        </section>
      </div>

      <Section title={`Customers (${customers.length})`}>
        <div className="overflow-x-auto border border-ink bg-white">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                {[
                  'Customer',
                  'Joined',
                  'Last login',
                  'Logins',
                  'Resumes',
                  'Paid',
                  'Status',
                  '',
                ].map((h) => (
                  <th key={h} className={TH}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {customers.length === 0 && (
                <tr>
                  <td className={TD} colSpan={8}>
                    No customers yet.
                  </td>
                </tr>
              )}
              {customers.map((c) => (
                <tr key={c.user_id}>
                  <td className={TD}>
                    <span className="font-bold">{c.name || '—'}</span>
                    <br />
                    <span className="text-ink-soft">{c.email}</span>
                  </td>
                  <td className={TD}>{when(c.created_at)}</td>
                  <td className={TD}>{when(c.last_login_at)}</td>
                  <td className={TD}>{c.logins}</td>
                  <td className={TD}>{c.resumes_built}</td>
                  <td className={TD}>{money(c.paid_minor)}</td>
                  <td className={TD}>
                    <StatusIndicator tone={c.is_active ? 'ready' : 'error'} live={false}>
                      {c.is_active ? 'Active' : 'Disabled'}
                    </StatusIndicator>
                  </td>
                  <td className={TD}>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => setPaying(c)}
                      >
                        Record payment
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        onClick={() => void act(() => logoutCustomer(c.user_id))}
                      >
                        Log out
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant={c.is_active ? 'outline-destructive' : 'success'}
                        onClick={() => void act(() => setCustomerActive(c.user_id, !c.is_active))}
                      >
                        {c.is_active ? 'Disable' : 'Enable'}
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <div className="grid md:grid-cols-2">
        <section className="border-b border-ink p-6 md:border-r md:p-8">
          <h2 className="mb-6 font-serif text-2xl font-bold text-ink">Recent logins</h2>
          <div className="max-h-96 overflow-auto border border-ink bg-white">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  {['Who', 'When', 'IP', ''].map((h) => (
                    <th key={h} className={TH}>
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {logins.map((l, i) => (
                  <tr key={`${l.at}-${i}`}>
                    <td className={TD} title={l.device}>
                      {l.role === 'admin' ? 'Admin' : l.email}
                    </td>
                    <td className={TD}>{when(l.at)}</td>
                    <td className={TD}>{l.ip || '—'}</td>
                    <td className={TD}>{l.active ? 'Active' : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section className="border-b border-ink p-6 md:p-8">
          <h2 className="mb-6 font-serif text-2xl font-bold text-ink">Payments</h2>
          <div className="max-h-96 overflow-auto border border-ink bg-white">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  {['Customer', 'Amount', 'Via', 'When'].map((h) => (
                    <th key={h} className={TH}>
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {payments.length === 0 && (
                  <tr>
                    <td className={TD} colSpan={4}>
                      No payments yet. Razorpay payments will appear here once it is connected.
                    </td>
                  </tr>
                )}
                {payments.map((p) => (
                  <tr key={p.payment_id}>
                    <td className={TD}>{p.email ?? '—'}</td>
                    <td className={TD}>{formatMoney(p.amount_minor, p.currency)}</td>
                    <td className={TD} title={p.note}>
                      {p.provider}
                    </td>
                    <td className={TD}>{when(p.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <footer className="px-6 py-3 font-mono text-xs uppercase tracking-wide text-steel">
        {CREATOR_CREDIT} · © 2026
      </footer>

      {paying && (
        <PaymentDialog
          customer={paying}
          onClose={() => setPaying(null)}
          onSave={(amount, note) =>
            act(async () => {
              await recordPayment(paying.user_id, amount, note);
              setPaying(null);
            })
          }
        />
      )}
    </PageFrame>
  );
}

function PaymentDialog({
  customer,
  onClose,
  onSave,
}: {
  customer: AdminCustomer;
  onClose: () => void;
  onSave: (amount: number, note: string) => Promise<void>;
}) {
  const [amount, setAmount] = useState('');
  const [note, setNote] = useState('');
  const value = Number(amount);
  const valid = Number.isFinite(value) && value > 0;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="sm">
        <DialogHeader>
          <DialogTitle>Record a payment</DialogTitle>
          <DialogDescription>
            Money {customer.email} paid you outside the site (UPI, bank transfer).
          </DialogDescription>
        </DialogHeader>
        <DialogBody>
          <div className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="pay-amount">Amount (₹)</Label>
              <Input
                id="pay-amount"
                inputMode="decimal"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="bg-white"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="pay-note">Note</Label>
              <Input
                id="pay-note"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="e.g. UPI ref 1234"
                className="bg-white"
              />
            </div>
          </div>
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="button" disabled={!valid} onClick={() => void onSave(value, note)}>
            Save payment
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
