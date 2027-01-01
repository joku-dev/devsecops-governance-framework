import { StatusTag } from './components.tsx';
import { dateTime, measuredStatus, resultStatus } from './presentation.ts';
import type { Meta, OfficialResult, RepositoryDetail } from './types.ts';

function DomainResult({ domain, result }: { domain: string; result: OfficialResult | null }) {
  return <div className="overview-domain">
    <strong>{domain}</strong>
    <StatusTag status={resultStatus(result?.status)} />
    {result && <>
      <span className="overview-replay">Replay <StatusTag status={resultStatus(result.trust?.replay)} /></span>
      <span className="overview-time">{dateTime(result.generated_at)}</span>
    </>}
  </div>;
}

export function Overview({ repository, meta, onControls }: {
  repository: RepositoryDetail;
  meta: Meta;
  onControls: () => void;
}) {
  const [owner, name] = repository.repository_id.split('/');
  const { official_results: official, measured_l1: measured } = repository;
  return <header className="repository-overview">
    <div className="overview-heading">
      <div>
        <span className="overview-owner">{owner}</span>
        <h2 id="repository-title">{name}</h2>
      </div>
      <div className="overview-mode">
        <strong>Öffentlicher Snapshot · historisch</strong>
        <span>Lesender Zugriff · keine Live-Daten</span>
        <span>In die API geladen am {dateTime(meta.loaded_at)}</span>
      </div>
    </div>
    <div className="overview-results">
      <section aria-label="Offizielle Ergebnisse">
        <h3>Offizielle Ergebnisse</h3>
        <DomainResult domain="DevSecOps" result={official.devsecops} />
        <DomainResult domain="Architektur" result={official.architecture} />
      </section>
      <section aria-label="L1-Messung">
        <div className="overview-measurement">
          <h3>L1-Messung {measured && <span>· {measured.enforcement}</span>}</h3>
          {measured && <button className="overview-open" type="button" onClick={onControls}>
            L1-Controls öffnen <span aria-hidden="true">→</span>
          </button>}
        </div>
        {measured ? <>
          <dl className="overview-counts">
            {['findings', 'gap', 'partial', 'measured'].map(key => {
              const value = measured.summary[key];
              const status = measuredStatus(key);
              const present = Number.isSafeInteger(value) && value >= 0;
              return <div key={key}>
                <dt>{status.label}</dt>
                <dd data-tone={!present ? 'missing' : value === 0 ? 'neutral' : status.tone}>{present ? value : 'Nicht erfasst'}</dd>
              </div>;
            })}
          </dl>
          <div className="overview-time">Run <code>{measured.run.id}</code> · Versuch {measured.run.attempt} · {dateTime(measured.run.updated_at)}</div>
        </> : <span className="overview-time">Keine L1-Messung erfasst</span>}
      </section>
    </div>
  </header>;
}
