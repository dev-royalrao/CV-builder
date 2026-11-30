'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import {
  ArrowSquareOut,
  ArrowsClockwise,
  Copy,
  FileText,
  PencilSimple,
  Play,
  SpinnerGap,
  Trash,
} from '@phosphor-icons/react';
import { Alert } from '@/components/ui/alert';
import { Button, buttonClass } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { StatusIndicator } from '@/components/ui/status-indicator';
import { Textarea } from '@/components/ui/textarea';
import {
  deleteJobFolder,
  fetchJobFolders,
  fetchJobFolderText,
  jobFolderFileUrl,
  refreshJobFolder,
  saveJobCoverLetter,
  type JobFolder,
} from '@/lib/api/job-folders';
import { buildJobFolder } from '@/lib/api/job-finder';
import { cn } from '@/lib/utils';

const WAITING_POLL_MS = 5000;

const stopEnter = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
  if (e.key === 'Enter') e.stopPropagation();
};

const hostOf = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
};

const shortDate = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ''
    : d.toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' });
};

type Viewer = { folder: JobFolder; kind: 'jd' | 'cover' };

/** The account's job folders, refreshed while any job is still being written. */
export function useJobFolders() {
  const [jobs, setJobs] = useState<JobFolder[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await fetchJobFolders();
      setJobs(data.items);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load your jobs.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const waiting = jobs.filter((j) => j.status === 'waiting').length;
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => void load(), WAITING_POLL_MS);
    return () => clearInterval(timer);
  }, [waiting, load]);

  return { jobs, loading, error, reload: load };
}

/** A grid of job cards with their JD, cover letter and resume, plus delete. */
export function JobBoard({ jobs, onChanged }: { jobs: JobFolder[]; onChanged: () => void }) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [cardError, setCardError] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<JobFolder | null>(null);
  const [viewer, setViewer] = useState<Viewer | null>(null);

  const run = async (folder: JobFolder, action: () => Promise<unknown>) => {
    setBusyId(folder.id);
    setCardError(null);
    try {
      const result = await action();
      const errors = (result as JobFolder | undefined)?.errors;
      if (errors?.length) setCardError(errors.join(' '));
      onChanged();
    } catch (e) {
      setCardError(e instanceof Error ? e.message : 'Something went wrong.');
    } finally {
      setBusyId(null);
    }
  };

  const confirmDelete = async () => {
    const folder = toDelete;
    setToDelete(null);
    if (folder) await run(folder, () => deleteJobFolder(folder.id));
  };

  return (
    <>
      {cardError && (
        <Alert tone="warning" className="mb-4">
          {cardError}
        </Alert>
      )}
      <ul className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
        {jobs.map((job) => (
          <JobCard
            key={job.id}
            job={job}
            busy={busyId === job.id}
            onView={(kind) => setViewer({ folder: job, kind })}
            onRefresh={() => void run(job, () => refreshJobFolder(job.id))}
            onBuild={() => void run(job, () => buildJobFolder(job.id))}
            onDelete={() => setToDelete(job)}
          />
        ))}
      </ul>
      <ConfirmDialog
        open={Boolean(toDelete)}
        onOpenChange={(open) => !open && setToDelete(null)}
        title="Delete this job?"
        description={
          toDelete
            ? `“${toDelete.role || 'This job'}${toDelete.company ? ` @ ${toDelete.company}` : ''}” and its resume, cover letter and description are deleted.`
            : ''
        }
        confirmLabel="Delete"
        variant="danger"
        onConfirm={() => void confirmDelete()}
      />
      {viewer && <FileViewer viewer={viewer} onClose={() => setViewer(null)} onSaved={onChanged} />}
    </>
  );
}

function JobCard({
  job,
  busy,
  onView,
  onRefresh,
  onBuild,
  onDelete,
}: {
  job: JobFolder;
  busy: boolean;
  onView: (kind: 'jd' | 'cover') => void;
  onRefresh: () => void;
  onBuild: () => void;
  onDelete: () => void;
}) {
  const waiting = job.status === 'waiting';
  const hasResume = job.files.includes('resume.pdf');
  const fileButton = cn(buttonClass({ variant: 'outline', size: 'sm' }), 'w-full');

  return (
    <li className="flex flex-col border border-ink bg-white shadow-sw-nested">
      <div className="flex flex-1 flex-col gap-3 p-6">
        <div className="flex items-center justify-between gap-3">
          {waiting && job.run_status === 'running' ? (
            <StatusIndicator tone="active" live={false}>
              Writing…
            </StatusIndicator>
          ) : waiting && job.run_status === 'failed' ? (
            <StatusIndicator tone="error" live={false}>
              Build stopped
            </StatusIndicator>
          ) : waiting ? (
            <StatusIndicator tone="warning" live={false}>
              Waiting
            </StatusIndicator>
          ) : (
            <StatusIndicator tone="ready" live={false}>
              Ready
            </StatusIndicator>
          )}
          <span className="font-mono text-xs uppercase text-steel">
            {shortDate(job.created_at)}
          </span>
        </div>
        {waiting && job.run_status === 'failed' && job.build_error && (
          <p className="text-xs text-destructive">{job.build_error}</p>
        )}
        <div>
          <h3 className="font-serif text-xl font-bold leading-tight text-ink text-balance">
            {waiting ? job.role_hint || 'New job' : job.role}
          </h3>
          <p className="mt-1 font-mono text-sm font-bold uppercase tracking-wide text-ink-soft">
            {waiting
              ? job.company_hint || (job.url ? hostOf(job.url) : 'Pasted description')
              : job.company}
          </p>
        </div>
        {job.url && (
          <a
            href={job.url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex w-fit items-center gap-1 font-mono text-xs uppercase text-primary underline-offset-4 hover:underline"
          >
            Job posting <ArrowSquareOut aria-hidden="true" className="size-3" />
          </a>
        )}
      </div>

      <div className="grid grid-cols-3 gap-2 border-t border-ink p-3">
        <button type="button" className={fileButton} onClick={() => onView('jd')}>
          <FileText aria-hidden="true" />
          JD
        </button>
        <button
          type="button"
          className={fileButton}
          onClick={() => onView('cover')}
          disabled={waiting || !job.resume_id}
        >
          <FileText aria-hidden="true" />
          Cover
        </button>
        {hasResume ? (
          <a
            href={jobFolderFileUrl(job, 'resume.pdf')}
            target="_blank"
            rel="noopener noreferrer"
            className={fileButton}
          >
            <FileText aria-hidden="true" />
            Resume
          </a>
        ) : (
          <button type="button" className={fileButton} disabled>
            <FileText aria-hidden="true" />
            Resume
          </button>
        )}
      </div>

      <div className="flex items-center justify-between gap-2 border-t border-ink px-3 py-2">
        <div className="flex items-center gap-1">
          {job.resume_id && !waiting && (
            <Link
              href={`/resumes/${job.resume_id}`}
              className={buttonClass({ variant: 'ghost', size: 'sm' })}
              title="Edit resume in the builder"
            >
              <PencilSimple aria-hidden="true" />
              Edit
            </Link>
          )}
        </div>
        <div className="flex items-center gap-1">
          {waiting && job.run_status !== 'running' && (
            <Button
              variant="ghost"
              size="sm"
              onClick={onBuild}
              disabled={busy}
              title="Write the resume and cover letter"
            >
              <Play aria-hidden="true" />
              Build
            </Button>
          )}
          {!waiting && (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={onRefresh}
              disabled={busy}
              aria-label="Refresh PDFs after edits"
              title="Refresh PDFs after edits"
            >
              {busy ? (
                <SpinnerGap aria-hidden="true" className="animate-spin" />
              ) : (
                <ArrowsClockwise aria-hidden="true" />
              )}
            </Button>
          )}
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onDelete}
            disabled={busy}
            aria-label="Delete job"
            title="Delete job"
            className="text-destructive"
          >
            <Trash aria-hidden="true" />
          </Button>
        </div>
      </div>
    </li>
  );
}

function FileViewer({
  viewer,
  onClose,
  onSaved,
}: {
  viewer: Viewer;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { folder, kind } = viewer;
  const isCover = kind === 'cover';
  const fileName = isCover ? 'cover-letter.md' : 'jd.md';
  const [text, setText] = useState<string | null>(null);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const missing = isCover && !folder.files.includes('cover-letter.md');
    (missing ? Promise.resolve('') : fetchJobFolderText(folder, fileName))
      .then((value) => {
        if (cancelled) return;
        setText(value);
        setDraft(value.trim());
      })
      .catch(() => {
        if (!cancelled) setError('Could not open this file.');
      });
    return () => {
      cancelled = true;
    };
  }, [folder, fileName, isCover]);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const result = await saveJobCoverLetter(folder.id, draft);
      if (result.errors?.length) setError(result.errors.join(' '));
      setText(draft);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save.');
    } finally {
      setSaving(false);
    }
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(isCover ? draft : (text ?? ''));
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };

  const title = folder.status === 'waiting' ? 'New job' : `${folder.role} @ ${folder.company}`;
  const dirty = isCover && text !== null && draft !== text.trim();

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="xl">
        <DialogHeader>
          <DialogTitle>{isCover ? 'Cover letter' : 'Job description'}</DialogTitle>
          <DialogDescription>{title}</DialogDescription>
        </DialogHeader>
        <DialogBody>
          {error && (
            <Alert tone="error" className="mb-3">
              {error}
            </Alert>
          )}
          {text === null && !error ? (
            <p className="font-mono text-sm uppercase text-steel">Loading…</p>
          ) : isCover ? (
            <Textarea
              aria-label="Cover letter"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={stopEnter}
              rows={18}
              placeholder="No cover letter yet. Write one here."
              className="bg-white leading-relaxed"
            />
          ) : (
            <pre className="max-h-[60vh] overflow-y-auto whitespace-pre-wrap border border-ink bg-white p-4 font-sans text-sm leading-relaxed text-ink-soft">
              {text}
            </pre>
          )}
        </DialogBody>
        <DialogFooter>
          <Button variant="outline" onClick={() => void copy()}>
            <Copy aria-hidden="true" />
            {copied ? 'Copied' : 'Copy text'}
          </Button>
          {isCover && folder.files.includes('cover-letter.pdf') && (
            <a
              href={jobFolderFileUrl(folder, 'cover-letter.pdf')}
              target="_blank"
              rel="noopener noreferrer"
              className={buttonClass({ variant: 'outline' })}
            >
              <ArrowSquareOut aria-hidden="true" />
              PDF
            </a>
          )}
          {isCover && (
            <Button onClick={() => void save()} disabled={!dirty || saving}>
              {saving ? <SpinnerGap aria-hidden="true" className="animate-spin" /> : null}
              Save
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
