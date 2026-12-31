"""Actual fenced encrypted store bounds; body fixtures are storage-port-only.

These arbitrary byte bodies are NOT joined records/accepted native results. The
separate common-service tests exercise actual typed report/intake acceptance.
"""
import base64
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import repository_identity, principal_key
from lib.axiom_runtime.evidence import EvidenceError
from lib.axiom_runtime.native_result_intake import _ref


class JoinedReceiptNamespaceTests(unittest.TestCase):
    def test_exact_caps_namespace_profile_and_finished_dependency_on_real_job_fence(self):
        with tempfile.TemporaryDirectory(prefix='axiom-joined-receipt-cap-') as name:
            repo={'provider':'github','instance':'https://github.com','native_id':'901','path':'SYNTHETIC/receipt-cap'}
            identifier=repository_identity(repo)[0]
            config={'state_root':str(Path(name)/'state'),'database':{'driver':'sqlite'},'repositories':[repo],
                'evidence_key_base64':base64.b64encode(os.urandom(32)).decode(),
                'oidc':{'issuer':'https://identity.example','audience':'test','jwks_url':'https://identity.example/jwks','grants':{'operator':{identifier:['operator']}}}}
            app=create_runtime(config)
            try:
                actor=principal_key('https://identity.example','operator')
                queued=app.jobs.submit('intake_evidence',identifier,{'content_base64':'eA==','metadata':{}},actor=actor,idempotency_key='store-cap-only')
                root=app.evidence.root
                def tree():return {p.relative_to(root).as_posix():(p.stat().st_mode,p.stat().st_size,hashlib.sha512(p.read_bytes()).hexdigest()) for p in root.rglob('*') if p.is_file()}
                def handler(job,cancelled):
                    profile='native-manual-joined-assurance-intake-v1';processing='1'*64
                    metadata={'profile':profile,'classification':'recorded_manual_result','processing_key':processing}
                    def put(purpose,key,body,meta):
                        return app.evidence.put_deterministic(identifier,purpose=purpose,key=key,content=body,metadata=meta,
                            check=cancelled,publish_guard=cancelled.publication_guard)
                    body=b'X'*(512*1024)
                    own=put('native-manual-joined-record-v1',processing,body,metadata)
                    repeated=put('native-manual-joined-record-v1',processing,body,metadata)
                    self.assertEqual(own['outcome'],'created');self.assertEqual(repeated['outcome'],'duplicate')
                    self.assertEqual(_ref(own['receipt']),_ref(repeated['receipt']))
                    self.assertEqual(app.evidence.get(identifier,own['receipt']['id'])[0],body)
                    cases=[('native-manual-joined-record-v1','2'*64,b'X'*(512*1024+1),metadata),
                           ('native-manual-record-v1','3'*64,b'X'*(128*1024+1),{**metadata,'profile':'native-manual-devsecops-l1-intake-v1'}),
                           ('native-manual-record-v1','4'*64,b'x',metadata),
                           ('native-manual-joined-record-v1','5'*64,b'x',{**metadata,'profile':'native-manual-domain-intake-v1'}),
                           ('unregistered-purpose','6'*64,b'x',metadata)]
                    for purpose,key,raw,meta in cases:
                        before=tree()
                        with self.subTest(purpose=purpose,key=key),self.assertRaises(EvidenceError):put(purpose,key,raw,meta)
                        self.assertEqual(tree(),before)
                    finished={'profile':profile,'classification':'local_native_intake_attempt','processing_key':processing,'phase':'finished','owned_core':_ref(own['receipt'])}
                    wrong={**finished,'owned_core':{**finished['owned_core'],'id':app.evidence._deterministic_id(identifier,'native-manual-record-v1',processing)}}
                    before=tree()
                    with self.assertRaisesRegex(EvidenceError,'owned_core_invalid'):put('native-manual-joined-attempt-v1','7'*64,b'{}',wrong)
                    self.assertEqual(tree(),before)
                    correct=put('native-manual-joined-attempt-v1','8'*64,b'{}',finished)
                    self.assertEqual(correct['outcome'],'created')
                    self.assertEqual(app.evidence.DETERMINISTIC_CAPS['native-manual-record-v1'],128*1024)
                    return {'scope':'storage_port_only_no_typed_acceptance','record':_ref(own['receipt'])}
                done=app.jobs.run_one({'intake_evidence':handler})
                self.assertEqual(done['id'],queued['id']);self.assertEqual(done['state'],'succeeded',done['error'])
            finally:app.close()
