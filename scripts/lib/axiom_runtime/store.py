"""Transactional runtime state; PostgreSQL production and SQLite reference.

The runtime owns only its prefixed tables. It never writes governance source
registers, released baselines, historical result indexes, or the legacy intake DB.

Authenticated records reject partial substitution, not coherent replay of a
complete older job history or database snapshot. Such rollback detection needs
an independently anchored monotonic checkpoint and recovery policy.

Schema 2 authenticates job identity, execution state, event context and approval
documents against partial SQL reassignment or replay. It cannot detect restoration
of a complete coherent older job history or database snapshot: that requires a separately held
monotonic checkpoint. These records are operational evidence, not nonrepudiation
or independent human approval. Version 1 startup requires explicit migration.
"""
from __future__ import annotations

from contextlib import contextmanager
import base64
import json
import math
import os
from pathlib import Path
import sqlite3
import threading
import time
import uuid

from .contracts import RuntimeFault, canonical_json, label

# Version 2 adds authenticated immutable job headers, mutable execution state,
# event context and approval documents.
# Existing v1 databases require an explicit audited migration; old history is
# never silently resealed or rewritten during startup.
SCHEMA_VERSION = 4
# Exact historic schema remains available to authenticated v2 restore/migration.
SCHEMA_V2 = (
    "CREATE TABLE IF NOT EXISTS axiom_runtime_schema (singleton INTEGER PRIMARY KEY, version INTEGER NOT NULL)",
    """CREATE TABLE IF NOT EXISTS axiom_runtime_repositories (
        id TEXT PRIMARY KEY, identity TEXT NOT NULL UNIQUE, document TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS axiom_runtime_jobs (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, repository_id TEXT NOT NULL REFERENCES axiom_runtime_repositories(id),
        payload TEXT NOT NULL, actor TEXT NOT NULL, idempotency_key TEXT NOT NULL,
        request_digest TEXT NOT NULL, plan_digest TEXT NOT NULL, header TEXT NOT NULL, state_document TEXT NOT NULL,
        state TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL,
        attempt INTEGER NOT NULL DEFAULT 0, result TEXT, error TEXT,
        worker_id TEXT, lease_until DOUBLE PRECISION, claim_token TEXT,
        cancellation_requested INTEGER NOT NULL DEFAULT 0,
        UNIQUE(actor, repository_id, idempotency_key))""",
    "CREATE INDEX IF NOT EXISTS axiom_runtime_runnable ON axiom_runtime_jobs(state, created_at, id)",
    """CREATE TABLE IF NOT EXISTS axiom_runtime_events (
        job_id TEXT NOT NULL REFERENCES axiom_runtime_jobs(id), sequence INTEGER NOT NULL,
        timestamp DOUBLE PRECISION NOT NULL, kind TEXT NOT NULL, actor TEXT NOT NULL, data TEXT NOT NULL,
        PRIMARY KEY(job_id, sequence))""",
    """CREATE TABLE IF NOT EXISTS axiom_runtime_approvals (
        job_id TEXT PRIMARY KEY REFERENCES axiom_runtime_jobs(id), actor TEXT NOT NULL,
        plan_digest TEXT NOT NULL, approved_at DOUBLE PRECISION NOT NULL,
        revoked_at DOUBLE PRECISION, revoked_by TEXT, document TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS axiom_runtime_sessions (
        id TEXT PRIMARY KEY, document TEXT NOT NULL, expires_at DOUBLE PRECISION NOT NULL)""",
)
PROOF_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS axiom_runtime_assurance_proofs (
        id TEXT PRIMARY KEY, repository_id TEXT NOT NULL REFERENCES axiom_runtime_repositories(id),
        request_digest TEXT NOT NULL, document TEXT NOT NULL,
        UNIQUE(repository_id,id))""",
    """CREATE TABLE IF NOT EXISTS axiom_runtime_assurance_replay (
        repository_id TEXT NOT NULL, execution_key TEXT NOT NULL,
        first_proof_id TEXT NOT NULL, claim_digest TEXT NOT NULL, document TEXT NOT NULL,
        PRIMARY KEY(repository_id,execution_key),
        FOREIGN KEY(repository_id,first_proof_id) REFERENCES axiom_runtime_assurance_proofs(repository_id,id))""",
)
SCHEMA_V3 = SCHEMA_V2 + PROOF_SCHEMA
HISTORY_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS axiom_runtime_assurance_history_heads (
        scope_id TEXT PRIMARY KEY, sequence BIGINT NOT NULL,
        head_digest TEXT NOT NULL, document TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS axiom_runtime_assurance_history_entries (
        id TEXT PRIMARY KEY, scope_id TEXT NOT NULL REFERENCES axiom_runtime_assurance_history_heads(scope_id),
        sequence BIGINT NOT NULL, repository_id TEXT, document TEXT NOT NULL,
        UNIQUE(scope_id,sequence))""",
)
SCHEMA = SCHEMA_V3 + HISTORY_SCHEMA


class Session:
    """Fixed SQL used by runtime modules; HTTP payloads never become SQL."""

    def __init__(self, connection, dialect):
        self.connection, self.dialect = connection, dialect

    def execute(self, query, parameters=()):
        if self.dialect == "postgresql":
            query = query.replace("?", "%s")
        return self.connection.execute(query, parameters)

    @property
    def lock_row(self):
        return " FOR UPDATE" if self.dialect == "postgresql" else ""

    @property
    def skip_locked(self):
        return " FOR UPDATE SKIP LOCKED" if self.dialect == "postgresql" else ""


class BaseStore:
    dialect = ""
    schema_version = SCHEMA_VERSION

    def _configure_codec(self, encryption_key):
        self._cipher = None
        if encryption_key is not None:
            if type(encryption_key) is not bytes or len(encryption_key) != 32:
                raise RuntimeFault("database_aes256_key_invalid")
            try:
                from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            except ImportError:
                raise RuntimeFault("database_crypto_unavailable", 503) from None
            self._cipher = AESGCM(encryption_key)

    @property
    def encrypted(self):
        return self._cipher is not None

    def encode_document(self, value, *, table, column, record_id):
        """Protect content and its location; indexes contain no raw payloads.

        Ciphertext is bound to the exact table/column/record so moving a sealed
        result into a different job, field or repository fails authentication.
        """
        raw = canonical_json(value).encode("utf-8")
        if self._cipher is None:
            return raw.decode("utf-8")
        nonce = os.urandom(12)
        aad = canonical_json(["axiom-runtime-db-v1", table, column, record_id]).encode("utf-8")
        sealed = self._cipher.encrypt(nonce, raw, aad)
        return json.dumps({"encryption": "A256GCM", "version": 1,
                           "nonce": base64.b64encode(nonce).decode("ascii"),
                           "ciphertext": base64.b64encode(sealed).decode("ascii")}, separators=(",", ":"))

    def decode_document(self, value, *, table, column, record_id):
        try:
            document = json.loads(value)
            encrypted = type(document) is dict and document.get("encryption") == "A256GCM"
            if self._cipher is None:
                if encrypted:
                    raise RuntimeFault("database_decryption_key_required", 503)
                return document
            if not encrypted:
                raise RuntimeFault("database_plaintext_document_rejected", 503)
            if set(document) != {"encryption", "version", "nonce", "ciphertext"} or document["version"] != 1:
                raise ValueError()
            nonce = base64.b64decode(document["nonce"], validate=True)
            sealed = base64.b64decode(document["ciphertext"], validate=True)
            if len(nonce) != 12:
                raise ValueError()
            aad = canonical_json(["axiom-runtime-db-v1", table, column, record_id]).encode("utf-8")
            raw = self._cipher.decrypt(nonce, sealed, aad)
            return json.loads(raw)
        except RuntimeFault:
            raise
        except Exception:
            raise RuntimeFault("database_document_integrity_failed", 503) from None

    def transaction(self, *, write=True):
        return self._transaction(write=write)

    @contextmanager
    def heartbeat_transactions(self):
        yield self.transaction

    @contextmanager
    def _transaction(self, *, write=True, connection=None):
        lease = getattr(self, 'runtime_lease', None)
        if lease is not None:
            lease.assert_current()
        owned = connection is None
        if owned:
            connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE" if self.dialect == "sqlite" and write else "BEGIN")
            if lease is not None and self.dialect == 'postgresql':
                from .snapshots import LEASE_LOCK_KEY
                row = connection.execute('SELECT pg_try_advisory_xact_lock_shared(%s,%s) AS admitted', LEASE_LOCK_KEY).fetchone()
                if row['admitted'] is not True:
                    raise RuntimeFault('snapshot_runtime_operation_excluded', 503)
                lease.assert_current()
            yield Session(connection, self.dialect)
            connection.execute("COMMIT")
        except BaseException:
            try:
                connection.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            if owned:
                connection.close()

    def migrate(self):
        with self.transaction() as session:
            # A transaction-scoped lock makes simultaneous PostgreSQL startup
            # safe, including first creation of the version table.
            if self.dialect == "postgresql":
                session.execute("SELECT pg_advisory_xact_lock(19800817, 1)")
            query = ("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ?" if self.dialect == 'sqlite'
                     else "SELECT tablename FROM pg_tables WHERE schemaname=current_schema() AND tablename LIKE ?")
            existing = {next(iter(item.values())) if hasattr(item, 'values') else item[0]
                        for item in session.execute(query, ('axiom_runtime_%',)).fetchall()}
            if existing and 'axiom_runtime_schema' not in existing:
                raise RuntimeFault('runtime_state_layout_invalid', 503)
            session.execute(SCHEMA[0])
            row = session.execute("SELECT version FROM axiom_runtime_schema WHERE singleton=1").fetchone()
            if row is None and existing:
                raise RuntimeFault("runtime_state_layout_invalid", 503)
            if row and row["version"] != SCHEMA_VERSION:
                raise RuntimeFault("runtime_state_migration_required", 503)
            if row is not None:
                from .snapshots import _check_database_layout
                try: _check_database_layout(session.connection, self.dialect, SCHEMA_VERSION)
                except ValueError:
                    raise RuntimeFault('runtime_state_layout_invalid', 503) from None
            for statement in SCHEMA[1:]:
                session.execute(statement)
            if row is None:
                session.execute("INSERT INTO axiom_runtime_schema(singleton,version) VALUES (1,?)", (SCHEMA_VERSION,))

    def session_put(self, session_id, data, *, expires_at, capacity=None):
        label(session_id, maximum=256, code="session_id_invalid")
        if type(data) is not dict or type(expires_at) not in (float, int) or not math.isfinite(expires_at) or expires_at <= time.time():
            raise RuntimeFault("session_invalid")
        if capacity is not None and (type(capacity) is not int or not 1 <= capacity <= 16384):
            raise RuntimeFault("session_capacity_invalid")
        raw = self.encode_document(data, table="sessions", column="document", record_id=session_id)
        with self.transaction() as session:
            if self.dialect == "postgresql":
                session.execute("SELECT pg_advisory_xact_lock(19800817, 2)")
            session.execute("DELETE FROM axiom_runtime_sessions WHERE expires_at<=?", (time.time(),))
            if capacity is not None:
                count = session.execute("SELECT COUNT(*) AS count FROM axiom_runtime_sessions").fetchone()["count"]
                if count >= capacity:
                    raise RuntimeFault("session_capacity_exceeded", 503)
            cursor = session.execute("INSERT INTO axiom_runtime_sessions(id,document,expires_at) VALUES (?,?,?) ON CONFLICT(id) DO NOTHING",
                                     (session_id, raw, expires_at))
            if cursor.rowcount != 1:
                raise RuntimeFault("session_exists", 409)

    def _session_read(self, session_id, *, remove):
        label(session_id, maximum=256, code="session_id_invalid")
        with self.transaction() as session:
            if remove:
                row = session.execute("DELETE FROM axiom_runtime_sessions WHERE id=? RETURNING document,expires_at", (session_id,)).fetchone()
            else:
                row = session.execute("SELECT document,expires_at FROM axiom_runtime_sessions WHERE id=?" + session.lock_row, (session_id,)).fetchone()
            if row is None:
                return None
            if row["expires_at"] <= time.time():
                if not remove:
                    session.execute("DELETE FROM axiom_runtime_sessions WHERE id=?", (session_id,))
                return None
            return self.decode_document(row["document"], table="sessions", column="document", record_id=session_id)

    def session_get(self, session_id):
        return self._session_read(session_id, remove=False)

    def session_pop(self, session_id):
        return self._session_read(session_id, remove=True)

    def session_delete(self, session_id):
        label(session_id, maximum=256, code="session_id_invalid")
        with self.transaction() as session:
            session.execute("DELETE FROM axiom_runtime_sessions WHERE id=?", (session_id,))

    def close(self):
        pass


class SQLiteStore(BaseStore):
    """Portable local/reference backend. Production deployments use PostgreSQL."""

    dialect = "sqlite"

    def __init__(self, path, *, encryption_key=None, runtime_lease=None):
        self.runtime_lease = runtime_lease
        self._configure_codec(encryption_key)
        self._keeper = None
        if str(path) == ":memory:":
            self.path = "file:axiom-runtime-" + uuid.uuid4().hex + "?mode=memory&cache=shared"
            self._uri = True
            self._keeper = self._connect()
        else:
            path = Path(path)
            if path.is_symlink():
                raise RuntimeFault("runtime_state_path_unsafe")
            path = path.resolve()
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.path, self._uri = str(path), False
        self.migrate()
        if not self._uri:
            Path(self.path).chmod(0o600)
            connection = self._connect()
            try:
                connection.execute("PRAGMA journal_mode=WAL")
            finally:
                connection.close()

    def _connect(self):
        connection = sqlite3.connect(self.path, uri=self._uri, timeout=30, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=30000")
        return connection

    @contextmanager
    def heartbeat_transactions(self):
        """Keep the WAL open for the job without sharing any transaction."""
        if self._uri:
            yield self.transaction
            return
        if self.runtime_lease is not None:
            self.runtime_lease.assert_current()
        keeper = self._connect()
        try:
            # Finish the read before dispatch. No read snapshot pins the WAL.
            # Even the first checkpoint uses its own connection and lease.
            keeper.execute("SELECT 1 FROM sqlite_master LIMIT 1").close()
            yield self.transaction
        finally:
            keeper.close()

    def close(self):
        if self._keeper is not None:
            self._keeper.close()
            self._keeper = None


class PostgresStore(BaseStore):
    dialect = "postgresql"

    def __init__(self, dsn, *, encryption_key=None, runtime_lease=None):
        self.runtime_lease = runtime_lease
        self._configure_codec(encryption_key)
        label(dsn, maximum=8192, code="runtime_database_configuration_invalid")
        self.dsn = dsn
        self.migrate()

    @contextmanager
    def heartbeat_transactions(self):
        """Reuse only the worker thread's transport during one claimed job.

        Each checkpoint starts a new transaction and Session. Renewal threads,
        nested calls and publication never borrow an active transaction.
        """
        owner = threading.current_thread()
        connection = None
        busy = False
        active = True

        @contextmanager
        def checkpoint():
            nonlocal connection, busy
            if threading.current_thread() is not owner or busy or not active:
                with self.transaction() as session:
                    yield session
                return
            busy = True
            try:
                if connection is None:
                    if self.runtime_lease is not None:
                        self.runtime_lease.assert_current()
                    connection = self._connect()
                with self._transaction(connection=connection) as session:
                    yield session
            except BaseException:
                # A failed BEGIN, stream, commit or rollback must never leave
                # an ambiguous session available for the next checkpoint.
                if connection is not None:
                    failed, connection = connection, None
                    failed.close()
                raise
            finally:
                busy = False

        try:
            yield checkpoint
        finally:
            active = False
            if connection is not None:
                connection.close()

    def _connect(self):
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError:
            raise RuntimeFault("postgresql_driver_unavailable", 503) from None
        try:
            return psycopg.connect(self.dsn, autocommit=True, row_factory=dict_row, connect_timeout=10)
        except psycopg.Error:
            # DSNs and driver error text can contain deployment credentials.
            raise RuntimeFault("runtime_database_unavailable", 503) from None


class ReadOnlySQLiteStore(BaseStore):
    """Authenticated staged snapshot view; never initializes or repairs schema."""
    dialect = 'sqlite'

    def __init__(self, path, key, *, schema_version):
        if schema_version not in (2, 3, 4):
            raise RuntimeFault('runtime_state_migration_required', 503)
        self.path = Path(path)
        self.schema_version = schema_version
        self._configure_codec(key)

    def _connect(self):
        connection = sqlite3.connect(self.path.as_uri() + '?mode=ro&immutable=1', uri=True,
                                     isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys=ON')
        return connection
