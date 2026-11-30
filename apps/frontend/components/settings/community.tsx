'use client';

import { Info } from '@phosphor-icons/react';
import { CREATOR_CREDIT } from '@/components/common/community-links';
import { APP_VERSION } from '@/lib/config/version';
import { useTranslations } from '@/lib/i18n';

/** Settings used to open with a support ask; this copy has none. */
export function SettingsSupportStrip() {
  return null;
}

/** The bottom of Settings: app name, version and creator credit. */
export function SettingsAbout() {
  const { t } = useTranslations();

  return (
    <section className="space-y-6">
      <div className="flex items-center gap-2 border-b border-panel-hover pb-2">
        <Info aria-hidden="true" className="w-4 h-4" />
        <h2 className="font-serif text-xl font-bold text-ink text-balance">
          {t('community.aboutTitle')}
        </h2>
      </div>

      <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
        <span className="font-bold uppercase text-primary">Job Resume Creator</span>
        <span className="text-steel">v{APP_VERSION}</span>
        <span className="uppercase text-ink-soft">{CREATOR_CREDIT}</span>
      </div>
    </section>
  );
}
