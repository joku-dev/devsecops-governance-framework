"""Durable jobs, approval binding and lease-fenced worker execution.

HTTP and CLI callers share this service. A handler is selected by trusted
composition, never imported from a repository or a submitted payload.
"""
from __future__ import annotations

from contextlib import contextmanager
from functools import partial
from datetime import datetime, timezone
import hashlib
import json
import math
import threading
import time
import uuid

from . import recovery

from .contracts import (
    JOB_KINDS, MUTATING_KINDS, TERMINAL_STATES, JobCancelled,
    MutationNotStarted, RuntimeFault, canonical_json, digest, label,
    repository_identity, validate_job_payload,
)


def _iso(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat()


# Only the synchronous worker thread may reuse the exact bytes that its
# current locked read authenticated. A Session attribute is not authority.
_heartbeat_scope = threading.local()


_PG_HEADERS = ('j.id,j.kind,j.repository_id,j.actor,j.idempotency_key,j.request_digest,j.plan_digest,'
               'j.header,j.state_document,j.state,j.created_at,j.updated_at,j.attempt,j.error,j.worker_id,'
               'j.lease_until,j.claim_token,j.cancellation_requested')
_PG_EVENTS = """json_agg(json_build_object(
            'sequence',e.sequence,'timestamp',e.timestamp,'kind',e.kind,'actor',e.actor,'data',e.data)
            ORDER BY e.sequence)"""


class RuntimeJobs:
    def __init__(self, store, *, clock=time.time):
        self.store, self.clock = store, clock

    def register_repository(self, repository):
        if recovery.ANCHOR in repository:
            recovery.fail('reserved_repository_field', 400)
        repository_id, identity = repository_identity(repository)
        document = dict(repository)
        document.update(identity)
        document["id"] = repository_id
        raw = self.store.encode_document(document, table="repositories", column="document", record_id=repository_id)
        identity_json = self.store.encode_document(identity, table="repositories", column="identity", record_id=repository_id)
        with self.store.transaction() as session:
            recovery.assert_anchor_closure(self, session)
            old = session.execute("SELECT document FROM axiom_runtime_repositories WHERE id=?" + session.lock_row,
                                  (repository_id,)).fetchone()
            if old:
                previous = self.store.decode_document(old['document'], table='repositories', column='document', record_id=repository_id)
                if recovery.anchor(previous) is not None:
                    document[recovery.ANCHOR] = previous[recovery.ANCHOR]
                    raw = self.store.encode_document(document, table='repositories', column='document', record_id=repository_id)
                # Registration is deployment configuration. A path/name update
                # leaves the native identity and all earlier job payloads intact.
                session.execute("UPDATE axiom_runtime_repositories SET document=? WHERE id=?", (raw, repository_id))
            else:
                session.execute("INSERT INTO axiom_runtime_repositories(id,identity,document) VALUES (?,?,?) ON CONFLICT(id) DO NOTHING",
                                (repository_id, identity_json, raw))
        return self.repository(repository_id)

    def repositories(self):
        with self.store.transaction(write=False) as session:
            recovery.assert_anchor_closure(self, session)
            rows = session.execute("SELECT id,document FROM axiom_runtime_repositories ORDER BY id").fetchall()
            # The opaque id is needed as authenticated encryption context.
            return [recovery.public_repository(self.store.decode_document(row["document"], table="repositories", column="document", record_id=row["id"])) for row in rows]

    def repository(self, repository_id):
        with self.store.transaction(write=False) as session:
            recovery.assert_anchor_closure(self, session)
            row = session.execute("SELECT document FROM axiom_runtime_repositories WHERE id=?", (repository_id,)).fetchone()
            if row is None:
                raise RuntimeFault("repository_not_found", 404)
            return recovery.public_repository(self.store.decode_document(row["document"], table="repositories", column="document", record_id=repository_id))

    @staticmethod
    def _snapshot_columns(*, headers_only=False):
        """PG statement snapshot; never combine this projection with FOR UPDATE.

        A waiting row lock can return a newer target row under READ COMMITTED.
        Locked writers instead read their own events after acquiring the job lock.
        """
        selected = _PG_HEADERS if headers_only else 'j.*'
        events = (f"(SELECT COALESCE({_PG_EVENTS},'[]'::json) FROM axiom_runtime_events e "
                  "WHERE e.job_id=j.id) AS _snapshot_events")
        approval = '' if headers_only else ',(SELECT row_to_json(a) FROM axiom_runtime_approvals a WHERE a.job_id=j.id) AS _snapshot_approval'
        return selected + ',' + events + approval

    @staticmethod
    def _anchor_query():
        # This scan needs every job. Aggregate each event chain once instead
        # of costing a correlated subplan for every estimated job. Keep jobs
        # without events visible so authentication can reject a missing chain.
        return (f"SELECT {_PG_HEADERS},COALESCE(h.events,'[]'::json) AS _snapshot_events "
                "FROM axiom_runtime_jobs j LEFT JOIN "
                f"(SELECT e.job_id,{_PG_EVENTS} AS events FROM axiom_runtime_events e GROUP BY e.job_id) h "
                "ON h.job_id=j.id ORDER BY j.id")

    def _row(self, session, job_id, *, locked=False):
        if locked:
            # Uniform gated lock order: repository anchors, then this own job.
            recovery.assert_anchor_closure(self, session)
        if session.dialect == 'postgresql' and not locked:
            query = 'SELECT ' + self._snapshot_columns() + ' FROM axiom_runtime_jobs j WHERE j.id=?'
        else:
            query = 'SELECT * FROM axiom_runtime_jobs WHERE id=?' + (session.lock_row if locked else '')
        row = session.execute(query, (job_id,)).fetchone()
        if row is None:
            raise RuntimeFault("job_not_found", 404)
        self._validate_header(row)
        self._validate_state(session, row)
        return row

    @staticmethod
    def _event_summary(session, row):
        if '_snapshot_events' in row.keys():
            events = row['_snapshot_events']
            if type(events) is not list:
                raise RuntimeFault('job_event_integrity_failed', 503)
            return (events[-1] if events else None), len(events)
        if session.dialect == 'postgresql':
            # Locked writers read events after acquiring the job lock. Use
            # one READ COMMITTED statement for the tail and the independent
            # count. A sequence gap must not disappear behind MAX(sequence).
            tail = session.execute(
                'SELECT sequence,data,(SELECT COUNT(*) FROM axiom_runtime_events WHERE job_id=?) AS event_count '
                'FROM axiom_runtime_events WHERE job_id=? ORDER BY sequence DESC LIMIT 1',
                (row['id'], row['id'])).fetchone()
            return (tail, tail['event_count']) if tail is not None else (None, 0)
        tail = session.execute('SELECT sequence,data FROM axiom_runtime_events WHERE job_id=? ORDER BY sequence DESC LIMIT 1', (row['id'],)).fetchone()
        count = session.execute('SELECT COUNT(*) AS count FROM axiom_runtime_events WHERE job_id=?', (row['id'],)).fetchone()['count']
        return tail, count

    @staticmethod
    def _header_values(row):
        return {"version": 2, **{key: row[key] for key in (
            "id", "kind", "repository_id", "actor", "idempotency_key",
            "request_digest", "plan_digest", "created_at")}}

    def _validate_header(self, row):
        """Authenticate identity before ACL selection, recovery or execution.

        Sealing only a payload under its job id does not bind mutable SQL
        repository/kind/actor columns. This independent authenticated header
        closes that reassignment path, including idempotency lookup changes.
        """
        header = self._validate_identity_header(row)
        payload = self.store.decode_document(row["payload"], table="jobs", column="payload", record_id=row["id"])
        plan = digest({"kind": row["kind"], "repository_id": row["repository_id"], "payload": payload})
        if plan != header["plan_digest"] or plan != header["request_digest"]:
            raise RuntimeFault("job_payload_binding_failed", 503)
        return payload

    def _validate_identity_header(self, row):
        expected = self._header_values(row)
        header = self.store.decode_document(row['header'], table='jobs', column='header', record_id=row['id'])
        if header != expected:
            raise RuntimeFault('job_metadata_integrity_failed', 503)
        return header

    def _validate_metadata_state(self, session, row):
        # Global marker closure does not read/decrypt historical payload/result
        # bodies. Their full integrity remains checked at the actual job port.
        protected = self.store.decode_document(row['state_document'], table='jobs', column='state_document', record_id=row['id'])
        tail, count = self._event_summary(session, row)
        expected = {'version': 2, 'job_id': row['id'], 'plan_digest': row['plan_digest'],
            **{key: row[key] for key in ('state','updated_at','attempt','error','worker_id','lease_until','claim_token','cancellation_requested')},
            'event_count': count, 'last_event_sequence': tail['sequence'] if tail else 0,
            'last_event_digest': hashlib.sha512(tail['data'].encode()).hexdigest() if tail else None,
            'result_digest': protected.get('result_digest') if type(protected) is dict else None}
        result_digest = expected['result_digest']
        if (protected != expected or count != expected['last_event_sequence']
                or result_digest is not None and (type(result_digest) is not str or len(result_digest) != 128)):
            raise RuntimeFault('job_execution_integrity_failed', 503)

    @staticmethod
    def _state_values(session, row):
        tail, count = RuntimeJobs._event_summary(session, row)
        if (row["result"] is not None and type(row["result"]) is not str) or (tail is not None and type(tail["data"]) is not str):
            raise RuntimeFault("job_execution_integrity_failed", 503)
        return {"version": 2, "job_id": row["id"], "plan_digest": row["plan_digest"],
                **{key: row[key] for key in ("state", "updated_at", "attempt", "error", "worker_id", "lease_until",
                                             "claim_token", "cancellation_requested")},
                "result_digest": hashlib.sha512(row["result"].encode()).hexdigest() if row["result"] is not None else None,
                "event_count": count, "last_event_sequence": tail["sequence"] if tail else 0,
                "last_event_digest": hashlib.sha512(tail["data"].encode()).hexdigest() if tail else None}

    def _validate_state(self, session, row):
        document = self.store.decode_document(row["state_document"], table="jobs", column="state_document", record_id=row["id"])
        expected = self._state_values(session, row)
        if document != expected or expected["event_count"] != expected["last_event_sequence"]:
            raise RuntimeFault("job_execution_integrity_failed", 503)

    @contextmanager
    def _locked_heartbeat(self, session, job_id):
        # _row authenticates the complete payload and state on every entry.
        # Limit the retained bytes to this one locked SQLite transaction.
        row = self._row(session, job_id, locked=True)
        if session.dialect != "sqlite":
            yield row
            return
        previous = getattr(_heartbeat_scope, "binding", None)
        _heartbeat_scope.binding = (self, session, row["id"], row["header"], row["payload"])
        try:
            yield row
        finally:
            _heartbeat_scope.binding = previous

    def _recheck_header(self, session, row):
        # Recovery events and the state seal need the binding, never a
        # decoded payload. Reauthenticate every live identity column, even
        # if the stored header and payload are byte-for-byte unchanged.
        prior = getattr(_heartbeat_scope, "binding", None)
        if (prior is not None and prior[0] is self and prior[1] is session
                and type(row["payload"]) is str and type(row["header"]) is str
                and prior[2:] == (row["id"], row["header"], row["payload"])):
            self._validate_identity_header(row)
        else:
            self._validate_header(row)

    def _seal_state(self, session, job_id):
        # Called only by trusted transition writers inside the existing job-row
        # transaction, after their SQL update/event append. A database-only
        # writer has no key to produce the matching authenticated document.
        row = session.execute("SELECT * FROM axiom_runtime_jobs WHERE id=?", (job_id,)).fetchone()
        self._recheck_header(session, row)
        document = self.store.encode_document(self._state_values(session, row),
            table="jobs", column="state_document", record_id=job_id)
        session.execute("UPDATE axiom_runtime_jobs SET state_document=? WHERE id=?", (document, job_id))

    def _events(self, session, row):
        self._recheck_header(session, row)
        self._validate_state(session, row)
        return self._event_headers(session, row)

    def _event_headers(self, session, row):
        rows = row['_snapshot_events'] if '_snapshot_events' in row.keys() else session.execute(
            "SELECT sequence,timestamp,kind,actor,data FROM axiom_runtime_events WHERE job_id=? ORDER BY sequence",
            (row["id"],)).fetchall()
        events = []
        for expected_sequence, event in enumerate(rows, 1):
            document = self.store.decode_document(event["data"], table="events", column="data",
                                                  record_id=row["id"] + ":" + str(event["sequence"]))
            values = {"version": 2, "job_id": row["id"], **{key: event[key] for key in ("sequence", "timestamp", "kind", "actor")}}
            if (event["sequence"] != expected_sequence or type(document) is not dict or
                    set(document) != set(values) | {"data"} or
                    any(document.get(key) != value for key, value in values.items()) or type(document["data"]) is not dict):
                raise RuntimeFault("job_event_integrity_failed", 503)
            events.append({"sequence": event["sequence"], "timestamp": _iso(event["timestamp"]),
                           "kind": event["kind"], "actor": event["actor"], "data": document["data"]})
        return events

    @staticmethod
    def _approval_values(row, approval):
        return {"version": 2, "job_id": row["id"], "repository_id": row["repository_id"],
                "job_actor": row["actor"], **{key: approval[key] for key in (
                    "actor", "plan_digest", "approved_at", "revoked_at", "revoked_by")}}

    def _approval(self, session, row):
        self._validate_header(row)
        approval = row['_snapshot_approval'] if '_snapshot_approval' in row.keys() else session.execute(
            "SELECT * FROM axiom_runtime_approvals WHERE job_id=?", (row["id"],)).fetchone()
        if approval is None:
            return None
        values = self._approval_values(row, approval)
        sealed = self.store.decode_document(approval["document"], table="approvals", column="document", record_id=row["id"])
        if (sealed != values or approval["plan_digest"] != row["plan_digest"] or
                approval["actor"] == row["actor"] or row["kind"] not in MUTATING_KINDS):
            raise RuntimeFault("job_approval_integrity_failed", 503)
        history = [event for event in self._events(session, row) if event["kind"] in ("approved", "approval_revoked")]
        if not history or history[-1]["data"].get("approval_digest") != digest(values):
            raise RuntimeFault("job_approval_history_mismatch", 503)
        return approval

    def _job(self, session, row):
        self._validate_header(row)
        self._validate_state(session, row)
        job = dict(row)
        for key in ("payload", "result"):
            job[key] = self.store.decode_document(job[key], table="jobs", column=key, record_id=job["id"]) if job[key] is not None else None
        if row['kind'] == 'verify_assurance_proof' and row['state'] == 'succeeded':
            from .assurance_proofs import validate_public_job
            validate_public_job(self, session, job)
        for key in ("created_at", "updated_at"):
            job[key] = _iso(job[key])
        job["cancellation_requested"] = bool(job["cancellation_requested"])
        approval = self._approval(session, row)
        job["approval"] = None if approval is None else {
            "actor": approval["actor"], "plan_digest": approval["plan_digest"],
            "approved_at": _iso(approval["approved_at"]), "revoked": approval["revoked_at"] is not None,
            "revoked_at": _iso(approval["revoked_at"]) if approval["revoked_at"] is not None else None,
            "revoked_by": approval["revoked_by"],
        }
        recovery_status = recovery.job_recovery(self, session, row)
        if recovery_status is not None:
            job['recovery'] = recovery_status
        # A lease token fences worker writes; it is not part of a public DTO.
        job.pop("claim_token", None)
        job.pop("request_digest", None)
        job.pop("idempotency_key", None)
        job.pop("header", None)
        job.pop("state_document", None)
        job.pop("_snapshot_events", None)
        job.pop("_snapshot_approval", None)
        return job

    def _append_package_update_marker(self, session, job_id, *, update_id, intent_digest, actor):
        """Fixed metadata-only D1 append under the real exclusive operator lease.

        The update kernel fully authenticates historical bodies and reconciles
        its exact outside-fence inventory before this bounded metadata operation.
        No caller-supplied state/result commitment or arbitrary event is accepted.
        """
        import re
        from .snapshots import RuntimeLease
        lease = getattr(self.store, '_recovery_operator_lease', None)
        if not isinstance(lease, RuntimeLease) or lease.exclusive is not True:
            raise RuntimeFault('package_update_exclusive_operator_lease_required', 403)
        lease.assert_current()
        if (type(job_id) is not str or re.fullmatch(r'job_[a-f0-9]{32}', job_id) is None
                or type(update_id) is not str or re.fullmatch(r'[a-f0-9]{32}', update_id) is None
                or type(intent_digest) is not str or re.fullmatch(r'[a-f0-9]{128}', intent_digest) is None):
            raise RuntimeFault('package_update_marker_invalid', 400)
        actor = label(actor, code='actor_invalid')
        # Lock only the concrete own job, then take a fresh statement snapshot.
        # PostgreSQL must not combine its aggregate events projection with the
        # waiting FOR UPDATE statement (READ COMMITTED can return a newer row).
        locked = session.execute('SELECT id FROM axiom_runtime_jobs WHERE id=?' + session.lock_row,
                                 (job_id,)).fetchone()
        if locked is None:
            raise RuntimeFault('job_not_found', 404)
        if session.dialect == 'postgresql':
            columns = self._snapshot_columns(headers_only=True)
        else:
            columns = ','.join('j.' + key for key in (
                'id', 'kind', 'repository_id', 'actor', 'idempotency_key', 'request_digest', 'plan_digest',
                'header', 'state_document', 'state', 'created_at', 'updated_at', 'attempt', 'error',
                'worker_id', 'lease_until', 'claim_token', 'cancellation_requested'))
        row = session.execute('SELECT ' + columns + ' FROM axiom_runtime_jobs j WHERE j.id=?',
                              (job_id,)).fetchone()
        self._validate_identity_header(row)
        self._validate_metadata_state(session, row)
        events = self._event_headers(session, row)
        data = {'update_id': update_id, 'intent_digest': intent_digest}
        matching = [event for event in events if event['kind'] == 'package_update_required'
                    and event['data'].get('update_id') == update_id]
        if matching:
            if len(matching) != 1 or matching[0] != events[-1] or matching[0]['data'] != data:
                raise RuntimeFault('package_update_marker_conflict', 409)
            lease.assert_current()
            return
        protected = self.store.decode_document(row['state_document'], table='jobs',
                                               column='state_document', record_id=job_id)
        sequence, at = len(events) + 1, self.clock()
        event_document = self.store.encode_document({'version': 2, 'job_id': job_id,
            'sequence': sequence, 'timestamp': at, 'kind': 'package_update_required',
            'actor': actor, 'data': data}, table='events', column='data', record_id=job_id + ':' + str(sequence))
        session.execute('INSERT INTO axiom_runtime_events(job_id,sequence,timestamp,kind,actor,data) VALUES (?,?,?,?,?,?)',
                        (job_id, sequence, at, 'package_update_required', actor, event_document))
        # The protected result digest was authenticated above; copying it keeps
        # body authentication outside the fence and preserves the exact state.
        document = self.store.encode_document({**protected, 'event_count': sequence,
            'last_event_sequence': sequence, 'last_event_digest': hashlib.sha512(event_document.encode()).hexdigest()},
            table='jobs', column='state_document', record_id=job_id)
        session.execute('UPDATE axiom_runtime_jobs SET state_document=? WHERE id=?', (document, job_id))
        session._recovery_closure_checked = False
        lease.assert_current()

    def _event(self, session, job_id, kind, actor, data=None):
        # Every writer already holds the job row lock (or created the row).
        row = session.execute("SELECT COALESCE(MAX(sequence),0)+1 AS next_sequence FROM axiom_runtime_events WHERE job_id=?",
                              (job_id,)).fetchone()
        sequence = row["next_sequence"]
        at = self.clock()
        document = {"version": 2, "job_id": job_id, "sequence": sequence,
                    "timestamp": at, "kind": kind, "actor": actor, "data": data or {}}
        raw = self.store.encode_document(document, table="events", column="data", record_id=job_id + ":" + str(sequence))
        session.execute("INSERT INTO axiom_runtime_events(job_id,sequence,timestamp,kind,actor,data) VALUES (?,?,?,?,?,?)",
                        (job_id, sequence, at, kind, actor, raw))
        self._seal_state(session, job_id)
        return sequence

    def get(self, job_id):
        with self.store.transaction(write=False) as session:
            return self._job(session, self._row(session, job_id))

    def list_jobs(self, repository_id, *, limit=100):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise RuntimeFault("job_list_limit_invalid")
        with self.store.transaction(write=False) as session:
            recovery.assert_anchor_closure(self, session)
            if session.execute("SELECT id FROM axiom_runtime_repositories WHERE id=?", (repository_id,)).fetchone() is None:
                raise RuntimeFault("repository_not_found", 404)
            query = ('SELECT ' + self._snapshot_columns() + ' FROM axiom_runtime_jobs j WHERE j.repository_id=? ORDER BY j.created_at DESC,j.id DESC LIMIT ?'
                if session.dialect == 'postgresql' else
                'SELECT * FROM axiom_runtime_jobs WHERE repository_id=? ORDER BY created_at DESC,id DESC LIMIT ?')
            rows = session.execute(query, (repository_id, limit)).fetchall()
            return [self._job(session, row) for row in rows]

    def proposal_references(self, repository_id, *, limit=20, cursor=None):
        """Authenticated metadata only; existing global recovery costs remain.

        SQL columns only preselect candidates. Even lookahead is authenticated
        against its same event view before returning any neutral reference.
        """
        from . import proposal_references as refs
        position = refs.request(self.store, repository_id, limit, cursor)
        with self.store.transaction(write=False) as session:
            recovery.assert_anchor_closure(self, session)
            if session.execute('SELECT id FROM axiom_runtime_repositories WHERE id=?', (repository_id,)).fetchone() is None:
                raise RuntimeFault('repository_not_found', 404)
            columns = ('id,kind,repository_id,actor,idempotency_key,request_digest,plan_digest,header,state_document,'
                'state,created_at,updated_at,attempt,error,worker_id,lease_until,claim_token,cancellation_requested')
            selected = self._snapshot_columns(headers_only=True) if session.dialect == 'postgresql' else columns
            query = 'SELECT ' + selected + ' FROM axiom_runtime_jobs j WHERE j.repository_id=? AND j.kind=? AND j.state=?'
            parameters = [repository_id, 'prepare_proposal', 'succeeded']
            if position is not None:
                query += ' AND (j.created_at,j.id)<(?,?)'
                parameters.extend(position)
            query += ' ORDER BY j.created_at DESC,j.id DESC LIMIT ?'
            parameters.append(limit + 1)
            rows = session.execute(query, tuple(parameters)).fetchall()
            verified = []
            for row in rows:
                self._validate_identity_header(row)
                self._validate_metadata_state(session, row)
                self._event_headers(session, row)
                if row['repository_id'] != repository_id or row['kind'] != 'prepare_proposal' or row['state'] != 'succeeded':
                    refs.fail('metadata_invalid', 503)
                state = self.store.decode_document(row['state_document'], table='jobs', column='state_document', record_id=row['id'])
                verified.append(refs.reference(row, state['result_digest']))
            next_cursor = None
            if len(rows) > limit:
                last = rows[limit - 1]
                next_cursor = refs.cursor_for(self.store, repository_id, last['created_at'], last['id'])
            return refs.project(repository_id, verified[:limit], next_cursor)

    def events(self, job_id):
        with self.store.transaction(write=False) as session:
            recovery.assert_anchor_closure(self, session)
            return self._events(session, self._row(session, job_id))

    def submit(self, kind, repository_id, payload, *, idempotency_key, actor):
        if kind not in JOB_KINDS:
            raise RuntimeFault("job_kind_unsupported")
        actor = label(actor, maximum=1024, code="actor_invalid")
        label(idempotency_key, maximum=256, code="idempotency_key_invalid")
        raw = validate_job_payload(payload)
        # Snapshot mutable dictionaries before hashing and persistence.
        payload = json.loads(raw)
        plan_digest = digest({"kind": kind, "repository_id": repository_id, "payload": payload})
        at = self.clock()
        job_id = "job_" + uuid.uuid4().hex
        stored_payload = self.store.encode_document(payload, table="jobs", column="payload", record_id=job_id)
        header = self.store.encode_document(self._header_values({"id": job_id, "kind": kind,
            "repository_id": repository_id, "actor": actor, "idempotency_key": idempotency_key,
            "request_digest": plan_digest, "plan_digest": plan_digest, "created_at": at}),
            table="jobs", column="header", record_id=job_id)
        state = "awaiting_approval" if kind in MUTATING_KINDS else "queued"
        with self.store.transaction() as session:
            recovery.assert_all_admitted(self, session)
            if session.execute("SELECT id FROM axiom_runtime_repositories WHERE id=?", (repository_id,)).fetchone() is None:
                raise RuntimeFault("repository_not_found", 404)
            # ON CONFLICT waits for a concurrent PostgreSQL transaction without
            # rolling back the transaction on a unique-key exception.
            cursor = session.execute("""INSERT INTO axiom_runtime_jobs
                (id,kind,repository_id,payload,actor,idempotency_key,request_digest,plan_digest,header,state_document,state,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(actor,repository_id,idempotency_key) DO NOTHING""",
                (job_id, kind, repository_id, stored_payload, actor, idempotency_key, plan_digest, plan_digest, header,
                 self.store.encode_document({}, table="jobs", column="state_document", record_id=job_id), state, at, at))
            if cursor.rowcount == 0:
                old = session.execute("SELECT * FROM axiom_runtime_jobs WHERE actor=? AND repository_id=? AND idempotency_key=?" + session.lock_row,
                                      (actor, repository_id, idempotency_key)).fetchone()
                old_payload = self._validate_header(old)
                if old["request_digest"] != plan_digest or canonical_json(old_payload) != raw or old["kind"] != kind:
                    raise RuntimeFault("idempotency_conflict", 409)
                return self._job(session, old)
            self._event(session, job_id, "submitted", actor, {"plan_digest": plan_digest})
            return self._job(session, self._row(session, job_id))

    def approve(self, job_id, *, actor, plan_digest):
        actor = label(actor, code="actor_invalid")
        with self.store.transaction() as session:
            row = self._row(session, job_id, locked=True)
            recovery.assert_all_admitted(self, session)
            recovery_status = recovery.job_recovery(self, session, row, executing=True)
            if recovery_status is not None and recovery_status['reason'].startswith('package_update_'):
                raise RuntimeFault(recovery_status['reason'], 409)
            if row["kind"] not in MUTATING_KINDS or row["state"] not in ("awaiting_approval", "queued"):
                raise RuntimeFault("approval_not_applicable", 409)
            if row["actor"] == actor:
                raise RuntimeFault("self_approval_forbidden", 403)
            if row["plan_digest"] != plan_digest:
                raise RuntimeFault("approval_plan_changed", 409)
            old = self._approval(session, row)
            if old is not None and old["revoked_at"] is None:
                if recovery_status is not None:
                    recovery.fail('fresh_review_required')
                if old["actor"] == actor and old["plan_digest"] == plan_digest:
                    return self._job(session, row)
                raise RuntimeFault("approval_already_recorded", 409)
            at = self.clock()
            values = self._approval_values(row, {"actor": actor, "plan_digest": plan_digest,
                "approved_at": at, "revoked_at": None, "revoked_by": None})
            document = self.store.encode_document(values, table="approvals", column="document", record_id=job_id)
            session.execute("""INSERT INTO axiom_runtime_approvals(job_id,actor,plan_digest,approved_at,revoked_at,revoked_by,document)
                VALUES (?,?,?,?,NULL,NULL,?) ON CONFLICT(job_id) DO UPDATE SET
                actor=excluded.actor,plan_digest=excluded.plan_digest,approved_at=excluded.approved_at,
                revoked_at=NULL,revoked_by=NULL,document=excluded.document""", (job_id, actor, plan_digest, at, document))
            session.execute("UPDATE axiom_runtime_jobs SET state='queued',updated_at=?,cancellation_requested=0 WHERE id=?", (at, job_id))
            self._event(session, job_id, "approved", actor, {"plan_digest": plan_digest, "approval_digest": digest(values)})
            checkpoint = recovery.anchor(recovery._repository_document(self, session, row['repository_id']))
            if checkpoint is not None and recovery._marker(self, session, self._row(session, job_id)) is not None:
                self._event(session, job_id, 'recovery_review_released', actor,
                    {'checkpoint_id': checkpoint['checkpoint_id'], 'plan_digest': plan_digest})
            return self._job(session, self._row(session, job_id))

    def revoke(self, job_id, *, actor):
        actor = label(actor, code="actor_invalid")
        with self.store.transaction() as session:
            recovery.assert_not_retired(self, session)
            row = self._row(session, job_id, locked=True)
            if row["kind"] not in MUTATING_KINDS or row["state"] in TERMINAL_STATES:
                raise RuntimeFault("approval_not_applicable", 409)
            old = self._approval(session, row)
            if old is None:
                raise RuntimeFault("approval_not_recorded", 409)
            if old["revoked_at"] is not None:
                return self._job(session, row)
            at = self.clock()
            active = row["state"] in ("running", "cancellation_requested")
            values = self._approval_values(row, {**dict(old), "revoked_at": at, "revoked_by": actor})
            document = self.store.encode_document(values, table="approvals", column="document", record_id=job_id)
            session.execute("UPDATE axiom_runtime_approvals SET revoked_at=?,revoked_by=?,document=? WHERE job_id=?", (at, actor, document, job_id))
            session.execute("UPDATE axiom_runtime_jobs SET state=?,updated_at=?,cancellation_requested=? WHERE id=?",
                            ("cancellation_requested" if active else "awaiting_approval", at, int(active), job_id))
            self._event(session, job_id, "approval_revoked", actor, {"approval_digest": digest(values)})
            return self._job(session, self._row(session, job_id))

    def cancel(self, job_id, *, actor):
        actor = label(actor, code="actor_invalid")
        with self.store.transaction() as session:
            recovery.assert_not_retired(self, session)
            row = self._row(session, job_id, locked=True)
            if row["state"] in TERMINAL_STATES:
                return self._job(session, row)
            state = "cancellation_requested" if row["state"] in ("running", "cancellation_requested") else "cancelled"
            if row["state"] != state:
                session.execute("UPDATE axiom_runtime_jobs SET state=?,cancellation_requested=1,updated_at=? WHERE id=?",
                                (state, self.clock(), job_id))
                self._event(session, job_id, state, actor)
            return self._job(session, self._row(session, job_id))

    def recover(self, *, _recovery_lease=None):
        """Only expired leases are recovered; live workers are never displaced."""
        if _recovery_lease is not None:
            from .snapshots import RuntimeLease
            if (not isinstance(_recovery_lease, RuntimeLease) or not _recovery_lease.exclusive
                    or getattr(self.store, '_recovery_operator_lease', None) is not _recovery_lease):
                recovery.fail('exclusive_operator_lease_required', 403)
            _recovery_lease.assert_current()
        recovered = []
        at = self.clock()
        with self.store.transaction() as session:
            recovery.assert_anchor_closure(self, session)
            if _recovery_lease is None:
                recovery.assert_all_admitted(self, session)
            rows = session.execute("SELECT * FROM axiom_runtime_jobs WHERE state IN ('running','cancellation_requested') AND lease_until<=?" + session.skip_locked,
                                   (at,)).fetchall()
            for row in rows:
                self._validate_header(row)
                self._validate_state(session, row)
                self._approval(session, row)
                checkpoint = session._recovery_anchors.get(row['repository_id'])
                if checkpoint is not None and checkpoint.get('profile') == 'axiom-runtime-package-update-v1':
                    if not recovery.assert_execution(self, session, row, held_ok=True):
                        continue
                # Even apparently read-only handlers may still own processes.
                # Without proof that they ended, a requested cancellation is not
                # promoted to confirmed cancellation.
                if row["kind"] in MUTATING_KINDS or row["cancellation_requested"]:
                    state, error = "outcome_unknown", "worker_lease_expired"
                else:
                    state, error = "queued", None
                session.execute("UPDATE axiom_runtime_jobs SET state=?,error=?,worker_id=NULL,claim_token=NULL,lease_until=NULL,updated_at=? WHERE id=?",
                                (state, error, at, row["id"]))
                self._event(session, row["id"], "lease_recovered", "runtime", {"state": state})
                recovered.append(row["id"])
        return recovered

    def _claim(self, worker_id, lease_seconds):
        with self.store.transaction() as session:
            recovery.assert_all_admitted(self, session)
            after = None
            for _ in range(recovery.MAX_JOBS):
                condition = '' if after is None else ' AND (created_at>? OR (created_at=? AND id>?))'
                parameters = () if after is None else (after[0], after[0], after[1])
                row = session.execute("SELECT * FROM axiom_runtime_jobs WHERE state='queued'" + condition +
                    " ORDER BY created_at,id LIMIT 1" + session.skip_locked, parameters).fetchone()
                if row is None:
                    return None
                self._validate_header(row)
                self._validate_state(session, row)
                if recovery.assert_execution(self, session, row, held_ok=True):
                    break
                after = (row['created_at'], row['id'])
            else:
                recovery.fail('job_inventory_limit', 413)
            if row["kind"] in MUTATING_KINDS:
                approval = self._approval(session, row)
                if approval is None or approval["revoked_at"] is not None or approval["plan_digest"] != row["plan_digest"]:
                    session.execute("UPDATE axiom_runtime_jobs SET state='awaiting_approval',updated_at=? WHERE id=?", (self.clock(), row["id"]))
                    self._event(session, row["id"], "approval_required", "runtime")
                    return None
            at, token = self.clock(), uuid.uuid4().hex
            session.execute("UPDATE axiom_runtime_jobs SET state='running',attempt=attempt+1,worker_id=?,claim_token=?,lease_until=?,updated_at=? WHERE id=?",
                            (worker_id, token, at + lease_seconds, at, row["id"]))
            self._event(session, row["id"], "started", worker_id)
            return self._job(session, self._row(session, row["id"])), token

    def _heartbeat(self, job_id, token, lease_seconds, *, transaction=None, receipt_scan=False):
        with (transaction or self.store.transaction)() as session, self._locked_heartbeat(session, job_id) as row:
            recovery.assert_execution(self, session, row)
            if row["claim_token"] != token or row["state"] not in ("running", "cancellation_requested") or row["lease_until"] <= self.clock():
                raise RuntimeFault("worker_lease_lost", 409)
            approval = self._approval(session, row) if row["kind"] in MUTATING_KINDS else None
            # A read-only receipt walk can visit thousands of entries. Keep the
            # locked, authenticated check per entry. Only the redundant SQLite
            # write may be omitted, for at most a second or 1/6 of a lease.
            if receipt_scan and session.dialect == "sqlite":
                remaining = row["lease_until"] - self.clock()
                if remaining <= 0:
                    raise RuntimeFault("worker_lease_lost", 409)
                fresh = lease_seconds - min(1.0, lease_seconds / 6) < remaining <= lease_seconds
            else:
                fresh = False
            if not fresh:
                session.execute("UPDATE axiom_runtime_jobs SET lease_until=?,updated_at=? WHERE id=?", (self.clock() + lease_seconds, self.clock(), job_id))
                self._seal_state(session, job_id)
            return bool(row["cancellation_requested"]) or (row["kind"] in MUTATING_KINDS and (approval is None or approval["revoked_at"] is not None))

    def _finish(self, job_id, token, *, state, result=None, error=None):
        raw = self.store.encode_document(result, table="jobs", column="result", record_id=job_id) if result is not None else None
        with self.store.transaction() as session:
            row = self._row(session, job_id, locked=True)
            recovery.assert_execution(self, session, row)
            if row["claim_token"] != token or row["state"] not in ("running", "cancellation_requested") or row["lease_until"] <= self.clock():
                raise RuntimeFault("worker_lease_lost", 409)
            session.execute("UPDATE axiom_runtime_jobs SET state=?,result=?,error=?,worker_id=NULL,claim_token=NULL,lease_until=NULL,updated_at=? WHERE id=?",
                            (state, raw, error, self.clock(), job_id))
            self._event(session, job_id, state, row["worker_id"], {"error": error} if error else {})
            return self._job(session, self._row(session, job_id))

    @contextmanager
    def _publication_guard(self, job_id, token, lease_seconds):
        """Fence a short local publication; never hold across data/network I/O."""
        with self.store.transaction() as session:
            row = self._row(session, job_id, locked=True)
            recovery.assert_execution(self, session, row)
            if (row['claim_token'] != token or row['state'] not in ('running', 'cancellation_requested')
                    or row['lease_until'] <= self.clock()):
                raise RuntimeFault('worker_lease_lost', 409)
            if row['cancellation_requested']:
                raise JobCancelled(cleanup_confirmed=True)
            until = self.clock() + lease_seconds
            session.execute('UPDATE axiom_runtime_jobs SET lease_until=?,updated_at=? WHERE id=?',
                            (until, self.clock(), job_id))
            self._seal_state(session, job_id)
            session.publication_job_id = job_id
            session.publication_actor = row['actor']
            yield {'lease_until': until, 'cancellation_requested': False, 'session': session}
            if self.clock() >= until:
                raise RuntimeFault('worker_lease_lost', 409)

    def run_one(self, handlers, worker_id="worker", lease_seconds=300, *, stop_event=None):
        """Execute one registered callback; never infer cancellation from intent.

        Handlers must bound external work and check cancellation before mutations.
        An unexpected mutation failure is uncertain until separately reconciled.
        This runner does not invent exactly-once semantics for remote providers.
        """
        label(worker_id, maximum=256, code="worker_id_invalid")
        if type(lease_seconds) not in (int, float) or not math.isfinite(lease_seconds) or lease_seconds <= 0:
            raise RuntimeFault("lease_duration_invalid")
        if type(handlers) is not dict or set(handlers) - JOB_KINDS or any(not callable(value) for value in handlers.values()):
            raise RuntimeFault("handler_registry_invalid")
        if stop_event is not None and stop_event.is_set():
            return None
        self.recover()
        claimed = self._claim(worker_id, lease_seconds)
        if claimed is None:
            return None
        job, token = claimed
        if job["kind"] not in handlers:
            return self._finish(job["id"], token, state="failed", error="handler_unavailable")
        stop, lost = threading.Event(), threading.Event()
        publication_scope = threading.local()

        def cancellation_check(*, receipt_scan=False):
            if lost.is_set():
                raise RuntimeFault("worker_lease_lost", 409)
            fence = getattr(publication_scope, 'fence', None)
            if fence is not None:
                # Store publication may check cancellation while this same row
                # is locked. Do not start a nested heartbeat/SQLite transaction.
                if self.clock() >= fence['lease_until']:
                    raise RuntimeFault('worker_lease_lost', 409)
                return bool(fence['cancellation_requested']) or bool(stop_event is not None and stop_event.is_set())
            if stop_event is not None and stop_event.is_set():
                self.cancel(job["id"], actor=worker_id)
            if receipt_scan:
                return self._heartbeat(job["id"], token, lease_seconds, transaction=checkpoint, receipt_scan=True)
            return self._heartbeat(job["id"], token, lease_seconds, transaction=checkpoint)

        @contextmanager
        def publication_session():
            if getattr(publication_scope, 'fence', None) is not None:
                raise RuntimeFault('publication_guard_nested', 409)
            if lost.is_set():
                raise RuntimeFault('worker_lease_lost', 409)
            with self._publication_guard(job['id'], token, lease_seconds) as fence:
                publication_scope.fence = fence
                try:
                    if cancellation_check():
                        raise JobCancelled(cleanup_confirmed=True)
                    yield fence['session']
                finally:
                    del publication_scope.fence

        @contextmanager
        def publication_guard():
            # Preserve the existing no-value publication capability contract.
            with publication_session():
                yield

        # Trusted in-process capability, never included in a job or HTTP body.
        if self.store.dialect == "sqlite":
            cancellation_check.receipt_scan = partial(cancellation_check, receipt_scan=True)
        cancellation_check.publication_guard = publication_guard
        cancellation_check.publication_session = publication_session

        def heartbeat():
            while not stop.wait(min(lease_seconds / 3, 10)):
                try:
                    self._heartbeat(job["id"], token, lease_seconds)
                except Exception:
                    lost.set()
                    return

        renewal = threading.Thread(target=heartbeat, name="axiom-job-lease", daemon=True)
        renewal.start()
        try:
            with self.store.heartbeat_transactions() as checkpoint:
                if cancellation_check():
                    # No callback was started: there are no handler processes or
                    # remote effects to clean up for this execution attempt.
                    return self._finish(job["id"], token, state="cancelled")
                result = handlers[job["kind"]](job, cancellation_check)
            if type(result) is not dict:
                raise RuntimeFault("handler_result_invalid")
            canonical_json(result)
            # A normal return represents completed work, including completion
            # which won a race against a cancellation request.
            return self._finish(job["id"], token, state="succeeded", result=result)
        except JobCancelled as error:
            state = "cancelled" if error.cleanup_confirmed else "outcome_unknown"
            return self._finish(job["id"], token, state=state, error=None if error.cleanup_confirmed else "cleanup_unconfirmed")
        except MutationNotStarted as error:
            return self._finish(job["id"], token, state="failed", error=error.code)
        except Exception as error:
            if isinstance(error, RuntimeFault) and error.code == "worker_lease_lost":
                # A stale worker must not overwrite recovery or another claim.
                return self.get(job["id"])
            state = "outcome_unknown" if job["kind"] in MUTATING_KINDS else "failed"
            code = error.code if isinstance(error, RuntimeFault) else "handler_failed"
            return self._finish(job["id"], token, state=state, error=code)
        finally:
            stop.set()
            renewal.join(timeout=10)
