'use client';

import type { ReactNode } from 'react';
import { DiscordLogo, HandHeart, UserPlus, UsersThree } from '@phosphor-icons/react';
import { BrandIcon } from '@/components/ui/brand-icon';
import { COMMUNITY_LINKS, type CommunityLinkId } from '@/lib/constants/community-links';
import { cn } from '@/lib/utils';

/**
 * The same marks everywhere: Star is the monochrome GitHub mark, Follow a person-plus,
 * Sponsor a hand holding a heart (the plain Heart and Star icons are banned by the Swiss
 * guard as decorative; these are the functional stand-ins).
 */
const ICONS: Record<CommunityLinkId, ReactNode> = {
  follow: <UserPlus aria-hidden="true" className="size-4 shrink-0" />,
  star: <BrandIcon name="github" className="size-4 shrink-0" />,
  sponsor: <HandHeart aria-hidden="true" className="size-4 shrink-0" />,
  contributors: <UsersThree aria-hidden="true" className="size-4 shrink-0" />,
  discord: <DiscordLogo aria-hidden="true" className="size-4 shrink-0" />,
};

export type CommunityLinksVariant = 'hero' | 'strip' | 'builder' | 'settings' | 'about';

/** One external community link: icon, label, always a new tab. */
export function CommunityLink({
  id,
  className,
  title,
  children,
}: {
  id: CommunityLinkId;
  className?: string;
  title?: string;
  children: ReactNode;
}) {
  return (
    <a
      href={COMMUNITY_LINKS[id]}
      target="_blank"
      rel="noopener noreferrer"
      title={title}
      className={className}
    >
      {ICONS[id]}
      {children}
    </a>
  );
}

/** Where the community links used to be: the creator credit. */
export const CREATOR_CREDIT = 'Created by royal-rao';

export function CommunityLinks({
  variant,
  className,
}: {
  variant: CommunityLinksVariant;
  className?: string;
}) {
  return (
    <p
      className={cn(
        'font-mono text-xs uppercase tracking-wide',
        variant === 'builder' ? 'px-2 text-ink-soft' : 'text-steel',
        className
      )}
    >
      {CREATOR_CREDIT}
    </p>
  );
}
