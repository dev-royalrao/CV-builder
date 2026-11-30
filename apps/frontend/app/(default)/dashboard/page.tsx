'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  ArrowRight,
  Gear,
  MagnifyingGlass,
  NotePencil,
  SpinnerGap,
  UserCircle,
} from '@phosphor-icons/react';
import { Alert } from '@/components/ui/alert';
import { Button, buttonClass } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { PageFrame } from '@/components/ui/page-frame';
import { Textarea } from '@/components/ui/textarea';
import { CREATOR_CREDIT } from '@/components/common/community-links';
import { AccountButton } from '@/components/auth/account-button';
import { JobBoard, useJobFolders } from '@/components/jobs/job-board';
import { fetchMe, type SiteFeatures } from '@/lib/api/auth';
import { fetchResumeList } from '@/lib/api/resume';
import { createJobFolder } from '@/lib/api/job-folders';

const RECENT_COUNT = 4;

const stopEnter = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
  if (e.key === 'Enter') e.stopPropagation();
};

export default function DashboardPage() {
  const router = useRouter();
  const { jobs, loading, error, reload } = useJobFolders();
  const [masterId, setMasterId] = useState<string | null>(null);
  const [features, setFeatures] = useState<SiteFeatures | null>(null);

  const [jd, setJd] = useState('');
  const [link, setLink] = useState('');
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);
  const [justAdded, setJustAdded] = useState(false);

  useEffect(() => {
    fetchMe()
      .then((me) => {
        // The admin has no resumes; their home is the admin dashboard.
        if (me.user?.role === 'admin') router.replace('/admin');
        setFeatures(me.features ?? null);
      })
      .catch(() => setFeatures(null));
    fetchResumeList(true)
      .then((list) => {
        const master = list.find((r) => r.is_default_master) ?? list.find((r) => r.is_master);
        setMasterId(master?.resume_id ?? null);
      })
      .catch(() => setMasterId(null));
  }, [router]);

  const ready = jobs.filter((j) => j.status === 'ready').length;
  const writing = jobs.filter((j) => j.run_status === 'running').length;
  const on = (key: keyof SiteFeatures) => features?.[key] !== false;

  const handleAdd = async () => {
    setAddError(null);
    setAdding(true);
    try {
      await createJobFolder(jd, link);
      setJd('');
      setLink('');
      setJustAdded(true);
      await reload();
    } catch (e) {
      setAddError(e instanceof Error ? e.message : 'Could not save the job.');
    } finally {
      setAdding(false);
    }
  };

  const canAdd = (jd.trim().length > 0 || link.trim().length > 0) && !adding;

  return (
    <PageFrame>
      <header className="flex flex-wrap items-end justify-between gap-6 border-b border-ink p-8 md:p-12">
        <div>
          <h1 className="font-serif text-4xl font-bold uppercase leading-none tracking-tight text-ink md:text-5xl">
            Job Applications
          </h1>
          <p className="mt-4 font-mono text-sm font-bold uppercase tracking-wide text-steel">
            {'// '}
            {CREATOR_CREDIT}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {on('job_finder') && (
            <Link href="/job-finder" className={buttonClass({ variant: 'default' })}>
              <MagnifyingGlass aria-hidden="true" />
              Job Finder
            </Link>
          )}
          {on('resume_maker') && (
            <Link href="/resume-wizard" className={buttonClass({ variant: 'outline' })}>
              <NotePencil aria-hidden="true" />
              Resume maker
            </Link>
          )}
          {masterId && (
            <Link href={`/resumes/${masterId}`} className={buttonClass({ variant: 'outline' })}>
              <UserCircle aria-hidden="true" />
              Master resume
            </Link>
          )}
          <Link href="/settings" className={buttonClass({ variant: 'warning' })}>
            <Gear aria-hidden="true" />
            Settings
          </Link>
          <AccountButton />
        </div>
      </header>

      {/* At a glance */}
      <section aria-label="Your numbers" className="grid grid-cols-3 border-b border-ink">
        {[
          { label: 'Jobs applied', value: jobs.length },
          { label: 'Ready', value: ready },
          { label: 'Being written', value: writing },
        ].map((stat, i) => (
          <div key={stat.label} className={i < 2 ? 'border-r border-ink p-6 md:p-8' : 'p-6 md:p-8'}>
            <p className="font-mono text-xs font-bold uppercase tracking-wide text-steel">
              {stat.label}
            </p>
            <p className="mt-2 font-serif text-4xl font-bold leading-none text-ink">
              {loading ? '–' : stat.value}
            </p>
          </div>
        ))}
      </section>

      {on('new_jobs') && (
        <section aria-labelledby="add-job" className="border-b border-ink p-6 md:p-8">
          <h2 id="add-job" className="font-serif text-2xl font-bold text-ink">
            Add a job
          </h2>
          <p className="mt-1 text-sm text-ink-soft">
            Paste the job description, the job link, or both. We read it, work out the company and
            role, and write a resume and cover letter tailored to that job.
          </p>
          <div className="mt-6 grid gap-4 md:grid-cols-[2fr_1fr]">
            <div className="space-y-2">
              <Label htmlFor="jd-input">Job description</Label>
              <Textarea
                id="jd-input"
                value={jd}
                onChange={(e) => setJd(e.target.value)}
                onKeyDown={stopEnter}
                rows={7}
                placeholder="Paste the full job description here…"
                className="min-h-40 bg-white"
              />
            </div>
            <div className="flex flex-col gap-4">
              <div className="space-y-2">
                <Label htmlFor="link-input">Job link</Label>
                <Input
                  id="link-input"
                  type="url"
                  inputMode="url"
                  value={link}
                  onChange={(e) => setLink(e.target.value)}
                  placeholder="https://company.com/careers/…"
                  className="bg-white"
                />
              </div>
              <Button onClick={() => void handleAdd()} disabled={!canAdd} className="w-full">
                {adding ? <SpinnerGap aria-hidden="true" className="animate-spin" /> : null}
                {adding ? 'Saving…' : 'Add job'}
              </Button>
              <p className="font-mono text-xs uppercase tracking-wide text-steel">
                Ready in a minute or two
              </p>
            </div>
          </div>
          {addError && (
            <Alert tone="error" className="mt-4">
              {addError}
            </Alert>
          )}
          {justAdded && !addError && (
            <Alert tone="success" className="mt-4">
              Saved. Your resume and cover letter are being written now; the card below updates by
              itself when they are ready.
            </Alert>
          )}
        </section>
      )}

      <section aria-labelledby="recent-heading" className="p-6 md:p-8">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <h2 id="recent-heading" className="font-serif text-2xl font-bold text-ink">
            Recent applications
          </h2>
          {jobs.length > 0 && (
            <Link href="/applications" className={buttonClass({ variant: 'outline', size: 'sm' })}>
              View all {jobs.length}
              <ArrowRight aria-hidden="true" />
            </Link>
          )}
        </div>
        {error && <Alert tone="error">{error}</Alert>}
        {loading ? (
          <p className="font-mono text-sm uppercase text-steel">Loading…</p>
        ) : jobs.length === 0 ? (
          <div className="border border-dashed border-ink p-12 text-center">
            <p className="font-serif text-xl font-bold text-ink">No applications yet</p>
            <p className="mt-2 text-sm text-ink-soft">
              Add a job above. Each one gets its own resume, cover letter and job description.
            </p>
          </div>
        ) : (
          <JobBoard jobs={jobs.slice(0, RECENT_COUNT)} onChanged={() => void reload()} />
        )}
      </section>

      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-ink px-6 py-3 font-mono text-xs uppercase tracking-wide">
        <span className="font-bold text-primary">Job Resume Creator</span>
        <span className="text-steel">{CREATOR_CREDIT}</span>
      </footer>
    </PageFrame>
  );
}
