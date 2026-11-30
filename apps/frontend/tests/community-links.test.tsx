import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { CommunityLinks, type CommunityLinksVariant } from '@/components/common/community-links';

const VARIANTS: CommunityLinksVariant[] = ['hero', 'strip', 'builder', 'settings', 'about'];

describe('CommunityLinks (creator credit)', () => {
  it.each(VARIANTS)('shows only the creator credit in %s', (variant) => {
    const { container, unmount } = render(<CommunityLinks variant={variant} />);
    expect(screen.getByText('Created by royal-rao')).toBeTruthy();
    expect(container.querySelectorAll('a')).toHaveLength(0);
    unmount();
  });
});
