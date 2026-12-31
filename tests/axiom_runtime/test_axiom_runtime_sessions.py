"""Atomic bounded identity-session admission, expiry, encryption and replay."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch

from lib.axiom_runtime.contracts import RuntimeFault
from lib.axiom_runtime.store import PostgresStore, SQLiteStore


class SessionCapacityTests(unittest.TestCase):
    def exercise(self, factory):
        store=factory()
        prefix=uuid.uuid4().hex
        with store.transaction(write=False) as session:
            initial=session.execute('SELECT COUNT(*) AS count FROM axiom_runtime_sessions WHERE expires_at>?',(time.time(),)).fetchone()['count']
        def insert(i):
            identifier=prefix+'-'+str(i)
            try:
                factory().session_put(identifier,{'secret':'SESSION_SECRET'},expires_at=time.time()+300,capacity=initial+2)
                return identifier
            except RuntimeFault as error:
                self.assertEqual(error.code,'session_capacity_exceeded')
                return None
        with ThreadPoolExecutor(max_workers=8) as executor:
            admitted=list(filter(None,executor.map(insert,range(16))))
        self.assertEqual(len(admitted),2)
        for identifier in admitted:
            self.assertEqual(store.session_pop(identifier),{'secret':'SESSION_SECRET'})
            self.assertIsNone(store.session_pop(identifier))
        store.session_put(prefix+'-expired',{},expires_at=time.time()+1,capacity=initial+1)
        with patch('lib.axiom_runtime.store.time.time',return_value=time.time()+2):
            store.session_put(prefix+'-replacement',{},expires_at=time.time()+300,capacity=initial+1)
        self.assertIsNone(store.session_get(prefix+'-expired'))
        store.session_delete(prefix+'-replacement')

    def test_sqlite_capacity_is_atomic_across_independent_stores(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'sessions.sqlite'
            self.exercise(lambda:SQLiteStore(path,encryption_key=bytes(range(32))))
            self.assertNotIn(b'SESSION_SECRET',path.read_bytes())

    @unittest.skipUnless(os.environ.get('AXIOM_RUNTIME_TEST_POSTGRES_DSN'),'PostgreSQL integration DSN is not configured')
    def test_postgresql_capacity_is_atomic_across_independent_stores(self):
        self.exercise(lambda:PostgresStore(os.environ['AXIOM_RUNTIME_TEST_POSTGRES_DSN'],encryption_key=bytes(range(32))))
