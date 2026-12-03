export type Tone = 'good' | 'bad' | 'warn' | 'neutral' | 'info';
export interface StatusPresentation { label: string; tone: Tone }

/** Display labels only. No policy, freshness or release decision is calculated here. */
export function resultStatus(value: string | null | undefined): StatusPresentation {
  switch (value?.toLowerCase()) {
    case 'pass': return { label: 'PASS', tone: 'good' };
    case 'fail': return { label: 'FAIL', tone: 'bad' };
    case 'findings': return { label: 'Befunde', tone: 'warn' };
    case 'not_evaluated': return { label: 'Nicht bewertet', tone: 'neutral' };
    case 'not_run': return { label: 'Nicht ausgeführt', tone: 'neutral' };
    case 'unknown': return { label: 'Unbekannt', tone: 'neutral' };
    case undefined: case null: case '': return { label: 'Nicht erfasst', tone: 'neutral' };
    default: return { label: value!, tone: 'neutral' };
  }
}

export function measuredStatus(value: string): StatusPresentation {
  const labels: Record<string, StatusPresentation> = {
    measured: { label: 'Technisch belegt', tone: 'good' },
    partial: { label: 'Teilweise belegt', tone: 'warn' },
    findings: { label: 'Befunde offen', tone: 'bad' },
    gap: { label: 'Nachweis fehlt', tone: 'warn' },
  };
  return labels[value] || { label: value || 'Nicht erfasst', tone: 'neutral' };
}

export function trustLabel(value?: string | null): string {
  const labels: Record<string, string> = {
    unverified: 'Nicht verifiziert',
    integrity_verified: 'Integrität verifiziert',
    provenance_verified: 'Herkunft verifiziert',
    attested: 'Kryptografisch attestiert',
  };
  return value ? labels[value] || value : 'Nicht erfasst';
}

export function dateTime(value?: string | null): string {
  if (!value) return 'Nicht erfasst';
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return 'Zeitpunkt nicht lesbar';
  return new Intl.DateTimeFormat('de-DE', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Berlin' }).format(date) + ' · Berlin';
}

export function safeSourceUrl(value?: string | null): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password ? url.href : null;
  } catch { return null; }
}

export interface Route { repositoryId: string | null; section: 'results' | 'controls'; controlId: string | null }

export function parseRoute(hash: string): Route {
  const empty: Route = { repositoryId: null, section: 'results', controlId: null };
  try {
    const parts = hash.replace(/^#\/?/, '').split('/');
    if (parts[0] !== 'repository' || !parts[1]) return empty;
    const repositoryId = decodeURIComponent(parts[1]);
    if (repositoryId.split('/').length !== 2) return empty;
    return { repositoryId, section: parts[2] === 'controls' ? 'controls' : 'results', controlId: parts[2] === 'controls' && parts[3] ? decodeURIComponent(parts[3]) : null };
  } catch { return empty; }
}

export function routeHash(route: Route): string {
  if (!route.repositoryId) return '#repositories';
  return `#repository/${encodeURIComponent(route.repositoryId)}/${route.section}`
    + (route.section === 'controls' && route.controlId ? `/${encodeURIComponent(route.controlId)}` : '');
}
