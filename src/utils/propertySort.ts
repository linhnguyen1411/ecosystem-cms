export function getRecordSortTime(record: { created_at?: string; id?: string }): number {
  const parsed = record.created_at ? new Date(record.created_at).getTime() : Number.NaN;
  if (!Number.isNaN(parsed)) return parsed;
  const match = String(record.id || '').match(/-(\d{10,})$/);
  return match ? Number(match[1]) : 0;
}

export function sortByCreatedAtDesc<T extends { created_at?: string; id?: string }>(items: T[]): T[] {
  return [...items].sort((a, b) => getRecordSortTime(b) - getRecordSortTime(a));
}

/** Newest update first, falling back to creation time (or the id timestamp). */
export function getPropertyRecencyTime(record: {
  updated_at?: string;
  created_at?: string;
  id?: string;
}): number {
  const updated = record.updated_at ? new Date(record.updated_at).getTime() : Number.NaN;
  if (!Number.isNaN(updated)) return updated;
  return getRecordSortTime(record);
}

export function sortByPropertyRecency<T extends { updated_at?: string; created_at?: string; id?: string }>(
  items: T[],
): T[] {
  return [...items].sort((a, b) => getPropertyRecencyTime(b) - getPropertyRecencyTime(a));
}
