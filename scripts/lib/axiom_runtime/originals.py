"""Versioned immutable streaming originals, separate from byte-oriented evidence v1.

Only trusted composition supplies readers, checkpoints and publication guards.
A readable handle is released after complete GCM/tag and both content hashes.
No content deduplication, request paths, producer authority or automatic cleanup
of a different attempt. Crashed staging is deliberately visible to operators.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .crypto import canonical_bytes
from .contracts import RuntimeFault

PROFILE = 'axiom-original-stream-v1'
RECEIPT_PROFILE = 'axiom-original-receipt-v2'
RESERVATION_PROFILE = 'axiom-original-reservation-v2'
SIGNING_CONTEXT = {'purpose': 'axiom-original-manifest', 'profile': RECEIPT_PROFILE}
CHUNK_BYTES = 1024 * 1024
MAX_ORIGINAL_BYTES = 2 * 1024**3 + 128 * 1024**2
MAX_RECEIPT_BYTES = 1024 * 1024
MAX_ENTRIES = 100000
MAX_RECOVERY_RESULTS = 1000
MAX_RESERVATION_BYTES = 16 * 1024
_ID = re.compile('[a-f0-9]{32}')
_HEX512 = re.compile('[a-f0-9]{128}')


def _fail(code, status=409):
    raise RuntimeFault('original_' + code, status)


def _private(info, *, directory=False):
    if ((not stat.S_ISDIR(info.st_mode) if directory else not stat.S_ISREG(info.st_mode))
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077
            or not directory and info.st_nlink != 1):
        _fail('private_storage_required')


def _json(raw):
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out: _fail('duplicate_key')
            out[key] = value
        return out
    try:
        value = json.loads(raw, object_pairs_hook=pairs,
            parse_constant=lambda _: _fail('nonfinite_json'))
        if canonical_bytes(value) != raw: _fail('noncanonical_record')
        return value
    except (ValueError, TypeError, UnicodeError, RecursionError):
        _fail('record_invalid')


def _names(directory,limit=MAX_ENTRIES):
    names=[]
    with os.scandir(directory) as entries:
        for entry in entries:
            if len(names)>=limit:_fail('entry_limit',413)
            names.append(entry.name)
    return names


def _key(key, object_id, *, purpose=b'object', deployment_id, key_id):
    return HKDF(algorithm=hashes.SHA512(), length=32,
        salt=bytes.fromhex(object_id), info=canonical_bytes([PROFILE,purpose.decode(),deployment_id,key_id])).derive(key)


def _repo(repository_id):
    if (type(repository_id) is not str or not repository_id or len(repository_id)>1024
            or any(ord(c)<32 for c in repository_id)):
        _fail('repository_invalid', 400)
    return hashlib.sha512(repository_id.encode()).hexdigest()


def _object_aad(repository_id, evidence_id, object_id, deployment_id, key_id):
    return canonical_bytes([PROFILE, deployment_id, key_id, repository_id, evidence_id, object_id])


def _receipt_aad(repository_id, evidence_id, deployment_id, key_id):
    return canonical_bytes([RECEIPT_PROFILE, deployment_id, key_id, repository_id, evidence_id])


def manifest_message(record):
    """New explicit manifest signature message, never a hash posing as v1 bytes."""
    return canonical_bytes({key: value for key, value in record.items()
                            if key not in ('signature', 'verification')})


@dataclass(frozen=True)
class VerifiedOriginal:
    stream: object
    receipt: dict

    @property
    def size_bytes(self): return self.receipt['size_bytes']
    @property
    def content_digest(self): return self.receipt['content_digest']
    @property
    def sha256(self): return self.receipt['sha256']


class OriginalStore:
    def __init__(self, root, key, *, quota_bytes, deployment_id, key_id, max_original_bytes=MAX_ORIGINAL_BYTES,
                 signer=None, create=True, writable=None, admission_check=None):
        if type(key) is not bytes or len(key)!=32: _fail('aes256_key_required', 400)
        if (type(max_original_bytes) is not int or not 1<=max_original_bytes<=MAX_ORIGINAL_BYTES
                or type(quota_bytes) is not int or quota_bytes<1):
            _fail('budget_invalid', 400)
        if any(type(v) is not str or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,127}',v) for v in (deployment_id,key_id)):_fail('context_invalid',400)
        self.deployment_id,self.key_id=deployment_id,key_id
        self.root=Path(root); self.key=key; self.quota_bytes=quota_bytes
        if type(create) is not bool or writable is not None and type(writable) is not bool:_fail('mode_invalid',400)
        self.max_original_bytes=max_original_bytes; self.signer=signer; self.writable=create if writable is None else writable
        if admission_check is not None and not callable(admission_check):_fail('admission_callback_invalid',400)
        self.admission_check=admission_check
        self.root_fd=None
        if not self.root.is_absolute() or self.root.is_symlink(): _fail('private_root_required')
        if create: self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        try:
            self.root_fd=os.open(self.root, self._dirflags()); _private(os.fstat(self.root_fd),directory=True)
            for name in ('objects','receipts','staging'):
                descriptor=self._directory(self.root_fd,name,create=create);os.close(descriptor)
            if create:
                try: fd=os.open('.quota.lock',os.O_RDWR|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=self.root_fd)
                except FileExistsError: fd=os.open('.quota.lock',os.O_RDWR|getattr(os,'O_NOFOLLOW',0),dir_fd=self.root_fd)
                _private(os.fstat(fd));os.close(fd)
            self.assert_current()
        except BaseException:
            self.close();raise

    @staticmethod
    def _dirflags(): return os.O_RDONLY|os.O_DIRECTORY|getattr(os,'O_NOFOLLOW',0)

    def _directory(self,parent,name,*,create=False):
        if create:
            try:os.mkdir(name,0o700,dir_fd=parent)
            except FileExistsError:pass
        fd=os.open(name,self._dirflags(),dir_fd=parent)
        try:_private(os.fstat(fd),directory=True)
        except BaseException:os.close(fd);raise
        return fd

    def assert_current(self):
        if self.root_fd is None: _fail('store_closed')
        try:
            actual=os.stat(self.root,follow_symlinks=False);opened=os.fstat(self.root_fd)
            _private(actual,directory=True);_private(opened,directory=True)
            if (actual.st_dev,actual.st_ino)!=(opened.st_dev,opened.st_ino): _fail('root_replaced')
        except OSError:_fail('root_unavailable')

    def close(self):
        if self.root_fd is not None:os.close(self.root_fd);self.root_fd=None
    def __enter__(self):return self
    def __exit__(self,*_):self.close()

    @contextmanager
    def _lock(self):
        self.assert_current()
        if not self.writable:_fail('readonly_store')
        fd=os.open('.quota.lock',os.O_RDWR|getattr(os,'O_NOFOLLOW',0),dir_fd=self.root_fd)
        try:
            _private(os.fstat(fd));fcntl.flock(fd,fcntl.LOCK_EX)
            actual=os.stat('.quota.lock',dir_fd=self.root_fd,follow_symlinks=False)
            if (actual.st_dev,actual.st_ino)!=(os.fstat(fd).st_dev,os.fstat(fd).st_ino):_fail('lock_replaced')
            yield
        finally:os.close(fd)

    @staticmethod
    def _read(directory,name,limit):
        fd=os.open(name,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0),dir_fd=directory)
        with os.fdopen(fd,'rb') as stream:
            _private(os.fstat(stream.fileno()))
            raw=stream.read(limit+1)
            if len(raw)>limit:_fail('record_limit')
            return raw

    @staticmethod
    def _write(directory,name,raw):
        temporary='.'+name+'.'+uuid.uuid4().hex+'.tmp'
        fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=directory)
        try:
            with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
            try:os.stat(name,dir_fd=directory,follow_symlinks=False)
            except FileNotFoundError:pass
            else:_fail('record_collision')
            # Callers own a fresh UUID namespace or hold the publication lock.
            # Rename publishes the complete small record in one filesystem step.
            os.rename(temporary,name,src_dir_fd=directory,dst_dir_fd=directory);os.fsync(directory)
        finally:
            try:os.unlink(temporary,dir_fd=directory)
            except FileNotFoundError:pass

    def _reservation(self,directory,name):
        identifier=name[:-8];raw=self._read(directory,name,MAX_RESERVATION_BYTES+32)
        try:
            if not _ID.fullmatch(identifier):_fail('reservation_invalid')
            if raw[:4]==b'AXQ2':
                value=_json(AESGCM(_key(self.key,identifier,purpose=b'reservation-v2',deployment_id=self.deployment_id,key_id=self.key_id)).decrypt(
                    raw[4:16],raw[16:],canonical_bytes([RESERVATION_PROFILE,self.deployment_id,self.key_id,identifier])))
                if (type(value) is not dict or set(value)!={'version','profile','bytes','attempt_id','staged_id','repository_id','actor','idempotency_key'}
                        or type(value['version']) is not int or value['version']!=2 or value['profile']!=RESERVATION_PROFILE
                        or any(type(value[field]) is not str or not value[field] or len(value[field])>1024 for field in ('actor','idempotency_key'))):_fail('reservation_invalid')
            elif raw[:4]==b'AXQ1':
                # Explicit legacy read, never rewrite/relabel an existing stage.
                value=_json(AESGCM(_key(self.key,identifier,purpose=b'reservation',deployment_id=self.deployment_id,key_id=self.key_id)).decrypt(
                    raw[4:16],raw[16:],canonical_bytes([PROFILE,'reservation',self.deployment_id,self.key_id,identifier])))
                if type(value) is not dict or set(value)!={'bytes','attempt_id','staged_id','repository_id'}:_fail('reservation_invalid')
            else:_fail('reservation_invalid')
            if (type(value['bytes']) is not int or not 0<=value['bytes']<=self.max_original_bytes+3*MAX_RECEIPT_BYTES+4096
                    or type(value['attempt_id']) is not str or not value['attempt_id']
                    or value['staged_id'] is not None and (type(value['staged_id']) is not str or not _ID.fullmatch(value['staged_id']))):_fail('reservation_invalid')
            _repo(value['repository_id'])
            return value
        except (InvalidTag,ValueError,TypeError):_fail('reservation_integrity_invalid')

    def _reservation_owner(self,value,identifier):
        if value.get('profile')==RESERVATION_PROFILE:
            return value['repository_id'],value['actor'],value['idempotency_key']
        if value['staged_id'] is None:return None
        try:staged=self._load_stage(value['repository_id'],value['staged_id'],'.stage')
        except RuntimeFault:return None
        if (staged['id']!=value['staged_id'] or staged['object_id']!=identifier
                or staged['repository_id']!=value['repository_id'] or staged['attempt_id']!=value['attempt_id']):_fail('reservation_binding_mismatch')
        return value['repository_id'],staged['actor'],staged['idempotency_key']

    def _staging_usage(self, directory, *, reserving):
        names = _names(directory)
        total = 0
        covered = set()
        # The quota lock keeps reservations stable during admission. Charge
        # their authenticated limits even if a reader has unlinked its scratch
        # file or an importer has renamed its temporary stage metadata.
        for name in names:
            if not name.endswith('.reserve'):
                continue
            _private(os.stat(name, dir_fd=directory, follow_symlinks=False))
            value = self._reservation(directory, name)
            total += value['bytes']
            if reserving:
                identifier = name[:-8]
                if value['staged_id'] is None:
                    covered.add(identifier + '.scratch')
                else:
                    covered.add(identifier + '.data')
                    covered.add(value['staged_id'] + '.stage')
        for name in names:
            if name.endswith('.reserve'):
                continue
            temporary = re.fullmatch(r'\.([a-f0-9]{32}\.(?:stage|publication|reserve))\.[a-f0-9]{32}\.tmp', name)
            if not temporary and not re.fullmatch(r'[a-f0-9]{32}\.(?:data|scratch|stage|publication)', name):
                _fail('unexpected_storage_entry')
            try:
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                # Only live, separately charged entries may disappear. Offline
                # inventory, published records and unknown names stay strict.
                if (temporary[1] if temporary else name) not in covered:
                    raise
            else:
                _private(info)
        return total

    def _usage(self, *, reserving=False):
        total=0
        for folder in ('objects','receipts','staging'):
            fd=self._directory(self.root_fd,folder)
            try:
                if folder=='staging':
                    total += self._staging_usage(fd, reserving=reserving)
                elif folder=='receipts':
                    for repo in _names(fd):
                        if not _HEX512.fullmatch(repo):_fail('unexpected_storage_entry')
                        child=self._directory(fd,repo)
                        try:
                            for name in _names(child):
                                info=os.stat(name,dir_fd=child,follow_symlinks=False);_private(info);total+=info.st_size
                        finally:os.close(child)
                else:
                    for name in _names(fd):
                        info=os.stat(name,dir_fd=fd,follow_symlinks=False);_private(info);total+=info.st_size
            finally:os.close(fd)
        return total

    def _reserve(self,identifier,size,attempt_id,staged_id=None,repository_id=None,actor=None,idempotency_key=None):
        with self._lock():
            if self._usage(reserving=True)+size>self.quota_bytes:_fail('quota_exceeded',413)
            fd=self._directory(self.root_fd,'staging')
            try:
                nonce=os.urandom(12)
                raw=b'AXQ2'+nonce+AESGCM(_key(self.key,identifier,purpose=b'reservation-v2',deployment_id=self.deployment_id,key_id=self.key_id)).encrypt(
                    nonce,canonical_bytes({'version':2,'profile':RESERVATION_PROFILE,'bytes':size,'attempt_id':attempt_id,'staged_id':staged_id,'repository_id':repository_id,'actor':actor,'idempotency_key':idempotency_key}),
                    canonical_bytes([RESERVATION_PROFILE,self.deployment_id,self.key_id,identifier]))
                if len(raw)>MAX_RESERVATION_BYTES+32:_fail('reservation_metadata_limit',413)
                self._write(fd,identifier+'.reserve',raw)
            finally:os.close(fd)

    def _release(self,identifier):
        with self._lock():
            fd=self._directory(self.root_fd,'staging')
            try:
                try:os.unlink(identifier+'.reserve',dir_fd=fd)
                except FileNotFoundError:pass
                os.fsync(fd)
            finally:os.close(fd)

    def begin(self,repository_id,*,maximum_bytes,attempt_id,actor,idempotency_key,check,publish_guard=None,expected_size=None):
        _repo(repository_id)
        if (not self.writable or type(maximum_bytes) is not int or not 0<=maximum_bytes<=self.max_original_bytes
                or type(attempt_id) is not str or not re.fullmatch('[A-Za-z0-9_.-]{1,128}',attempt_id)
                or not callable(check) or publish_guard is not None and not callable(publish_guard)
                or any(type(v) is not str or not v or len(v)>1024 or any(ord(c)<32 for c in v) for v in (actor,idempotency_key))
                or expected_size is not None and (type(expected_size) is not int or not 0<=expected_size<=maximum_bytes)):
            _fail('import_contract_invalid',400)
        check();self.assert_current()
        if self.admission_check is not None:self.admission_check()
        return OriginalImport(self,repository_id,maximum_bytes,attempt_id,actor,idempotency_key,check,publish_guard,expected_size)

    def get_receipt(self,repository_id,evidence_id):
        if type(evidence_id) is not str or not _ID.fullmatch(evidence_id):_fail('not_found',404)
        self.assert_current()
        try:
            fd=self._directory(self.root_fd,'receipts')
            try:
                repo=self._directory(fd,_repo(repository_id))
                try:raw=self._read(repo,evidence_id+'.receipt',MAX_RECEIPT_BYTES+32)
                finally:os.close(repo)
            finally:os.close(fd)
        except FileNotFoundError:_fail('not_found',404)
        try:
            if raw[:4]!=b'AXR2' or len(raw)<32:_fail('receipt_invalid')
            value=_json(AESGCM(_key(self.key,evidence_id,purpose=b'receipt',deployment_id=self.deployment_id,key_id=self.key_id)).decrypt(
                raw[4:16],raw[16:],_receipt_aad(repository_id,evidence_id,self.deployment_id,self.key_id)))
            required={'schema_version','profile','id','repository_id','object_id','size_bytes','content_digest','sha256','nonce','tag','metadata','signature','deployment_id','key_id','encryption','stage_facts'}
            if (type(value) is not dict or set(value)!=required or value['schema_version']!=2
                    or value['encryption']!='AES-256-GCM' or value['deployment_id']!=self.deployment_id or value['key_id']!=self.key_id
                    or value['profile']!=PROFILE or value['id']!=evidence_id or value['repository_id']!=repository_id
                    or type(value['object_id']) is not str or not _ID.fullmatch(value['object_id'])
                    or type(value['size_bytes']) is not int or not 0<=value['size_bytes']<=self.max_original_bytes
                    or value['content_digest'].get('algorithm')!='sha512'
                    or not _HEX512.fullmatch(value['content_digest'].get('value',''))
                    or not re.fullmatch('[a-f0-9]{64}',value['sha256'])
                    or not re.fullmatch('[a-f0-9]{24}',value['nonce']) or not re.fullmatch('[a-f0-9]{32}',value['tag'])
                    or type(value['metadata']) is not dict):_fail('receipt_invalid')
            verification={'content':'not_read','signature':'unsigned','provenance':'not_established'}
            if value['signature'] is not None:
                if self.signer is None:verification['signature']='verifier_unavailable'
                else:
                    try:verification.update(self.signer.verify(manifest_message(value),SIGNING_CONTEXT,value['signature']))
                    except ValueError:verification['signature']='invalid'
            return {**value,'verification':verification}
        except (InvalidTag,KeyError,ValueError,TypeError,AttributeError):_fail('receipt_integrity_invalid')

    def receipt_ids(self,repository_id):
        self.assert_current();fd=self._directory(self.root_fd,'receipts')
        try:
            try:repo=self._directory(fd,_repo(repository_id))
            except FileNotFoundError:return
            try:
                for name in sorted(_names(repo)):
                    if not re.fullmatch(r'[a-f0-9]{32}\.receipt',name):_fail('unexpected_storage_entry')
                    yield name[:-8]
            finally:os.close(repo)
        finally:os.close(fd)

    def _decrypt(self,record,sink,check,*,location='objects',name=None):
        self.assert_current();fd=self._directory(self.root_fd,location)
        try:
            rawfd=os.open(name or record['object_id']+'.blob',os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0),dir_fd=fd)
        except FileNotFoundError:_fail('object_missing')
        finally:os.close(fd)
        h512,h256=hashlib.sha512(),hashlib.sha256();total=0
        try:
            with os.fdopen(rawfd,'rb') as source:
                before=os.fstat(source.fileno());_private(before)
                if before.st_size!=record['size_bytes']:_fail('object_size_mismatch')
                decryptor=Cipher(algorithms.AES(_key(self.key,record['object_id'],deployment_id=self.deployment_id,key_id=self.key_id)),
                    modes.GCM(bytes.fromhex(record['nonce']),bytes.fromhex(record['tag']))).decryptor()
                decryptor.authenticate_additional_data(_object_aad(record['repository_id'],record['id'],record['object_id'],self.deployment_id,self.key_id))
                while True:
                    check();self.assert_current();chunk=source.read(CHUNK_BYTES)
                    if not chunk:break
                    plain=decryptor.update(chunk);total+=len(plain);h512.update(plain);h256.update(plain)
                    if sink is not None:sink.write(plain)
                tail=decryptor.finalize()
                if tail:
                    total+=len(tail);h512.update(tail);h256.update(tail)
                    if sink is not None:sink.write(tail)
                after=os.fstat(source.fileno())
                if (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):_fail('object_changed')
            if total!=record['size_bytes'] or h512.hexdigest()!=record['content_digest']['value'] or h256.hexdigest()!=record['sha256']:_fail('content_digest_mismatch')
        except InvalidTag:_fail('authentication_failed')
        directory=self._directory(self.root_fd,location)
        try:
            actual=os.stat(name or record['object_id']+'.blob',dir_fd=directory,follow_symlinks=False)
            if (actual.st_dev,actual.st_ino)!=(before.st_dev,before.st_ino):_fail('object_replaced')
        finally:os.close(directory)
        check();return {**record,'verification':{**record['verification'],'content':'sha512_verified'}}

    def verify_closure(self,repository_id,evidence_id,*,check=lambda:None):
        return self._decrypt(self.get_receipt(repository_id,evidence_id),None,check)

    def read_verified(self,repository_id,evidence_id,*,maximum_bytes,check=lambda:None):
        """Return at most32MiB only after full authentication, with no store writes.

        This trusted small-result port works on a read-only snapshot store.
        Provisional plaintext stays private until tag, hashes and object identity
        have passed. Large originals retain the existing streaming/scratch port.
        The checkpoint callback raises to abort, as in verify_closure/open_verified.
        """
        if type(maximum_bytes) is not int or not 0<=maximum_bytes<=32*1024**2:
            _fail('read_limit_invalid',400)
        if not callable(check):_fail('read_check_invalid',400)
        check();record=self.get_receipt(repository_id,evidence_id)
        if record['size_bytes']>maximum_bytes:_fail('read_byte_limit',413)
        with io.BytesIO() as pending:
            class BoundedSink:
                def write(self,raw):
                    if pending.tell()+len(raw)>maximum_bytes:_fail('read_byte_limit',413)
                    return pending.write(raw)
            verified=self._decrypt(record,BoundedSink(),check)
            check()
            return pending.getvalue(),verified

    @contextmanager
    def open_verified(self,repository_id,evidence_id,*,check=lambda:None):
        record=self.get_receipt(repository_id,evidence_id)
        if not self.writable:_fail('readonly_handle_requires_writable_scratch')
        scratch_id=uuid.uuid4().hex;self._reserve(scratch_id,record['size_bytes']+MAX_RESERVATION_BYTES,'reader-'+scratch_id,repository_id=repository_id,actor=record['stage_facts']['actor'],idempotency_key=record['stage_facts']['idempotency_key'])
        fd=self._directory(self.root_fd,'staging');name=scratch_id+'.scratch'
        try:
            rawfd=os.open(name,os.O_RDWR|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=fd)
            with os.fdopen(rawfd,'w+b') as plain:
                record=self._decrypt(record,plain,check);plain.flush();os.fsync(plain.fileno());verified_info=os.fstat(plain.fileno())
            readonly=os.open(name,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0),dir_fd=fd)
            with os.fdopen(readonly,'rb') as reader:
                opened=os.fstat(reader.fileno());_private(opened)
                if (opened.st_dev,opened.st_ino,opened.st_size,opened.st_mtime_ns,opened.st_ctime_ns)!=(verified_info.st_dev,verified_info.st_ino,verified_info.st_size,verified_info.st_mtime_ns,verified_info.st_ctime_ns):_fail('scratch_replaced')
                os.unlink(name,dir_fd=fd)
                check();yield VerifiedOriginal(reader,record)
        finally:
            try:os.unlink(name,dir_fd=fd)
            except FileNotFoundError:pass
            os.close(fd);self._release(scratch_id)

    @contextmanager
    def open_verified_stage(self,repository_id,staged_id,*,expectedfacts,check=lambda:None):
        """Authenticated finished-stage bytes; never yield tagless/partial input.

        Only the trusted owner-scoped adapter supplies expectedfacts. Plaintext
        is charged private scratch and is released read-only after the entire
        tag/hash/source-identity check, with the old stage left untouched.
        """
        if not callable(check) or type(expectedfacts) is not dict:_fail('stage_reader_contract_invalid',400)
        check();staged=self._load_stage(repository_id,staged_id,'.stage')
        if (staged.get('repository_id')!=repository_id or staged.get('id')!=staged_id
                or canonical_bytes(self._stage_facts(staged))!=canonical_bytes(expectedfacts)):_fail('stage_binding_mismatch')
        try:self.get_receipt(repository_id,staged_id)
        except RuntimeFault as error:
            if error.code!='original_not_found':raise
        else:_fail('stage_already_published')
        if not self.writable:_fail('readonly_handle_requires_writable_scratch')
        location='staging';name=staged['object_id']+'.data'
        objects=self._directory(self.root_fd,'objects')
        try:
            try:os.stat(staged['object_id']+'.blob',dir_fd=objects,follow_symlinks=False)
            except FileNotFoundError:pass
            else:location='objects';name=staged['object_id']+'.blob'
        finally:os.close(objects)
        scratch_id=uuid.uuid4().hex
        self._reserve(scratch_id,staged['size_bytes']+MAX_RESERVATION_BYTES,'stage-reader-'+scratch_id,
            repository_id=repository_id,actor=staged['actor'],idempotency_key=staged['idempotency_key'])
        directory=self._directory(self.root_fd,'staging');scratch=scratch_id+'.scratch'
        try:
            fd=os.open(scratch,os.O_RDWR|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=directory)
            with os.fdopen(fd,'w+b') as plain:
                verified=self._decrypt({**staged,'verification':{}},plain,check,location=location,name=name)
                plain.flush();os.fsync(plain.fileno());before=os.fstat(plain.fileno())
            if canonical_bytes(self.staged_facts(repository_id,staged_id))!=canonical_bytes(expectedfacts):_fail('stage_changed')
            try:self.get_receipt(repository_id,staged_id)
            except RuntimeFault as error:
                if error.code!='original_not_found':raise
            else:_fail('stage_already_published')
            readonly=os.open(scratch,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0),dir_fd=directory)
            with os.fdopen(readonly,'rb') as stream:
                after=os.fstat(stream.fileno());_private(after)
                fields=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')
                if any(getattr(before,k)!=getattr(after,k) for k in fields):_fail('scratch_replaced')
                os.unlink(scratch,dir_fd=directory);check();yield VerifiedOriginal(stream,verified)
        finally:
            try:os.unlink(scratch,dir_fd=directory)
            except FileNotFoundError:pass
            os.close(directory);self._release(scratch_id)

    @staticmethod
    def _stage_facts(staged):
        return {'staged_id':staged['id'],'reference':{'profile':PROFILE,'id':staged['id']},
            'size_bytes':staged['size_bytes'],'content_digest':staged['content_digest'],'sha256':staged['sha256'],
            'actor':staged['actor'],'idempotency_key':staged['idempotency_key'],
            'stage_digest':hashlib.sha512(canonical_bytes(staged)).hexdigest()}

    def _save_stage(self,repository_id,staged_id,value,suffix):
        nonce=os.urandom(12)
        raw=b'AXS1'+nonce+AESGCM(_key(self.key,staged_id,purpose=suffix.encode(),deployment_id=self.deployment_id,key_id=self.key_id)).encrypt(
            nonce,canonical_bytes(value),_receipt_aad(repository_id,staged_id,self.deployment_id,self.key_id))
        if len(raw)>MAX_RECEIPT_BYTES:_fail('stage_metadata_limit')
        fd=self._directory(self.root_fd,'staging')
        try:self._write(fd,staged_id+suffix,raw)
        finally:os.close(fd)

    def _load_stage(self,repository_id,staged_id,suffix):
        if type(staged_id) is not str or not _ID.fullmatch(staged_id):_fail('not_found',404)
        fd=self._directory(self.root_fd,'staging')
        try:
            try:raw=self._read(fd,staged_id+suffix,MAX_RECEIPT_BYTES)
            except FileNotFoundError:_fail('stage_not_found',404)
        finally:os.close(fd)
        try:
            if raw[:4]!=b'AXS1':_fail('stage_invalid')
            return _json(AESGCM(_key(self.key,staged_id,purpose=suffix.encode(),deployment_id=self.deployment_id,key_id=self.key_id)).decrypt(
                raw[4:16],raw[16:],_receipt_aad(repository_id,staged_id,self.deployment_id,self.key_id)))
        except (InvalidTag,ValueError,TypeError):_fail('stage_integrity_invalid')

    def staged_facts(self,repository_id,staged_id):
        return self._stage_facts(self._load_stage(repository_id,staged_id,'.stage'))

    def staged_inputs(self,repository_id,*,actor,idempotency_key,check=lambda:None):
        """Find finished unpublished inputs after a lost response, without body I/O.

        Only authenticated same-scope metadata is returned. Concurrently active,
        torn and foreign stages remain untouched for their owner/reconciliation;
        this lookup is not a storage health certification or publication grant.
        """
        _repo(repository_id)
        if any(type(value) is not str or not value or len(value)>1024 or any(ord(char)<32 for char in value)
               for value in (actor,idempotency_key)):_fail('recovery_scope_invalid',400)
        self.assert_current();check();fd=self._directory(self.root_fd,'staging');found=[]
        try:
            for name in sorted(_names(fd)):
                check();self.assert_current()
                if not re.fullmatch(r'[a-f0-9]{32}\.reserve',name):continue
                try:reservation=self._reservation(fd,name)
                except (RuntimeFault,OSError):continue
                if reservation['repository_id']!=repository_id or reservation['staged_id'] is None:continue
                try:
                    staged=self._load_stage(repository_id,reservation['staged_id'],'.stage')
                    if (staged['repository_id']!=repository_id or staged['id']!=reservation['staged_id']
                            or staged['object_id']!=name[:-8] or staged['attempt_id']!=reservation['attempt_id']
                            or staged['actor']!=actor or staged['idempotency_key']!=idempotency_key):continue
                    facts=self._stage_facts(staged)
                except (RuntimeFault,OSError,KeyError,TypeError):continue
                try:self.get_receipt(repository_id,staged['id'])
                except RuntimeFault as error:
                    if error.code=='original_not_found':
                        if len(found)>=MAX_RECOVERY_RESULTS:_fail('recovery_result_limit',413)
                        found.append(facts)
                    # Invalid published records must never be treated as new input.
                except OSError:continue
            check();return found
        finally:os.close(fd)

    def incomplete_inputs(self,repository_id,*,actor,idempotency_key,check=lambda:None):
        """Authenticated attempt inventory, including incomplete crashed inputs.

        AXQ2 ownership is explicit. Legacy AXQ1 ownership is accepted only from
        its matching authenticated finished stage, without changing old bytes.
        No body is read, no entry is deleted and no scope is inferred from paths.
        """
        _repo(repository_id)
        if any(type(value) is not str or not value or len(value)>1024 for value in (actor,idempotency_key)):_fail('recovery_scope_invalid',400)
        self.assert_current();check();fd=self._directory(self.root_fd,'staging');found=[]
        try:
            for name in sorted(_names(fd)):
                check()
                if not re.fullmatch(r'[a-f0-9]{32}\.reserve',name):continue
                try:
                    value=self._reservation(fd,name);identifier=name[:-8]
                    if value['repository_id']!=repository_id:continue
                    owner=self._reservation_owner(value,identifier)
                    if owner!=(repository_id,actor,idempotency_key):continue
                except (RuntimeFault,OSError):continue
                finished=False;published=False
                if value['staged_id'] is not None:
                    try:
                        staged=self._load_stage(repository_id,value['staged_id'],'.stage')
                        if (staged['id']!=value['staged_id'] or staged['object_id']!=identifier
                                or staged['repository_id']!=repository_id or staged['actor']!=actor
                                or staged['idempotency_key']!=idempotency_key or staged['attempt_id']!=value['attempt_id']):_fail('reservation_binding_mismatch')
                        finished=True
                    except RuntimeFault as error:
                        if error.code=='original_reservation_binding_mismatch':raise
                    try:
                        receipt=self.get_receipt(repository_id,value['staged_id'])
                        if (receipt['object_id']!=identifier or receipt['stage_facts']['actor']!=actor
                                or receipt['stage_facts']['idempotency_key']!=idempotency_key):_fail('reservation_binding_mismatch')
                        published=True
                    except RuntimeFault as error:
                        if error.code!='original_not_found':raise
                if len(found)>=MAX_RECOVERY_RESULTS:_fail('recovery_result_limit',413)
                found.append({'repository_id':repository_id,'actor':actor,'idempotency_key':idempotency_key,
                    'reservation_id':identifier,'object_id':identifier,'attempt_id':value['attempt_id'],'staged_id':value['staged_id'],
                    'reserved_bytes':value['bytes'],'reservation_version':value.get('version',1),
                    'reservation_profile':value.get('profile','axiom-original-reservation-v1'),
                    'reservation_digest':hashlib.sha512(canonical_bytes(value)).hexdigest(),
                    'finished':finished,'published':published})
            check();return found
        finally:os.close(fd)

    def publish_staged(self,repository_id,staged_id,metadata,*,expectedfacts,check,publish_guard,
                       signature=None,signer=None,key_id=None,private_key_path=None):
        if not callable(check) or not callable(publish_guard):_fail('publication_guard_required',400)
        if type(metadata) is not dict:_fail('metadata_invalid',400)
        metadata=_json(canonical_bytes(metadata))
        try:already=self.get_receipt(repository_id,staged_id)
        except RuntimeFault as error:
            if error.code!='original_not_found':raise
            already=None
        if already is not None:
            if canonical_bytes(already['metadata'])!=canonical_bytes(metadata) or canonical_bytes(already['stage_facts'])!=canonical_bytes(expectedfacts):_fail('publication_binding_mismatch')
            record=already
        else:
            staged=self._load_stage(repository_id,staged_id,'.stage')
            if canonical_bytes(self._stage_facts(staged))!=canonical_bytes(expectedfacts):_fail('stage_binding_mismatch')
            record={**staged,'verification':{}}
        objects=self._directory(self.root_fd,'objects')
        try:
            try:os.stat(record['object_id']+'.blob',dir_fd=objects,follow_symlinks=False);location='objects';name=record['object_id']+'.blob'
            except FileNotFoundError:location='staging';name=record['object_id']+'.data'
        finally:os.close(objects)
        directory=self._directory(self.root_fd,location)
        try:
            before=os.stat(name,dir_fd=directory,follow_symlinks=False);_private(before)
            self._decrypt(record,None,check,location=location,name=name)
            verified=os.stat(name,dir_fd=directory,follow_symlinks=False)
            identity=lambda v:(v.st_dev,v.st_ino,v.st_size,v.st_mtime_ns,v.st_ctime_ns)
            if identity(before)!=identity(verified):_fail('object_changed')
        finally:os.close(directory)
        with publish_guard(),self._lock():
            directory=self._directory(self.root_fd,location)
            try:
                current=os.stat(name,dir_fd=directory,follow_symlinks=False)
                if identity(current)!=identity(verified):_fail('object_changed')
            finally:os.close(directory)
            check();self.assert_current()
            try:existing=self.get_receipt(repository_id,staged_id)
            except RuntimeFault as error:
                if error.code!='original_not_found':raise
                existing=None
            if existing is not None:
                if canonical_bytes(existing['metadata'])!=canonical_bytes(metadata) or canonical_bytes(existing['stage_facts'])!=canonical_bytes(expectedfacts):_fail('publication_binding_mismatch')
                self._cleanup_stage(repository_id,staged_id,expectedfacts)
                return existing
            staged=self._load_stage(repository_id,staged_id,'.stage')
            if staged['repository_id']!=repository_id or staged['id']!=staged_id or canonical_bytes(self._stage_facts(staged))!=canonical_bytes(expectedfacts):_fail('stage_binding_mismatch')
            record={'schema_version':2,'profile':PROFILE,'deployment_id':self.deployment_id,'key_id':self.key_id,
                'encryption':'AES-256-GCM','id':staged_id,'repository_id':repository_id,
                **{key:staged[key] for key in ('object_id','size_bytes','content_digest','sha256','nonce','tag')},
                'metadata':metadata,'signature':None,'stage_facts':expectedfacts}
            try:prior=self._load_stage(repository_id,staged_id,'.publication')
            except RuntimeFault as error:
                if error.code!='original_stage_not_found':raise
                prior=None
            if prior is not None:
                if manifest_message(prior)!=manifest_message(record):_fail('publication_binding_mismatch')
                if signature is not None and prior['signature']!=signature:_fail('publication_binding_mismatch')
                if signer is not None and (type(prior['signature']) is not dict or prior['signature'].get('key_id')!=key_id):_fail('publication_binding_mismatch')
                signature=prior['signature']
            elif signer is not None:
                signature=signer.sign(manifest_message(record),SIGNING_CONTEXT,key_id=key_id,private_key_path=private_key_path)
            if signature is not None:
                verifier=signer or self.signer
                if verifier is None:_fail('signature_verifier_required')
                verification=verifier.verify(manifest_message(record),SIGNING_CONTEXT,signature)
                if (verification.get('signature')!='verified' or verification.get('key_id')!=signature.get('key_id')
                        or key_id is not None and signature.get('key_id')!=key_id):_fail('signature_invalid')
                record['signature']=signature
            if prior is None:self._save_stage(repository_id,staged_id,record,'.publication')
            raw=canonical_bytes(record)
            if len(raw)>MAX_RECEIPT_BYTES:_fail('metadata_limit',413)
            nonce=os.urandom(12)
            sealed=b'AXR2'+nonce+AESGCM(_key(self.key,staged_id,purpose=b'receipt',deployment_id=self.deployment_id,key_id=self.key_id)).encrypt(
                nonce,raw,_receipt_aad(repository_id,staged_id,self.deployment_id,self.key_id))
            staging=self._directory(self.root_fd,'staging');objects=self._directory(self.root_fd,'objects');receipts=self._directory(self.root_fd,'receipts')
            try:
                name=record['object_id']+'.blob'
                if location=='staging':
                    # All publishers hold this stable private store lock. Never
                    # replace an extant target; rename is crash-atomic here.
                    try:os.stat(name,dir_fd=objects,follow_symlinks=False)
                    except FileNotFoundError:pass
                    else:_fail('object_collision')
                    os.rename(record['object_id']+'.data',name,src_dir_fd=staging,dst_dir_fd=objects)
                    os.fsync(objects);os.fsync(staging)
                repo=self._directory(receipts,_repo(repository_id),create=True)
                try:self._write(repo,staged_id+'.receipt',sealed)
                finally:os.close(repo)
                self._cleanup_stage(repository_id,staged_id,expectedfacts)
            finally:os.close(staging);os.close(objects);os.close(receipts)
            return self.get_receipt(repository_id,staged_id)

    def _cleanup_stage(self,repository_id,staged_id,expectedfacts):
        # Called with the quota/publication guard held; ready state is optional
        # after a prior successful receipt commit and cleanup.
        try:staged=self._load_stage(repository_id,staged_id,'.stage')
        except RuntimeFault as error:
            if error.code!='original_stage_not_found':raise
            # A crash can remove the ready stage before the last cleanup entry.
            # The fully authenticated receipt remains the immutable authority.
            record=self.get_receipt(repository_id,staged_id)
            if canonical_bytes(record['stage_facts'])!=canonical_bytes(expectedfacts):_fail('stage_binding_mismatch')
            staged={'object_id':record['object_id']}
        else:
            if canonical_bytes(self._stage_facts(staged))!=canonical_bytes(expectedfacts):_fail('stage_binding_mismatch')
        fd=self._directory(self.root_fd,'staging')
        try:
            for name in (staged['object_id']+'.data',staged['object_id']+'.reserve',staged_id+'.stage',staged_id+'.publication'):
                try:os.unlink(name,dir_fd=fd)
                except FileNotFoundError:pass
            for name in _names(fd):
                if name.startswith('.'+staged_id+'.') and name.endswith('.tmp'):os.unlink(name,dir_fd=fd)
            os.fsync(fd)
        finally:os.close(fd)

    def discard_staged(self,repository_id,staged_id,*,expectedfacts,check,publish_guard):
        if not callable(publish_guard):_fail('publication_guard_required',400)
        with publish_guard(),self._lock():
            check();staged=self._load_stage(repository_id,staged_id,'.stage')
            if canonical_bytes(self._stage_facts(staged))!=canonical_bytes(expectedfacts):_fail('stage_binding_mismatch')
            try:self.get_receipt(repository_id,staged_id)
            except RuntimeFault as error:
                if error.code!='original_not_found':raise
                objects=self._directory(self.root_fd,'objects')
                try:
                    try:os.unlink(staged['object_id']+'.blob',dir_fd=objects)
                    except FileNotFoundError:pass
                    os.fsync(objects)
                finally:os.close(objects)
            self._cleanup_stage(repository_id,staged_id,expectedfacts)

    def checkpoint_inventory(self, repository_ids, *, verify_bodies=True, check=lambda:None):
        """Preserve authenticated pending ownership; partial bytes are not originals."""
        self.assert_current();check();directory=self._directory(self.root_fd,'staging')
        objects=self._directory(self.root_fd,'objects')
        entries=[];owned=set();pending_objects=set()
        try:
            names=set(_names(directory))
            for name in sorted(names):
                if not name.endswith('.reserve'):continue
                check();value=self._reservation(directory,name);identifier=name[:-8]
                if value.get('profile')!=RESERVATION_PROFILE:_fail('checkpoint_legacy_reservation_requires_reconciliation')
                if value['repository_id'] not in repository_ids:_fail('checkpoint_repository_mismatch')
                staged_id=value['staged_id'];prefixes={identifier}
                if staged_id is not None:prefixes.add(staged_id)
                files={entry for entry in names if any(entry==prefix+suffix for prefix in prefixes for suffix in ('.reserve','.data','.stage','.publication'))
                    or any(entry.startswith('.'+prefix+'.') and entry.endswith('.tmp') for prefix in prefixes)}
                if owned&files:_fail('checkpoint_attempt_ambiguous')
                owned.update(files);facts=None;finished=False;needs_reconciliation=False;published=False
                staged=None
                if staged_id is not None and staged_id+'.stage' in names:
                    try:staged=self._load_stage(value['repository_id'],staged_id,'.stage')
                    except RuntimeFault as error:
                        if error.code not in ('original_stage_invalid','original_stage_integrity_invalid'):raise
                        needs_reconciliation=True
                    if staged is not None:
                        if (staged['id']!=staged_id or staged['object_id']!=identifier or staged['repository_id']!=value['repository_id']
                                or any(staged[key]!=value[key] for key in ('actor','idempotency_key','attempt_id'))):_fail('checkpoint_stage_binding_mismatch')
                        facts=self._stage_facts(staged);finished=True
                object_name=identifier+'.blob'
                try:object_info=os.stat(object_name,dir_fd=objects,follow_symlinks=False);_private(object_info)
                except FileNotFoundError:object_info=None
                try:data_info=os.stat(identifier+'.data',dir_fd=directory,follow_symlinks=False);_private(data_info)
                except FileNotFoundError:data_info=None
                if data_info is not None and data_info.st_size>value['bytes']:_fail('checkpoint_partial_size_invalid')
                if data_info is not None and object_info is not None:_fail('checkpoint_object_ambiguous')
                publication=None
                if staged_id is not None and staged_id+'.publication' in names:
                    try:publication=self._load_stage(value['repository_id'],staged_id,'.publication')
                    except RuntimeFault as error:
                        if error.code not in ('original_stage_invalid','original_stage_integrity_invalid'):raise
                        needs_reconciliation=True
                    if publication is not None:
                        if (staged is None or publication['stage_facts']!=facts or publication['object_id']!=identifier
                                or publication['id']!=staged_id or publication['repository_id']!=value['repository_id']
                                or any(publication[k]!=staged[k] for k in ('size_bytes','content_digest','sha256','nonce','tag'))):_fail('checkpoint_publication_binding_mismatch')
                if object_info is not None:
                    if publication is None or not finished:_fail('checkpoint_unbound_object')
                    pending_objects.add(object_name)
                if finished:
                    if data_info is None and object_info is None:_fail('object_missing')
                    if verify_bodies:self._decrypt({**staged,'verification':{}},None,check,location='objects' if object_info else 'staging',
                        name=object_name if object_info else identifier+'.data')
                    try:
                        receipt=self.get_receipt(value['repository_id'],staged_id)
                        if receipt['stage_facts']!=facts:_fail('checkpoint_receipt_binding_mismatch')
                        published=True
                    except RuntimeFault as error:
                        if error.code!='original_not_found':raise
                else:needs_reconciliation=True
                file_facts=[]
                for entry in sorted(files):
                    info=os.stat(entry,dir_fd=directory,follow_symlinks=False);_private(info)
                    if not entry.endswith('.data'):
                        if info.st_size>MAX_RECEIPT_BYTES+MAX_RESERVATION_BYTES:_fail('checkpoint_record_limit')
                        raw=self._read(directory,entry,MAX_RECEIPT_BYTES+MAX_RESERVATION_BYTES)
                        checksum=hashlib.sha512(raw).hexdigest()
                    else:checksum=None
                    if entry.endswith('.tmp'):needs_reconciliation=True
                    file_facts.append({'name':entry,'size_bytes':info.st_size,'record_sha512':checksum})
                entries.append({'repository_id':value['repository_id'],'actor':value['actor'],'idempotency_key':value['idempotency_key'],
                    'attempt_id':value['attempt_id'],'object_id':identifier,'staged_id':staged_id,
                    'reservation_digest':hashlib.sha512(canonical_bytes(value)).hexdigest(),'reserved_bytes':value['bytes'],
                    'finished':finished,'published':published,'needs_reconciliation':needs_reconciliation,'staged_facts':facts,'files':file_facts})
                if len(entries)>MAX_RECOVERY_RESULTS:_fail('checkpoint_attempt_limit',413)
            if names!=owned:_fail('checkpoint_unowned_staging_entry')
            check()
            return {'profile':'axiom-original-pending-state-v1','entries':entries,'files':sorted(owned),
                'pending_objects':sorted(pending_objects),'charged_bytes':self._usage(),'quota_bytes':self.quota_bytes}
        except RuntimeFault:raise
        except (KeyError,TypeError,ValueError):_fail('checkpoint_pending_integrity_invalid')
        finally:os.close(objects);os.close(directory)


    def assert_quiescent(self):
        self.assert_current();fd=self._directory(self.root_fd,'staging')
        try:
            if _names(fd):_fail('unfinished_imports_present')
        finally:os.close(fd)

    def discard_attempt(self,attempt_id,*,repository_id=None,actor=None,idempotency_key=None,
                        expectedfacts=None,publish_guard,check):
        """Reconcile only an exactly inventoried dead attempt under operator EX.

        New callers provide full scope plus expected inventory. Compatibility
        calls may infer one unambiguous authenticated scope, never bulk-delete
        identically named attempts across actors/repos/keys. Published objects
        and receipts are always retained, even during metadata reconciliation.
        """
        if not callable(publish_guard):_fail('publication_guard_required',400)
        scope=(repository_id,actor,idempotency_key)
        explicit=any(value is not None for value in scope) or expectedfacts is not None
        if explicit and (any(value is None for value in scope) or expectedfacts is None):_fail('attempt_scope_required',400)
        with publish_guard(),self._lock():
            check();fd=self._directory(self.root_fd,'staging')
            try:
                if not explicit:
                    scopes=set()
                    for name in _names(fd):
                        if not name.endswith('.reserve'):continue
                        value=self._reservation(fd,name)
                        if value['attempt_id']!=attempt_id:continue
                        owner=self._reservation_owner(value,name[:-8])
                        if owner is None:_fail('legacy_attempt_scope_unavailable')
                        scopes.add(owner)
                    if not scopes:return
                    if len(scopes)!=1:_fail('attempt_scope_required',400)
                    repository_id,actor,idempotency_key=next(iter(scopes))
                actual=[item for item in self.incomplete_inputs(repository_id,actor=actor,idempotency_key=idempotency_key,check=check) if item['attempt_id']==attempt_id]
                if explicit:
                    expected=[expectedfacts] if type(expectedfacts) is dict else expectedfacts
                    if type(expected) is not list:_fail('attempt_inventory_invalid',400)
                    key=lambda value:canonical_bytes(value)
                    if canonical_bytes(sorted(actual,key=key))!=canonical_bytes(sorted(expected,key=key)):_fail('attempt_inventory_changed')
                if not actual:_fail('attempt_not_found',404)
                for facts in actual:
                    check();object_id=facts['object_id'];staged_id=facts['staged_id']
                    if not facts['published']:
                        objects=self._directory(self.root_fd,'objects')
                        try:
                            try:os.unlink(object_id+'.blob',dir_fd=objects)
                            except FileNotFoundError:pass
                            os.fsync(objects)
                        finally:os.close(objects)
                    prefixes={object_id,staged_id} if staged_id is not None else {object_id}
                    for entry in _names(fd):
                        owned=(any(entry==identifier+suffix for identifier in prefixes for suffix in ('.data','.scratch','.reserve','.stage','.publication'))
                            or any(entry.startswith('.'+identifier+'.') and entry.endswith('.tmp') for identifier in prefixes))
                        if owned:os.unlink(entry,dir_fd=fd)
                os.fsync(fd)
            finally:os.close(fd)


class OriginalImport:
    def __init__(self,store,repository_id,maximum,attempt_id,actor,idempotency_key,check,publish_guard,expected):
        self.store,self.repository_id,self.maximum,self.attempt_id=store,repository_id,maximum,attempt_id
        self.check,self.publish_guard,self.expected=check,publish_guard,expected
        self.actor,self.idempotency_key=actor,idempotency_key
        self.id,self.object_id=uuid.uuid4().hex,uuid.uuid4().hex
        self.nonce=os.urandom(12);self.size=0;self.h512=hashlib.sha512();self.h256=hashlib.sha256()
        self.finished=False;self.published=False;self.closed=False;self.stream=None
        store._reserve(self.object_id,maximum+3*MAX_RECEIPT_BYTES+4096,attempt_id,self.id,repository_id,actor,idempotency_key)
        try:
            fd=store._directory(store.root_fd,'staging')
            try:rawfd=os.open(self.object_id+'.data',os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600,dir_fd=fd)
            finally:os.close(fd)
            self.stream=os.fdopen(rawfd,'wb')
            self.encryptor=Cipher(algorithms.AES(_key(store.key,self.object_id,deployment_id=store.deployment_id,key_id=store.key_id)),modes.GCM(self.nonce)).encryptor()
            self.encryptor.authenticate_additional_data(_object_aad(repository_id,self.id,self.object_id,store.deployment_id,store.key_id))
        except BaseException:self.abort();raise

    def __enter__(self):return self
    def __exit__(self,*_):
        if not self.finished:self.abort()

    def write(self,chunk):
        if self.closed or self.finished:_fail('import_closed')
        self.check();self.store.assert_current()
        if type(chunk) is not bytes or len(chunk)>CHUNK_BYTES:_fail('chunk_invalid',400)
        if self.size+len(chunk)>self.maximum:_fail('byte_limit',413)
        self.stream.write(self.encryptor.update(chunk));self.size+=len(chunk)
        self.h512.update(chunk);self.h256.update(chunk)

    def finish(self,*,retained_stage=None):
        if retained_stage is not None:
            if (type(retained_stage) is not dict or set(retained_stage)!={'source_stage_id','source_stage_digest','source_content_digest'}
                    or type(retained_stage['source_stage_id']) is not str or not _ID.fullmatch(retained_stage['source_stage_id'])
                    or type(retained_stage['source_stage_digest']) is not str or not re.fullmatch('[a-f0-9]{128}',retained_stage['source_stage_digest'])
                    or type(retained_stage['source_content_digest']) is not dict or set(retained_stage['source_content_digest'])!={'algorithm','value'}
                    or retained_stage['source_content_digest']['algorithm']!='sha512'
                    or type(retained_stage['source_content_digest']['value']) is not str or not re.fullmatch('[a-f0-9]{128}',retained_stage['source_content_digest']['value'])):_fail('retained_stage_binding_invalid',400)
            retained_stage=_json(canonical_bytes(retained_stage))
        if self.closed or self.finished:_fail('import_closed')
        self.check();self.store.assert_current()
        if self.expected is not None and self.size!=self.expected:_fail('expected_size_mismatch')
        self.stream.write(self.encryptor.finalize());self.stream.flush();os.fsync(self.stream.fileno());self.stream.close();self.stream=None
        self.tag=self.encryptor.tag
        staged={'repository_id':self.repository_id,'id':self.id,'object_id':self.object_id,
            'nonce':self.nonce.hex(),'tag':self.tag.hex(),'size_bytes':self.size,
            'content_digest':{'algorithm':'sha512','value':self.h512.hexdigest()},'sha256':self.h256.hexdigest(),
            'actor':self.actor,'idempotency_key':self.idempotency_key,'attempt_id':self.attempt_id}
        if retained_stage is not None:staged['retained_stage']=retained_stage
        self.store._save_stage(self.repository_id,self.id,staged,'.stage')
        self.facts=self.store._stage_facts(staged);self.finished=True
        return self.facts

    def publish(self,metadata,*,signature=None,signer=None,key_id=None,private_key_path=None):
        if self.closed or not self.finished or self.published:_fail('import_not_finished')
        result=self.store.publish_staged(self.repository_id,self.id,metadata,expectedfacts=self.facts,
            check=self.check,publish_guard=self.publish_guard,signature=signature,signer=signer,
            key_id=key_id,private_key_path=private_key_path)
        self.published=True;self.closed=True
        return result

    def abort(self):
        if self.published or self.closed:return
        if self.finished:
            self.store.discard_staged(self.repository_id,self.id,expectedfacts=self.facts,check=self.check,publish_guard=self.publish_guard)
            self.closed=True;return
        if self.stream is not None:self.stream.close();self.stream=None
        fd=self.store._directory(self.store.root_fd,'staging')
        try:
            for entry in _names(fd):
                if (entry in (self.object_id+'.data',self.id+'.stage',self.id+'.publication')
                        or entry.startswith('.'+self.id+'.') and entry.endswith('.tmp')):
                    os.unlink(entry,dir_fd=fd)
            os.fsync(fd)
        finally:os.close(fd)
        self.store._release(self.object_id);self.closed=True
