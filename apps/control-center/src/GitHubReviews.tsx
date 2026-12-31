import { useEffect, useState } from 'react';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import { reviewLabels, reviewLifetimeMs } from './github-review-types.ts';
import type { GitHubReviewSnapshot } from './github-review-types.ts';
import type { SessionScope } from './session.ts';

type Props = { repository: string; path?: string; scope?: SessionScope };
type State = GitHubReviewSnapshot | 'loading' | 'unavailable' | 'hidden';

export function GitHubReviews({ repository, path, scope }: Props) {
  const [snapshot, setSnapshot] = useState<State>('loading');
  useEffect(() => {
    let pending: AbortController | undefined;
    let expiry: number | undefined;
    const load = async () => {
      if (pending || document.hidden || (scope && !scope.isCurrent())) return;
      const request = new AbortController();
      pending = request;
      const active = () => !request.signal.aborted && (!scope || scope.isCurrent());
      try {
        const signal = AbortSignal.any([request.signal, AbortSignal.timeout(10_000)]);
        const data = await runtimeApi.githubReviews(repository, signal);
        if (!active()) return;
        window.clearTimeout(expiry);
        const remaining = Date.parse(data.checked_at) + reviewLifetimeMs - Date.now();
        setSnapshot(remaining > 0 ? data : 'unavailable');
        expiry = window.setTimeout(() => setSnapshot('unavailable'), remaining);
      } catch (error) {
        if (!active()) return;
        window.clearTimeout(expiry);
        const status = error instanceof RuntimeApiError ? error.status : 0;
        setSnapshot([401, 403, 404].includes(status) ? 'hidden' : 'unavailable');
        if (status === 401) scope?.unauthorized();
      } finally {
        if (pending === request) pending = undefined;
      }
    };
    const reset = () => {
      pending?.abort();
      pending = undefined;
      window.clearTimeout(expiry);
    };
    const visibility = () => {
      if (document.hidden) { reset(); setSnapshot('hidden'); }
      else void load();
    };
    visibility();
    const timer = window.setInterval(load, 30_000);
    document.addEventListener('visibilitychange', visibility);
    return () => {
      document.removeEventListener('visibilitychange', visibility);
      window.clearInterval(timer);
      reset();
    };
  }, [repository, scope]);

  if (snapshot === 'hidden' || (scope && !scope.isCurrent())) return null;
  const url = path && /^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9._-]{1,100}$/.test(path)
    && !['.', '..'].includes(path.split('/')[1]) ? 'https://github.com/' + path : null;
  return <section className="runtime-job github-reviews" aria-label="GitHub-Reviews">
    <div className="runtime-actions">
      <h3>GitHub-Reviews</h3>
      {typeof snapshot === 'object' && <time dateTime={snapshot.checked_at}>
        Stand {new Date(snapshot.checked_at).toLocaleString('de-DE')}
      </time>}
    </div>
    {snapshot === 'loading' ? <p role="status">Reviewstatus wird geladen …</p>
      : snapshot === 'unavailable' ? <p role="status">Keine aktuellen Reviewdaten verfügbar. Die Ansicht versucht es automatisch erneut.</p>
      : <>
        {snapshot.rows.map(row => {
          const events = Object.entries(reviewLabels).flatMap(([state, label]) => {
            const count = row.states[state as keyof typeof reviewLabels];
            return count ? [label + ' · ' + count] : [];
          });
          return <div key={row.number} className="github-review">
            <div className="runtime-actions">
              {url ? <a href={url + '/pull/' + row.number} target="_blank" rel="noopener noreferrer">PR #{row.number}</a>
                : <strong>PR #{row.number}</strong>}
              <span>{row.draft ? 'Entwurf' : 'Offen'}</span>
              <code title={row.head}>Commit {row.head.slice(0, 8)}</code>
              <code title={row.base}>Basis {row.base.slice(0, 8)}</code>
            </div>
            <span>{events.join(' / ') || 'Keine Reviews'}</span>
            <strong>{row.participants} {row.participants === 1 ? 'Zustimmung' : 'Zustimmungen'} zum Commit</strong>
          </div>;
        })}
        {!snapshot.rows.length && !snapshot.partial && <p>Keine passenden offenen Pull Requests.</p>}
        {snapshot.partial && <p>Die Auswahl ist unvollständig. Angezeigt werden höchstens fünf Pull Requests aus diesem Repository.</p>}
        <p>Nur Lesezugriff. Zustimmungen können von Bots stammen und erteilen keine Mergefreigabe.</p>
      </>}
  </section>;
}
