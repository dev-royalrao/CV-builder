import { apiFetch, apiPost } from '@/lib/api/client';

export interface AccountUser {
  user_id: string;
  email: string;
  name: string;
  role: 'user' | 'admin';
  created_at: string;
  last_login_at: string | null;
}

async function errorMessage(res: Response, fallback: string): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    if (typeof body.detail === 'string') return body.detail;
  } catch {
    // not JSON
  }
  return fallback;
}

export interface SiteFeatures {
  signup: boolean;
  new_jobs: boolean;
  job_links: boolean;
  cover_letter: boolean;
  resume_maker: boolean;
  job_finder: boolean;
}

export async function fetchMe(): Promise<{
  user: AccountUser | null;
  signup_open: boolean;
  features?: SiteFeatures;
}> {
  const res = await apiFetch('/auth/me');
  if (!res.ok) return { user: null, signup_open: false };
  return res.json();
}

export async function login(email: string, password: string): Promise<AccountUser> {
  const res = await apiPost('/auth/login', { email, password });
  if (!res.ok) throw new Error(await errorMessage(res, 'Could not log in.'));
  return ((await res.json()) as { user: AccountUser }).user;
}

export async function adminLogin(email: string, password: string): Promise<AccountUser> {
  const res = await apiPost('/auth/admin/login', { email, password });
  if (!res.ok) throw new Error(await errorMessage(res, 'Could not log in.'));
  return ((await res.json()) as { user: AccountUser }).user;
}

export async function signup(name: string, email: string, password: string): Promise<AccountUser> {
  const res = await apiPost('/auth/signup', { name, email, password });
  if (!res.ok) throw new Error(await errorMessage(res, 'Could not create the account.'));
  return ((await res.json()) as { user: AccountUser }).user;
}

export async function logout(): Promise<void> {
  await apiPost('/auth/logout', {});
}
