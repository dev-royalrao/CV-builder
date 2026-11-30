import { apiFetch, apiPost, apiPut } from '@/lib/api/client';

export type RunStatus = 'running' | 'done' | 'failed';

export interface AgentRun {
  id: string;
  kind: 'search' | 'scan' | 'apply';
  target: string | null;
  label: string;
  status: RunStatus;
  started_at: string;
  finished_at: string | null;
  message: string;
  output?: string;
}

export interface FoundJob {
  id: string;
  title: string;
  company: string;
  url: string;
  apply_url: string;
  location: string;
  work_mode: string;
  source: string;
  salary: string;
  posted: string;
  experience: string;
  rating: number;
  rating_reason: string;
  matched_skills: string[];
  missing_skills: string[];
  origin: 'search' | 'scan';
  status: 'new' | 'applied' | 'dismissed';
  folder_id: string | null;
  found_at: string;
}

export interface JobFinderState {
  jobs: FoundJob[];
  search_run: AgentRun | null;
  scan_run: AgentRun | null;
  claude_available: boolean;
  connectors_enabled: number;
}

export interface JobConnector {
  id: string;
  name: string;
  kind: 'portal' | 'startup' | 'careers' | 'custom';
  enabled: boolean;
  url: string;
  hint: string;
  custom: boolean;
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

async function json<T>(res: Response, fallback: string): Promise<T> {
  if (!res.ok) throw new Error(await errorMessage(res, fallback));
  return res.json() as Promise<T>;
}

export async function fetchJobFinder(): Promise<JobFinderState> {
  return json(await apiFetch('/job-finder'), 'Could not load Job Finder.');
}

export async function startJobSearch(focus: string): Promise<AgentRun> {
  return json(await apiPost('/job-finder/search', { focus }), 'Could not start the search.');
}

export async function startUrlScan(urls: string[]): Promise<AgentRun> {
  return json(await apiPost('/job-finder/scan', { urls }), 'Could not start the scan.');
}

export async function applyToFoundJob(
  id: string
): Promise<{ apply_url: string; folder_id: string; run: AgentRun | null }> {
  return json(
    await apiPost(`/job-finder/jobs/${encodeURIComponent(id)}/apply`, {}),
    'Could not start the application.'
  );
}

export async function dismissFoundJob(id: string): Promise<void> {
  await json(
    await apiPost(`/job-finder/jobs/${encodeURIComponent(id)}/dismiss`, {}),
    'Could not hide the job.'
  );
}

export async function clearFoundJobs(origin?: 'search' | 'scan'): Promise<void> {
  const query = origin ? `?origin=${origin}` : '';
  const res = await apiFetch(`/job-finder/jobs${query}`, { method: 'DELETE' });
  await json(res, 'Could not clear the list.');
}

export async function fetchRun(id: string): Promise<AgentRun> {
  return json(await apiFetch(`/job-finder/runs/${encodeURIComponent(id)}`), 'Run not found.');
}

export async function stopRun(id: string): Promise<void> {
  await json(
    await apiPost(`/job-finder/runs/${encodeURIComponent(id)}/stop`, {}),
    'Could not stop it.'
  );
}

export async function fetchConnectors(): Promise<JobConnector[]> {
  const data = await json<{ connectors: JobConnector[] }>(
    await apiFetch('/job-finder/connectors'),
    'Could not load connectors.'
  );
  return data.connectors;
}

export async function saveConnectors(connectors: JobConnector[]): Promise<JobConnector[]> {
  const data = await json<{ connectors: JobConnector[] }>(
    await apiPut('/job-finder/connectors', {
      connectors: connectors.map(({ id, name, enabled, url }) => ({ id, name, enabled, url })),
    }),
    'Could not save connectors.'
  );
  return data.connectors;
}

export async function buildJobFolder(id: string): Promise<AgentRun> {
  return json(
    await apiPost(`/job-folders/${encodeURIComponent(id)}/build`, {}),
    'Could not start Claude Code.'
  );
}
