import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, ApiError } from './api.ts';
import { rememberLoginRoute, takeLoginRoute } from './session.ts';
import type { SessionScope } from './session.ts';
import type { SessionResponse } from './types.ts';

type State = ({ kind: 'checking' | 'logging_out' }
  | { kind: 'ready'; session: SessionResponse }
  | { kind: 'signed_out'; reason: 'expired' | 'logged_out' }
  | { kind: 'error' | 'logout_failed'; error: Error }) & { generation: number };

const asError = (error: unknown) => error instanceof Error ? error : new Error('Der Anmeldestatus konnte nicht geprüft werden.');

export function useSession() {
  const [state, setState] = useState<State>({ kind: 'checking', generation: 0 });
  const current = useRef(state);
  const generation = useRef(0);
  const request = useRef<AbortController | null>(null);
  const channel = useRef<BroadcastChannel | null>(null);

  const publish = useCallback((next: State) => { current.current = next; setState(next); }, []);
  const begin = useCallback(() => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    return { controller, id: ++generation.current };
  }, []);

  const invalidate = useCallback((reason: 'expired' | 'logged_out') => {
    const { id } = begin();
    publish({ kind: 'signed_out', reason, generation: id });
  }, [begin, publish]);

  const check = useCallback(async () => {
    const { controller, id } = begin();
    publish({ kind: 'checking', generation: id });
    try {
      const session = await api.session(controller.signal);
      if (controller.signal.aborted || generation.current !== id) return;
      if (session.authenticated && Date.parse(session.expires_at) <= Date.now()) {
        publish({ kind: 'signed_out', reason: 'expired', generation: id });
        return;
      }
      if (session.authenticated) {
        try {
          const destination = takeLoginRoute(window.sessionStorage);
          if (destination && (!window.location.hash || window.location.hash === '#repositories')) {
            window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}${destination}`);
          }
        } catch { /* Login remains usable when sessionStorage is unavailable. */ }
      }
      publish({ kind: 'ready', session, generation: id });
    } catch (error) {
      if (!controller.signal.aborted && generation.current === id) publish({ kind: 'error', error: asError(error), generation: id });
    }
  }, [begin, publish]);

  const logout = useCallback(async () => {
    const previous = current.current;
    // The next state contains neither principal nor CSRF. A retry fetches a fresh
    // session internally and never remounts the repository workspace.
    const initialCsrf = previous.kind === 'ready' && previous.session.authenticated ? previous.session.csrf_token : null;
    const { controller, id } = begin();
    publish({ kind: 'logging_out', generation: id });
    try {
      let csrf = initialCsrf;
      if (!csrf) {
        const session = await api.session(controller.signal);
        if (controller.signal.aborted || generation.current !== id) return;
        csrf = session.authenticated ? session.csrf_token : null;
      }
      if (csrf) await api.logout(csrf, controller.signal);
      if (controller.signal.aborted || generation.current !== id) return;
      publish({ kind: 'signed_out', reason: 'logged_out', generation: id });
      channel.current?.postMessage('logout');
    } catch (error) {
      if (controller.signal.aborted || generation.current !== id) return;
      if (error instanceof ApiError && error.status === 401) {
        publish({ kind: 'signed_out', reason: 'expired', generation: id });
        channel.current?.postMessage('logout');
      } else publish({ kind: 'logout_failed', error: asError(error), generation: id });
    }
  }, [begin, publish]);

  useEffect(() => {
    void check();
    const url = new URL(window.location.href);
    if (url.searchParams.has('auth_error')) {
      url.searchParams.delete('auth_error');
      window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`);
    }
    return () => { ++generation.current; request.current?.abort(); };
  }, [check]);

  useEffect(() => {
    const recheck = () => {
      const active = current.current;
      if (document.visibilityState !== 'hidden' && active.kind === 'ready' && active.session.mode === 'oidc') void check();
    };
    window.addEventListener('focus', recheck);
    document.addEventListener('visibilitychange', recheck);
    const hideCachedPage = (event: PageTransitionEvent) => {
      if (event.persisted) {
        const active = current.current;
        if (active.kind === 'ready' && active.session.mode === 'oidc') void check();
      }
    };
    window.addEventListener('pageshow', hideCachedPage);
    return () => { window.removeEventListener('focus', recheck); document.removeEventListener('visibilitychange', recheck); window.removeEventListener('pageshow', hideCachedPage); };
  }, [check]);

  useEffect(() => {
    if (!('BroadcastChannel' in window)) return;
    const messages = new window.BroadcastChannel('axiom-control-center-session');
    channel.current = messages;
    messages.onmessage = event => {
      const active = current.current;
      if (event.data === 'logout' && !(active.kind === 'ready' && active.session.mode === 'public')) invalidate('logged_out');
    };
    return () => { channel.current = null; messages.close(); };
  }, [invalidate]);

  useEffect(() => {
    if (state.kind !== 'ready' || !state.session.authenticated) return;
    const id = state.generation;
    const timeout = window.setTimeout(() => { if (generation.current === id) invalidate('expired'); }, Math.min(2_147_483_647, Math.max(0, Date.parse(state.session.expires_at) - Date.now())));
    return () => window.clearTimeout(timeout);
  }, [state, invalidate]);

  const scope = useMemo<SessionScope>(() => ({
    isCurrent: () => generation.current === state.generation,
    unauthorized: () => {
      if (generation.current !== state.generation) return;
      if (state.kind === 'ready' && state.session.mode === 'public') {
        const { id } = begin();
        publish({ kind: 'error', error: new ApiError('Der Server hat den Datenzugriff abgewiesen. Bitte den Anmeldestatus erneut prüfen.', 401), generation: id });
      } else invalidate('expired');
    },
  }), [state.generation, state.kind, state.kind === 'ready' ? state.session.mode : null, begin, publish, invalidate]);

  const login = useCallback(() => {
    try { rememberLoginRoute(window.sessionStorage, window.location.hash); } catch { /* Optional navigation convenience only. */ }
    window.location.assign('/api/v1/auth/login');
  }, []);

  return { state, scope, check, login, logout };
}
