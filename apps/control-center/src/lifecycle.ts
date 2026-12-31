import type { RuntimeRepository } from './runtime-types.ts';

const profile = 'axiom-synthetic-lifecycle-v1';
const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const hash = (v: unknown): v is string => typeof v === 'string' && /^[a-f0-9]{64}$/.test(v);

export function lifecycleSelection(repo: RuntimeRepository, receipt: Record<string, unknown>) {
  const repository = repo.id || repo.repository_id;
  const { id, metadata, content_digest: content } = receipt;
  if (repo.path !== 'synthetic/governance-lifecycle' || !repository || !/^repo_[a-f0-9]{128}$/.test(repository)
      || (repo.repository_id && repo.repository_id !== repository) || receipt.repository_id !== repository
      || typeof id !== 'string' || !/^[a-f0-9]{32}$/.test(id)
      || !object(metadata) || metadata.profile !== profile || metadata.repository_id !== repository
      || !hash(metadata.head_digest) || typeof metadata.finding_id !== 'string'
      || !/^finding:[a-f0-9]{64}$/.test(metadata.finding_id)
      || !object(content) || content.algorithm !== 'sha512'
      || typeof content.value !== 'string' || !/^[a-f0-9]{128}$/.test(content.value)) return null;
  return { repository, id, digest: content.value, head: metadata.head_digest, finding: metadata.finding_id };
}

export type LifecycleSelection = NonNullable<ReturnType<typeof lifecycleSelection>>;

function check(condition: unknown): asserts condition {
  if (!condition) throw new Error('lifecycle_response_invalid');
}
function list(value: unknown) {
  check(Array.isArray(value) && value.length <= 32 && value.every(object));
  return value as Record<string, unknown>[];
}
function choice<T extends string>(value: unknown, values: readonly T[]): T {
  check(typeof value === 'string' && values.some(v => v === value));
  return value as T;
}
function instant(value: unknown) {
  check(typeof value === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(value)
    && new Date(value).toISOString() === value.slice(0, -1) + '.000Z');
  return value;
}

const kinds = ['finding_opened', 'observation_added', 'finding_reopened', 'finding_closed',
  'decision_recorded', 'remediation_recorded', 'exception_recorded'] as const;
const progress = ['planned', 'in_progress', 'completed'] as const;
const decisions = ['approved', 'rejected', 'withdrawal_recorded', 'superseded', 'revoked'] as const;

function originalDecision(disposition: unknown, status: string) {
  const value = choice(disposition, ['approve', 'reject', 'revoke']);
  check((value === 'reject') === (status === 'rejected')
    && (value === 'revoke') === (status === 'withdrawal_recorded'));
  return value;
}

export function validateLifecycle(v: unknown, target: LifecycleSelection) {
  check(object(v) && v.profile === profile && v.environment === 'synthetic' && v.enforcement === 'report_only'
    && v.official_state === false && v.rule === 'GRS-002' && v.finding_id === target.finding
    && v.repository_id === target.repository && v.evidence_id === target.id
    && v.head_digest === target.head && v.digest === target.digest);
  const asOf = instant(v.as_of);
  const state = choice(v.state, ['closed', 'open']);
  const events = list(v.events).map((row, i) => {
    const kind = choice(row.kind, kinds);
    check(row.revision === i + 1 && hash(row.digest) && hash(row.source));
    const recorded = instant(row.recorded_at);
    check(recorded <= asOf);
    const detail = kind === 'remediation_recorded' ? choice(row.detail, progress)
      : ['finding_opened', 'observation_added', 'finding_reopened'].includes(kind)
        ? choice(row.detail, ['pass', 'fail', 'unknown', 'not_evaluated']) : null;
    check(detail === row.detail);
    return { kind, detail, recorded, effective: instant(row.effective_at), digest: row.digest, source: row.source };
  });
  check(events[0]?.kind === 'finding_opened' && events.at(-1)?.digest === target.head
    && new Set(events.map(e => e.digest)).size === events.length);
  const lastChange = events.filter(e => e.kind === 'finding_closed' || e.kind === 'finding_reopened').at(-1);
  check((lastChange?.kind === 'finding_closed') === (state === 'closed'));
  function source(digest: unknown, kind: typeof kinds[number]) {
    check(hash(digest) && events.some(e => e.kind === kind && e.source === digest));
    return digest;
  }
  const decisionRows = list(v.decisions).map(d => {
    const status = choice(d.status, decisions);
    return { status, disposition: originalDecision(d.disposition, status), digest: source(d.digest, 'decision_recorded') };
  });
  const actions = list(v.actions).map(a => {
    const authorization = choice(a.authorization, decisions);
    check(decisionRows.some(d => d.digest === a.decision && d.status === authorization));
    check(typeof a.owner === 'string' && /^[A-Za-z0-9:_.-]{1,128}$/.test(a.owner));
    const digest = source(a.digest, 'remediation_recorded');
    check(events.some(e => e.source === digest && e.detail === a.progress));
    check(typeof a.plan === 'string' && a.plan.length > 0 && a.plan.length <= 512
      && !/[\p{Cc}\p{Cf}\p{Cs}]/u.test(a.plan));
    return { plan: a.plan, owner: a.owner, target: instant(a.target), authorization, progress: choice(a.progress, progress), digest };
  });
  const exceptions = list(v.exceptions).map(e => {
    const start = instant(e.start), end = instant(e.end);
    const status = choice(e.status, ['active', 'scheduled', 'expired', 'rejected', 'revoked', 'withdrawal_recorded']);
    check(start < end && (status !== 'active' || (start <= asOf && asOf < end)));
    return { start, end, status, disposition: originalDecision(e.disposition, status), digest: source(e.digest, 'exception_recorded') };
  });
  const coverage = v.coverage === null ? null : choice(v.coverage, ['full', 'partial', 'none', 'not_applicable']);
  check((exceptions.length > 0) === (coverage !== null));
  check((coverage !== 'full' && coverage !== 'partial') || exceptions.some(e => e.status === 'active'));
  check(new Set(decisionRows.map(d => d.digest)).size === decisionRows.length
    && new Set(exceptions.map(e => e.digest)).size === exceptions.length);
  check(decisionRows.length === events.filter(e => e.kind === 'decision_recorded').length
    && exceptions.length === events.filter(e => e.kind === 'exception_recorded').length
    && (actions.length > 0) === events.some(e => e.kind === 'remediation_recorded'));
  return { asOf, state, events, decisions: decisionRows, actions, coverage, exceptions };
}
