export type ResolveRobotsInput = {
  noindex?: boolean;
  /** Explicit nofollow (404 / private pages); noindex pages follow links by default. */
  follow?: boolean;
};

/**
 * Robots directives — single place only.
 * Preserves historical strings used by SeoHead / SSR.
 */
export function resolveRobots(input: ResolveRobotsInput = {}): string {
  if (input.noindex) return input.follow === false ? 'noindex, nofollow' : 'noindex, follow';
  return 'index, follow, max-image-preview:large';
}
