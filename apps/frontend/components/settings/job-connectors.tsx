'use client';

import { useEffect, useState } from 'react';
import { Plugs, Plus, SpinnerGap, Trash } from '@phosphor-icons/react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ToggleSwitch } from '@/components/ui/toggle-switch';
import { fetchConnectors, saveConnectors, type JobConnector } from '@/lib/api/job-finder';

const GROUPS: { kind: JobConnector['kind']; title: string }[] = [
  { kind: 'portal', title: 'Job portals' },
  { kind: 'startup', title: 'Startup boards' },
  { kind: 'careers', title: 'Company career pages' },
  { kind: 'custom', title: 'Your own sources' },
];

/** Settings > Connectors: which job sites Job Finder searches, and saved search links. */
export function JobConnectorsSettings() {
  const [connectors, setConnectors] = useState<JobConnector[] | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [newName, setNewName] = useState('');
  const [newUrl, setNewUrl] = useState('');

  useEffect(() => {
    fetchConnectors()
      .then(setConnectors)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Could not load.'));
  }, []);

  const change = (id: string, patch: Partial<JobConnector>) => {
    setSaved(false);
    setConnectors((list) => list?.map((c) => (c.id === id ? { ...c, ...patch } : c)) ?? null);
  };

  const addCustom = () => {
    const name = newName.trim();
    if (!name) return;
    setSaved(false);
    setConnectors((list) => [
      ...(list ?? []),
      {
        id: `custom-${Date.now().toString(36)}`,
        name,
        kind: 'custom',
        enabled: true,
        url: newUrl.trim(),
        hint: '',
        custom: true,
      },
    ]);
    setNewName('');
    setNewUrl('');
  };

  const remove = (id: string) => {
    setSaved(false);
    setConnectors((list) => list?.filter((c) => c.id !== id) ?? null);
  };

  const save = async () => {
    if (!connectors) return;
    setSaving(true);
    setError(null);
    try {
      setConnectors(await saveConnectors(connectors));
      setSaved(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section id="connectors" className="scroll-mt-8 space-y-6">
      <div className="flex items-center gap-2 border-b border-panel-hover pb-2">
        <Plugs aria-hidden="true" className="w-4 h-4" />
        <h2 className="font-serif text-xl font-bold text-ink text-balance">Job connectors</h2>
      </div>
      <p className="text-sm text-ink-soft">
        Job Finder searches the sources switched on here. Paste a search link from a portal (with
        your filters) to have it read first. Claude reads public pages only: it never signs in to
        your accounts, so pages that need a login are found through web search instead.
      </p>

      {error && <Alert tone="error">{error}</Alert>}
      {!connectors ? (
        <p className="font-mono text-xs uppercase text-steel">Loading…</p>
      ) : (
        GROUPS.map((group) => {
          const items = connectors.filter((c) => c.kind === group.kind);
          if (group.kind !== 'custom' && items.length === 0) return null;
          return (
            <div key={group.kind} className="space-y-3">
              <h3 className="font-mono text-xs font-bold uppercase tracking-wide text-ink-soft">
                {group.title}
              </h3>
              {items.map((c) => (
                <div
                  key={c.id}
                  className="grid gap-3 border border-ink bg-white p-4 shadow-sw-nested md:grid-cols-[16rem_1fr_auto] md:items-center"
                >
                  <ToggleSwitch
                    variant="inline"
                    checked={c.enabled}
                    onCheckedChange={(enabled) => change(c.id, { enabled })}
                    label={c.name}
                  />
                  <Input
                    aria-label={`${c.name} search link`}
                    value={c.url}
                    onChange={(e) => change(c.id, { url: e.target.value })}
                    placeholder={c.hint || 'Optional search or careers link (https://…)'}
                    className="bg-white"
                  />
                  {c.custom ? (
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Remove ${c.name}`}
                      onClick={() => remove(c.id)}
                      className="text-destructive"
                    >
                      <Trash aria-hidden="true" />
                    </Button>
                  ) : (
                    <span aria-hidden="true" />
                  )}
                </div>
              ))}
              {group.kind === 'custom' && (
                <div className="grid gap-3 border border-dashed border-ink p-4 md:grid-cols-[16rem_1fr_auto] md:items-center">
                  <Input
                    aria-label="New source name"
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    placeholder="Name, e.g. Hirist"
                    className="bg-white"
                  />
                  <Input
                    aria-label="New source link"
                    value={newUrl}
                    onChange={(e) => setNewUrl(e.target.value)}
                    placeholder="https://…"
                    className="bg-white"
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={addCustom}
                    disabled={!newName.trim()}
                  >
                    <Plus aria-hidden="true" />
                    Add
                  </Button>
                </div>
              )}
            </div>
          );
        })
      )}

      <div className="flex items-center gap-3">
        <Button type="button" onClick={() => void save()} disabled={!connectors || saving}>
          {saving ? <SpinnerGap aria-hidden="true" className="animate-spin" /> : null}
          Save connectors
        </Button>
        {saved && (
          <span className="font-mono text-xs uppercase tracking-wide text-success">Saved</span>
        )}
      </div>
    </section>
  );
}
