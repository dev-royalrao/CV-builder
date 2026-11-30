/** Rating colour: green apply-now, blue strong, orange stretch, steel weak. */
export function ratingTone(rating: number): string {
  if (rating >= 8) return 'text-success';
  if (rating >= 6.5) return 'text-primary';
  if (rating >= 5) return 'text-warning-text';
  return 'text-steel';
}

/** Distinct http(s) links from text with one link per line (or separated by spaces/commas). */
export function parseUrls(text: string): string[] {
  return Array.from(
    new Set(
      text
        .split(/[\s,]+/)
        .map((u) => u.trim())
        .filter((u) => /^https?:\/\/\S+\.\S+/i.test(u))
    )
  );
}
