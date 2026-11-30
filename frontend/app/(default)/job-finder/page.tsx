'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  ArrowLeft,
  ArrowSquareOut,
  Briefcase,
  Link as LinkIcon,
  MagnifyingGlass,
  Plugs,
  SpinnerGap,
  Stop,
  X,
} from '@phosphor-icons/react';
import { Alert } from '@/components/ui/alert';
import { Button, buttonClass } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { PageFrame } from '@/components/ui/page-frame';
import { StatusIndicator } from '@/components/ui/status-indicator';
import { Textarea } from '@/components/ui/textarea';
import { CREATOR_CREDIT } from '@/components/common/community-links';
import {
  applyToFoundJob,
  clearFoundJobs,
  dismissFoundJob,
  fetchJobFinder,
  startJobSearch,
  startUrlScan,
  stopRun,
  type AgentRun,
  type FoundJob,
  type JobFinderState,
} from '@/lib/api/job-finder';
import { cn } from '@/lib/utils';
import { parseUrls, ratingTone } from '@/lib/job-finder-utils';

const POLL_MS = 4000;
const MAX_SCAN_URLS = 20;
type Filter = 'all' | 'search' | 'scan' | 'applied';

const FILTERS: { id: Filter; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'search', label: 'From search' },
  { id: 'scan', label: 'From links' },
  { id: 'applied', label: 'Applied' },
];

const stopEnter = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
  if (e.key === 'Enter') e.stopPropagation();
};

const minutesSince = (iso: string | null) => {
  if (!iso) return 0;
  return Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
};

export default function JobFinderPage() {
  const [state, setState] = useState<JobFinderState | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [focus, setFocus] = useState('');
  const [urlsText, setUrlsText] = useState('');
  const [starting, setStarting] = useState<'search' | 'scan' | null>(null);
  const [applyingId, setApplyingId] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>('all');
  const [minRating, setMinRating] = useState(0);

  const load = useCallback(async () => {
    try {
      setState(await fetchJobFinder());
      setLoadError(null);
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : 'Could not load Job Finder.');
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const busy = state?.search_run?.status === 'running' || state?.scan_run?.status === 'running';

  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(timer);
  }, [busy, load]);

  const urls = useMemo(() => parseUrls(urlsText), [urlsText]);

  const jobs = useMemo(() => {
    const all = state?.jobs ?? [];
    return all.filter((j) => {
      if (j.rating < minRating) return false;
      if (filter === 'applied') return j.status === 'applied';
      if (filter === 'search' || filter === 'scan') return j.origin === filter;
      return true;
    });
  }, [state, filter, minRating]);

  const run = async (kind: 'search' | 'scan') => {
    setActionError(null);
    setStarting(kind);
    try {
      if (kind === 'search') await startJobSearch(focus);
      else await startUrlScan(urls.slice(0, MAX_SCAN_URLS));
      await load();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : 'Could not start.');
    } finally {
      setStarting(null);
    }
  };

  const apply = async (job: FoundJob) => {
    // Open the apply page inside the click, so the browser does not block it.
    window.open(job.apply_url || job.url, '_blank', 'noopener,noreferrer');
    setActionError(null);
    setApplyingId(job.id);
    try {
      await applyToFoundJob(job.id);
      await load();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : 'Could not start the application.');
    } finally {
      setApplyingId(null);
    }
  };

  const dismiss = async (job: FoundJob) => {
    try {
      await dismissFoundJob(job.id);
      await load();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : 'Could not hide the job.');
    }
  };

  const stop = async (r: AgentRun) => {
    try {
      await stopRun(r.id);
      await load();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : 'Could not stop it.');
    }
  };

  const clear = async () => {
    try {
      await clearFoundJobs();
      await load();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : 'Could not clear the list.');
    }
  };

  const noClaude = state && !state.claude_available;

  return (
    <PageFrame>
      <header className="flex flex-wrap items-end justify-between gap-6 border-b border-ink p-8 md:p-12">
        <div>
          <Link
            href="/dashboard"
            className={buttonClass({ variant: 'outline', size: 'sm', className: 'mb-8' })}
          >
            <ArrowLeft aria-hidden="true" />
            Job applications
          </Link>
          <h1 className="font-serif text-4xl font-bold uppercase leading-none tracking-tight text-ink md:text-5xl">
            Job Finder
          </h1>
          <p className="mt-4 font-mono text-sm font-bold uppercase tracking-wide text-steel">
            {'// '}
            {CREATOR_CREDIT}
          </p>
        </div>
        <Link href="/settings#connectors" className={buttonClass({ variant: 'outline' })}>
          <Plugs aria-hidden="true" />
          Connectors ({state?.connectors_enabled ?? 0})
        </Link>
      </header>

      {noClaude && (
        <div className="border-b border-ink p-6">
          <Alert tone="error">
            Claude Code was not found on this Mac. Open the Claude app once (it installs Claude
            Code), then reload this page.
          </Alert>
        </div>
      )}
      {(loadError || actionError) && (
        <div className="border-b border-ink p-6">
          <Alert tone="error">{actionError ?? loadError}</Alert>
        </div>
      )}

      <div className="grid border-b border-ink md:grid-cols-2">
        {/* Search online */}
        <section
          aria-labelledby="search-heading"
          className="border-b border-ink p-6 md:border-b-0 md:border-r md:p-8"
        >
          <h2 id="search-heading" className="font-serif text-2xl font-bold text-ink">
            Find jobs online
          </h2>
          <p className="mt-1 text-sm text-ink-soft">
            Claude reads your master resume, searches LinkedIn, Naukri, Indeed, startup boards and
            career pages for every role you can do, and rates each one out of 10.
          </p>
          <div className="mt-6 space-y-2">
            <Label htmlFor="focus-input">Focus (optional)</Label>
            <Input
              id="focus-input"
              value={focus}
              onChange={(e) => setFocus(e.target.value)}
              placeholder="e.g. remote only, fintech, Bengaluru, 15+ LPA"
              className="bg-white"
            />
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button
              onClick={() => void run('search')}
              disabled={
                Boolean(noClaude) || starting !== null || state?.search_run?.status === 'running'
              }
            >
              {starting === 'search' ? (
                <SpinnerGap aria-hidden="true" className="animate-spin" />
              ) : (
                <MagnifyingGlass aria-hidden="true" />
              )}
              Find jobs
            </Button>
          </div>
          <RunStatus run={state?.search_run ?? null} onStop={stop} />
        </section>

        {/* Scan links */}
        <section aria-labelledby="scan-heading" className="p-6 md:p-8">
          <h2 id="scan-heading" className="font-serif text-2xl font-bold text-ink">
            Scan company or job links
          </h2>
          <p className="mt-1 text-sm text-ink-soft">
            Paste company websites, career pages or job links, one per line. Claude reads them and
            lists the best openings for you.
          </p>
          <div className="mt-6 space-y-2">
            <Label htmlFor="urls-input">Links</Label>
            <Textarea
              id="urls-input"
              value={urlsText}
              onChange={(e) => setUrlsText(e.target.value)}
              onKeyDown={stopEnter}
              rows={4}
              placeholder={'https://company.com/careers\nhttps://jobs.lever.co/company'}
              className="bg-white"
            />
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button
              onClick={() => void run('scan')}
              disabled={
                Boolean(noClaude) ||
                urls.length === 0 ||
                starting !== null ||
                state?.scan_run?.status === 'running'
              }
            >
              {starting === 'scan' ? (
                <SpinnerGap aria-hidden="true" className="animate-spin" />
              ) : (
                <LinkIcon aria-hidden="true" />
              )}
              Scan{' '}
              {urls.length
                ? `${Math.min(urls.length, MAX_SCAN_URLS)} link${urls.length > 1 ? 's' : ''}`
                : 'links'}
            </Button>
          </div>
          <RunStatus run={state?.scan_run ?? null} onStop={stop} />
        </section>
      </div>

      {/* Results */}
      <section aria-labelledby="results-heading" className="p-6 md:p-8">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <h2 id="results-heading" className="font-serif text-2xl font-bold text-ink">
            Matches{' '}
            <span className="font-mono text-base font-normal text-steel">({jobs.length})</span>
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label="Filter jobs" className="flex border border-ink">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  aria-pressed={filter === f.id}
                  onClick={() => setFilter(f.id)}
                  className={cn(
                    'px-3 py-1 font-mono text-xs uppercase tracking-wide focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                    filter === f.id ? 'bg-ink text-white' : 'bg-white text-ink hover:bg-panel'
                  )}
                >
                  {f.label}
                </button>
              ))}
            </div>
            <label className="flex items-center gap-2 font-mono text-xs uppercase text-ink-soft">
              Min rating
              <select
                value={minRating}
                onChange={(e) => setMinRating(Number(e.target.value))}
                className="border border-ink bg-white px-2 py-1 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                {[0, 5, 6, 7, 8, 9].map((n) => (
                  <option key={n} value={n}>
                    {n === 0 ? 'Any' : `${n}+`}
                  </option>
                ))}
              </select>
            </label>
            {(state?.jobs.length ?? 0) > 0 && (
              <Button variant="ghost" size="sm" onClick={() => void clear()}>
                Clear list
              </Button>
            )}
          </div>
        </div>

        {!state ? (
          <p className="font-mono text-sm uppercase text-steel">Loading…</p>
        ) : jobs.length === 0 ? (
          <div className="border border-dashed border-ink p-12 text-center">
            <Briefcase aria-hidden="true" className="mx-auto size-8 text-steel" />
            <p className="mt-3 font-serif text-xl font-bold text-ink">
              {busy ? 'Looking for jobs…' : 'No matches yet'}
            </p>
            <p className="mt-2 text-sm text-ink-soft">
              {busy
                ? 'Results appear here as Claude finds them. A full search takes about 5 to 15 minutes.'
                : 'Click Find jobs, or scan a few company links.'}
            </p>
          </div>
        ) : (
          <ul className="space-y-4">
            {jobs.map((job) => (
              <JobRow
                key={job.id}
                job={job}
                applying={applyingId === job.id}
                disabled={Boolean(noClaude)}
                onApply={() => void apply(job)}
                onDismiss={() => void dismiss(job)}
              />
            ))}
          </ul>
        )}
      </section>

      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-ink px-6 py-3 font-mono text-xs uppercase tracking-wide">
        <span className="font-bold text-primary">Job Resume Creator</span>
        <span className="text-steel">{CREATOR_CREDIT}</span>
      </footer>
    </PageFrame>
  );
}

function RunStatus({ run, onStop }: { run: AgentRun | null; onStop: (r: AgentRun) => void }) {
  if (!run) return null;
  if (run.status === 'running') {
    return (
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <SpinnerGap aria-hidden="true" className="size-4 animate-spin text-primary" />
        <StatusIndicator tone="active">
          Claude is working · {minutesSince(run.started_at)} min
        </StatusIndicator>
        <Button variant="ghost" size="sm" onClick={() => onStop(run)}>
          <Stop aria-hidden="true" />
          Stop
        </Button>
      </div>
    );
  }
  return (
    <div className="mt-4">
      {run.status === 'done' ? (
        <StatusIndicator tone="ready" live={false}>
          Finished {minutesSince(run.finished_at)} min ago
        </StatusIndicator>
      ) : (
        <StatusIndicator tone="error" live={false}>
          {run.message || 'Stopped with an error'}
        </StatusIndicator>
      )}
    </div>
  );
}

function JobRow({
  job,
  applying,
  disabled,
  onApply,
  onDismiss,
}: {
  job: FoundJob;
  applying: boolean;
  disabled: boolean;
  onApply: () => void;
  onDismiss: () => void;
}) {
  const applied = job.status === 'applied';
  const meta = [job.location, job.work_mode, job.experience, job.salary, job.source, job.posted]
    .filter(Boolean)
    .join(' · ');

  return (
    <li className="grid gap-4 border border-ink bg-white p-4 shadow-sw-nested md:grid-cols-[6rem_1fr_auto] md:p-6">
      <div className="flex items-baseline gap-1 md:flex-col md:items-center md:justify-center md:border-r md:border-panel-hover md:pr-4">
        <span
          className={cn('font-serif text-4xl font-bold leading-none', ratingTone(job.rating))}
          aria-label={`Rating ${job.rating} out of 10`}
        >
          {job.rating.toFixed(1)}
        </span>
        <span className="font-mono text-xs uppercase text-steel">/ 10</span>
      </div>

      <div className="min-w-0">
        <h3 className="font-serif text-xl font-bold leading-tight text-ink text-balance">
          {job.title}
        </h3>
        <p className="mt-1 font-mono text-sm font-bold uppercase tracking-wide text-ink-soft">
          {job.company}
        </p>
        {meta && <p className="mt-1 text-xs text-steel">{meta}</p>}
        {job.rating_reason && (
          <p className="mt-3 text-sm text-ink-soft text-pretty">{job.rating_reason}</p>
        )}
        {(job.matched_skills.length > 0 || job.missing_skills.length > 0) && (
          <ul className="mt-3 flex flex-wrap gap-2" aria-label="Skills">
            {job.matched_skills.slice(0, 8).map((s) => (
              <li
                key={`m-${s}`}
                className="border border-success bg-success-tint px-2 py-1 font-mono text-xs text-ink"
              >
                {s}
              </li>
            ))}
            {job.missing_skills.slice(0, 5).map((s) => (
              <li
                key={`x-${s}`}
                className="border border-panel-hover bg-paper px-2 py-1 font-mono text-xs text-steel line-through"
                title="Not on your resume"
              >
                {s}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="flex flex-row flex-wrap items-start gap-2 md:flex-col md:items-stretch">
        {applied ? (
          <>
            <StatusIndicator tone="ready" live={false}>
              Applied
            </StatusIndicator>
            <Link href="/dashboard" className={buttonClass({ variant: 'outline', size: 'sm' })}>
              Resume &amp; cover
            </Link>
            <a
              href={job.apply_url || job.url}
              target="_blank"
              rel="noopener noreferrer"
              className={buttonClass({ variant: 'ghost', size: 'sm' })}
            >
              <ArrowSquareOut aria-hidden="true" />
              Apply page
            </a>
          </>
        ) : (
          <>
            <Button onClick={onApply} disabled={applying || disabled}>
              {applying ? <SpinnerGap aria-hidden="true" className="animate-spin" /> : null}
              Apply
            </Button>
            <a
              href={job.url}
              target="_blank"
              rel="noopener noreferrer"
              className={buttonClass({ variant: 'outline', size: 'sm' })}
            >
              <ArrowSquareOut aria-hidden="true" />
              View post
            </a>
            <Button variant="ghost" size="sm" onClick={onDismiss}>
              <X aria-hidden="true" />
              Hide
            </Button>
          </>
        )}
      </div>
    </li>
  );
}
