'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft } from '@phosphor-icons/react';
import { Alert } from '@/components/ui/alert';
import { buttonClass } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { PageFrame } from '@/components/ui/page-frame';
import { CREATOR_CREDIT } from '@/components/common/community-links';
import { JobBoard, useJobFolders } from '@/components/jobs/job-board';

type Filter = 'all' | 'ready' | 'waiting';

/** Every job the customer applied to, each with its JD, cover letter and resume. */
export default function ApplicationsPage() {
  const { jobs, loading, error, reload } = useJobFolders();
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<Filter>('all');

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return jobs.filter(
      (j) =>
        (filter === 'all' || j.status === filter) &&
        (!q || `${j.role} ${j.company}`.toLowerCase().includes(q))
    );
  }, [jobs, query, filter]);

  return (
    <PageFrame width="wide">
      <header className="border-b border-ink p-8 md:p-12">
        <Link
          href="/dashboard"
          className={buttonClass({ variant: 'outline', size: 'sm', className: 'mb-8' })}
        >
          <ArrowLeft aria-hidden="true" />
          Dashboard
        </Link>
        <h1 className="font-serif text-4xl font-bold uppercase leading-none tracking-tight text-ink md:text-5xl">
          All applications
        </h1>
        <p className="mt-4 font-mono text-sm font-bold uppercase tracking-wide text-steel">
          {'// '}
          {loading ? 'Loading' : `${jobs.length} jobs applied`}
        </p>
      </header>

      <section aria-label="Applications" className="p-6 md:p-8">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <div role="group" aria-label="Filter" className="flex border border-ink">
            {(['all', 'ready', 'waiting'] as Filter[]).map((f) => (
              <button
                key={f}
                type="button"
                aria-pressed={filter === f}
                onClick={() => setFilter(f)}
                className={
                  filter === f
                    ? 'bg-ink px-3 py-1 font-mono text-xs uppercase tracking-wide text-white'
                    : 'bg-white px-3 py-1 font-mono text-xs uppercase tracking-wide text-ink hover:bg-panel focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary'
                }
              >
                {f === 'waiting' ? 'In progress' : f}
              </button>
            ))}
          </div>
          <Input
            aria-label="Search applications"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search role or company"
            className="max-w-xs bg-white"
          />
        </div>
        {error && <Alert tone="error">{error}</Alert>}
        {loading ? (
          <p className="font-mono text-sm uppercase text-steel">Loading…</p>
        ) : shown.length === 0 ? (
          <p className="border border-dashed border-ink p-12 text-center text-sm text-ink-soft">
            {jobs.length === 0 ? 'No applications yet.' : 'Nothing matches that search.'}
          </p>
        ) : (
          <JobBoard jobs={shown} onChanged={() => void reload()} />
        )}
      </section>

      <footer className="border-t border-ink px-6 py-3 font-mono text-xs uppercase tracking-wide text-steel">
        {CREATOR_CREDIT}
      </footer>
    </PageFrame>
  );
}
