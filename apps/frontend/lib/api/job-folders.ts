import { API_BASE, apiDelete, apiFetch, apiPost, apiPut } from '@/lib/api/client';

export type JobFolderStatus = 'waiting' | 'ready';
export type JobFolderFile = 'jd.md' | 'cover-letter.md' | 'cover-letter.pdf' | 'resume.pdf';

export interface JobFolder {
  id: string;
  status: JobFolderStatus;
  company: string;
  role: string;
  url: string;
  resume_id: string | null;
  job_id: string | null;
  created_at: string;
  updated_at: string;
  folder_name: string;
  path: string;
  files: JobFolderFile[];
  errors?: string[];
  run_status?: 'running' | 'done' | 'failed' | null;
  build_error?: string | null;
  company_hint?: string;
  role_hint?: string;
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

export async function fetchJobFolders(): Promise<{ items: JobFolder[] }> {
  const res = await apiFetch('/job-folders');
  if (!res.ok) throw new Error(await errorMessage(res, 'Could not load your jobs.'));
  return res.json();
}

export async function createJobFolder(jobDescription: string, url: string): Promise<JobFolder> {
  const res = await apiPost('/job-folders', { job_description: jobDescription, url });
  if (!res.ok) throw new Error(await errorMessage(res, 'Could not save the job.'));
  return res.json();
}

export async function refreshJobFolder(id: string): Promise<JobFolder> {
  const res = await apiPost(`/job-folders/${encodeURIComponent(id)}/refresh`, {});
  if (!res.ok) throw new Error(await errorMessage(res, 'Could not refresh the files.'));
  return res.json();
}

export async function saveJobCoverLetter(id: string, content: string): Promise<JobFolder> {
  const res = await apiPut(`/job-folders/${encodeURIComponent(id)}/cover-letter`, { content });
  if (!res.ok) throw new Error(await errorMessage(res, 'Could not save the cover letter.'));
  return res.json();
}

export async function deleteJobFolder(id: string): Promise<void> {
  const res = await apiDelete(`/job-folders/${encodeURIComponent(id)}`);
  if (!res.ok) throw new Error(await errorMessage(res, 'Could not delete the job.'));
}

/** Browser URL of a file in a job folder (opens inline; `v` busts caches after refreshes). */
export function jobFolderFileUrl(folder: JobFolder, name: JobFolderFile): string {
  return `${API_BASE}/job-folders/${encodeURIComponent(folder.id)}/files/${name}?v=${encodeURIComponent(folder.updated_at)}`;
}

export async function fetchJobFolderText(folder: JobFolder, name: JobFolderFile): Promise<string> {
  const res = await apiFetch(jobFolderFileUrl(folder, name).slice(API_BASE.length));
  if (!res.ok) throw new Error('File not found.');
  return res.text();
}
