import { parseRoute, routeHash } from './presentation.ts';

const routeKey = 'axiom.control-center.login-route';

/** Only an application hash can survive login. Never store URLs, identity or tokens. */
export function canonicalLoginHash(hash: string): string {
  if (hash === '#runtime') return hash;
  const route = parseRoute(hash);
  if (!route.repositoryId || !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(route.repositoryId)
    || (route.controlId !== null && !/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(route.controlId))) return '#repositories';
  return routeHash(route);
}

export function rememberLoginRoute(storage: Pick<Storage, 'getItem' | 'setItem'>, hash: string): void {
  const canonical = canonicalLoginHash(hash);
  // A failed callback lands on '/'. Preserve the validated destination for a retry.
  const previous = storage.getItem(routeKey);
  if (canonical === '#repositories' && previous && previous === canonicalLoginHash(previous)) return;
  storage.setItem(routeKey, canonical);
}

export function takeLoginRoute(storage: Pick<Storage, 'getItem' | 'removeItem'>): string | null {
  const saved = storage.getItem(routeKey);
  storage.removeItem(routeKey);
  return saved && saved === canonicalLoginHash(saved) ? saved : null;
}

export function loginErrorMessage(search: string): string | null {
  const code = new URLSearchParams(search).get('auth_error');
  if (code === null) return null;
  return code === 'login_unavailable'
    ? 'Der Anmeldedienst ist derzeit nicht erreichbar. Bitte versuche es erneut.'
    : 'Die Anmeldung konnte nicht bestätigt werden. Bitte starte die Anmeldung erneut.';
}

/** Every request is bound to the session that mounted its workspace. */
export interface SessionScope {
  isCurrent: () => boolean;
  unauthorized: () => void;
}
