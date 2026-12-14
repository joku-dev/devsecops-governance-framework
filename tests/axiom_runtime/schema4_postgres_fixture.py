"""Explicit least-privilege mapping for one task-owned disposable PG17 server.

Test setup only. No operational configuration, role changes, CREATE DATABASE,
foreign-table cleanup, or authority marker tables are supported here.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import stat

OWNER = 'axiom_schema4_test_owner'
KINDS = ('main', 'proof', 'restore', 'package')
ENV = 'AXIOM_SCHEMA4_TEST_POSTGRES_CONFIG'


def fail():
    # Never render an untrusted path, DSN, password or database exception.
    raise RuntimeError('explicit_schema4_disposable_postgres_refused') from None


def _pairs(rows):
    answer = {}
    for key, value in rows:
        if key in answer: fail()
        answer[key] = value
    return answer


def _read(path):
    try:
        path = Path(path)
        if not path.is_absolute(): fail()
        parent = path.parent.lstat()
        if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid()
                or stat.S_IMODE(parent.st_mode) != 0o700): fail()
        stable = lambda value: (value.st_dev,value.st_ino,value.st_mode,value.st_nlink,value.st_uid,value.st_gid,value.st_size,value.st_mtime_ns,value.st_ctime_ns)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 65536): fail()
            raw = os.read(fd, 65537)
            if (len(raw) != info.st_size or stable(os.fstat(fd)) != stable(info)
                    or stable(path.lstat()) != stable(info) or stable(path.parent.lstat()) != stable(parent)): fail()
        finally: os.close(fd)
        value = json.loads(raw, object_pairs_hook=_pairs,
            parse_constant=lambda _: fail())
        if type(value) is not dict or set(value) != {'schema_version','owner','nonce','claim',*(k + '_dsn' for k in KINDS)}: fail()
        if type(value['schema_version']) is not int or value['schema_version'] != 1 or value['owner'] != OWNER: fail()
        if type(value['nonce']) is not str or not re.fullmatch('[0-9a-f]{8}', value['nonce']): fail()
        if type(value['claim']) is not str or not re.fullmatch('AXIOM exclusive schema4 SYN test ' + value['nonce'] + '[0-9a-f]{24}', value['claim']): fail()
        from psycopg.conninfo import conninfo_to_dict
        parsed = []
        for kind in KINDS:
            dsn = value[kind + '_dsn']
            if type(dsn) is not str or not 1 <= len(dsn) <= 8192: fail()
            parts = conninfo_to_dict(dsn)
            if set(parts) - {'host','port','user','password','dbname','connect_timeout','sslmode','application_name'}: fail()
            if (parts.get('host') != '127.0.0.1' or parts.get('user') != OWNER
                    or parts.get('dbname') != 'axiom_schema4_test_' + kind + '_' + value['nonce']
                    or not re.fullmatch('[0-9]{1,5}', parts.get('port',''))
                    or not 1 <= int(parts['port']) <= 65535): fail()
            parsed.append((parts['host'],parts['port'],parts['user']))
        if len(set(parsed)) != 1: fail()
        return path, value
    except RuntimeError: raise
    except Exception: fail()


@dataclass(frozen=True)
class Mapping:
    path: Path
    nonce: str
    claim: str
    dsns: dict = field(repr=False)

    def dsn(self, kind):
        if kind not in KINDS: fail()
        return self.dsns[kind]

    @contextmanager
    def connection(self, kind):
        import psycopg
        db = None
        try:
            db = psycopg.connect(self.dsn(kind), autocommit=True, connect_timeout=5,
                options='-c lock_timeout=1500 -c statement_timeout=5000')
            expected = 'axiom_schema4_test_' + kind + '_' + self.nonce
            row = db.execute("SELECT current_database(),current_user,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()").fetchone()
            if row != (expected, OWNER, OWNER, self.claim) or not 170000 <= db.info.server_version < 180000: fail()
            privileges = db.execute('SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=current_user').fetchone()
            if privileges != (False,)*5: fail()
            if db.execute('SELECT 1 FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() LIMIT 1').fetchone(): fail()
            yield db
        except RuntimeError: raise
        except Exception: fail()
        finally:
            if db is not None: db.close()

    def preflight(self, kinds=KINDS, *, empty=False):
        from lib.axiom_runtime.snapshots import TABLES, schema_for, _check_database_layout
        for kind in kinds:
            with self.connection(kind) as db:
                rows = db.execute("SELECT n.nspname,c.relname,pg_get_userbyid(c.relowner),c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname<>'information_schema' AND c.relkind IN ('r','p','v','m','S','f') ORDER BY 1,2").fetchall()
                if any(schema != 'public' or owner != OWNER or name not in TABLES or relkind != 'r' for schema,name,owner,relkind in rows): fail()
                names = {row[1] for row in rows}
                if not names: continue
                if empty or 'axiom_runtime_schema' not in names: fail()
                versions = db.execute('SELECT singleton,version FROM axiom_runtime_schema').fetchall()
                if len(versions) != 1 or versions[0][0] != 1 or type(versions[0][1]) is not int or versions[0][1] not in (2,3,4): fail()
                if names != set(schema_for(versions[0][1])[1]): fail()
                _check_database_layout(db, 'postgresql', versions[0][1])

    def clean(self, kinds):
        # Inspect the complete mapped corpus before the first destructive action.
        self.preflight(kinds)
        from lib.axiom_runtime.snapshots import TABLES
        for kind in kinds:
            with self.connection(kind) as db:
                db.execute('DROP TABLE IF EXISTS ' + ','.join(reversed(TABLES)))
        self.preflight(kinds, empty=True)


def load(path=None, *, empty=False):
    selected = path if path is not None else os.environ.get(ENV)
    if not selected: fail()
    path, value = _read(selected)
    answer = Mapping(path, value['nonce'], value['claim'], {k:value[k+'_dsn'] for k in KINDS})
    answer.preflight(empty=empty)
    return answer
