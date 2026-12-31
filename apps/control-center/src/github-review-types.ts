export const reviewLabels = {
  COMMENTED: 'Kommentiert', CHANGES_REQUESTED: 'Änderungen angefordert',
  APPROVED: 'Zugestimmt', DISMISSED: 'Zurückgenommen', PENDING: 'Ausstehend',
};
export const reviewLifetimeMs = 13 * 60 * 1000;

type Row = {
  number: number; head: string; base: string; draft: boolean;
  states: Partial<Record<keyof typeof reviewLabels, number>>; participants: number;
};
export type GitHubReviewSnapshot = {
  repository_id: string; checked_at: string; partial: boolean; rows: Row[];
};

const record = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const exact = (v: Record<string, unknown>, keys: string[]) => Object.keys(v).length === keys.length && keys.every(k => Object.hasOwn(v, k));
const sha = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{40}$/.test(v) && !/^0+$/.test(v);
const count = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0 && v <= 1000;
const invalid = (): never => { throw new Error('Ungültiger GitHub-Prüfstand.'); };

export function validateGitHubReviews(input: unknown, repository: string, now = Date.now()): GitHubReviewSnapshot {
  if (!record(input) || !exact(input, ['repository_id', 'checked_at', 'partial', 'rows'])
      || !repository || input.repository_id !== repository || typeof input.partial !== 'boolean'
      || !Array.isArray(input.rows) || input.rows.length > 5 || typeof input.checked_at !== 'string'
      || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(input.checked_at)) return invalid();
  const checked = Date.parse(input.checked_at);
  if (!Number.isFinite(checked) || new Date(checked).toISOString().slice(0, 19) !== input.checked_at.slice(0, 19)
      || checked > now || now - checked >= reviewLifetimeMs) return invalid();
  const ids = new Set<number>();
  for (const row of input.rows) {
    if (!record(row) || !exact(row, ['number', 'head', 'base', 'draft', 'states', 'participants'])
        || typeof row.number !== 'number' || !Number.isSafeInteger(row.number) || row.number < 1 || ids.has(row.number)
        || !sha(row.head) || !sha(row.base) || typeof row.draft !== 'boolean'
        || !record(row.states) || !count(row.participants)) return invalid();
    ids.add(row.number);
    let total = 0;
    for (const [state, events] of Object.entries(row.states)) {
      if (!Object.hasOwn(reviewLabels, state) || !count(events) || events === 0) return invalid();
      total += events;
    }
    const approvals = row.states.APPROVED ?? 0;
    if (total > 1000 || !count(approvals) || row.participants > approvals) return invalid();
  }
  return input as GitHubReviewSnapshot;
}
