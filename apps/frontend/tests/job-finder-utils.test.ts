import { describe, expect, it } from 'vitest';
import { parseUrls, ratingTone } from '@/lib/job-finder-utils';

describe('parseUrls', () => {
  it('keeps distinct http(s) links from lines, spaces and commas', () => {
    expect(
      parseUrls(
        'https://a.io/careers\nhttps://b.io/jobs, ftp://c.io  not-a-link https://a.io/careers'
      )
    ).toEqual(['https://a.io/careers', 'https://b.io/jobs']);
  });
});

describe('ratingTone', () => {
  it('maps ratings to the Swiss tone bands', () => {
    expect(ratingTone(9)).toBe('text-success');
    expect(ratingTone(7)).toBe('text-primary');
    expect(ratingTone(5.5)).toBe('text-warning-text');
    expect(ratingTone(3)).toBe('text-steel');
  });
});
