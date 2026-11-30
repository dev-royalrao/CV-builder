import { apiFetch, apiPost, apiPut, apiPatch } from '@/lib/api/client';

export interface AdminOverview {
  customers: number;
  active_customers: number;
  signups_7d: number;
  signups_30d: number;
  logins_24h: number;
  active_sessions: number;
  resumes_built: number;
  master_resumes: number;
  revenue_minor: number;
  revenue_30d_minor: number;
  payments: number;
  currency: string;
}

export interface AdminCustomer {
  user_id: string;
  email: string;
  name: string;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
  logins: number;
  resumes_built: number;
  paid_minor: number;
}

export interface AdminLogin {
  email: string;
  role: string;
  at: string;
  ip: string;
  device: string;
  active: boolean;
}

export interface AdminPayment {
  payment_id: string;
  email: string | null;
  amount_minor: number;
  currency: string;
  status: string;
  provider: string;
  note: string;
  created_at: string;
}

export type AiProviderId = 'gemini' | 'groq' | 'omniroute' | 'freellmapi';

export interface AdminSettings {
  features: { key: string; label: string; enabled: boolean }[];
  ai: {
    provider: AiProviderId | null;
    providers: {
      id: AiProviderId;
      label: string;
      model: string;
      ready: boolean;
      env_prefix: string;
    }[];
  };
}

async function json<T>(res: Response, fallback: string): Promise<T> {
  if (!res.ok) {
    let detail = fallback;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === 'string') detail = body.detail;
    } catch {
      // not JSON
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const fetchOverview = async () =>
  json<AdminOverview>(await apiFetch('/admin/overview'), 'Could not load the overview.');

export const fetchCustomers = async () =>
  (
    await json<{ users: AdminCustomer[] }>(
      await apiFetch('/admin/users'),
      'Could not load customers.'
    )
  ).users;

export const fetchLogins = async () =>
  (await json<{ logins: AdminLogin[] }>(await apiFetch('/admin/logins'), 'Could not load logins.'))
    .logins;

export const fetchPayments = async () =>
  (
    await json<{ payments: AdminPayment[] }>(
      await apiFetch('/admin/payments'),
      'Could not load payments.'
    )
  ).payments;

export const fetchAdminSettings = async () =>
  json<AdminSettings>(await apiFetch('/admin/settings'), 'Could not load settings.');

export const saveAdminSettings = async (body: {
  features?: Record<string, boolean>;
  ai_provider?: AiProviderId;
}) => json<AdminSettings>(await apiPut('/admin/settings', body), 'Could not save.');

export const setCustomerActive = async (userId: string, isActive: boolean) =>
  json(
    await apiPatch(`/admin/users/${encodeURIComponent(userId)}`, { is_active: isActive }),
    'Could not update the customer.'
  );

export const logoutCustomer = async (userId: string) =>
  json(
    await apiPost(`/admin/users/${encodeURIComponent(userId)}/logout`, {}),
    'Could not log the customer out.'
  );

export const recordPayment = async (userId: string, amount: number, note: string) =>
  json(
    await apiPost('/admin/payments', { user_id: userId, amount, note }),
    'Could not record the payment.'
  );

export const testAi = async () =>
  json<{ ok: boolean; provider: string; model?: string; detail: string }>(
    await apiPost('/admin/ai/test', {}),
    'The AI test failed.'
  );

/** ₹1,23,456.00 from paise. */
export function formatMoney(minor: number, currency = 'INR'): string {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency }).format(minor / 100);
}
