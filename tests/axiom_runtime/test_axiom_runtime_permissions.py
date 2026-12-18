"""Effective private-file access, including genuine Linux credential-style ACLs."""
import os
from pathlib import Path
import stat
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
from lib.axiom_runtime.permissions import _private_access_acl, read_private_configuration

UNDEFINED = 0xffffffff


def acl(*entries, version=2):
    return struct.pack('<I', version)+b''.join(struct.pack('<HHI', *entry) for entry in entries)


def credential(reader=1234, *, extra=(), group=0, other=0, mask=4):
    return acl((1,4,UNDEFINED),(2,4,reader),*extra,(4,group,UNDEFINED),
               (16,mask,UNDEFINED),(32,other,UNDEFINED))


class PrivateConfigurationTests(unittest.TestCase):
    def test_acl_mask_is_not_group_access(self):
        self.assertTrue(_private_access_acl(credential(),mode=0o440,owner=0,reader=1234))
        # A masked-out entry has no effective access.
        self.assertTrue(_private_access_acl(credential(extra=((2,4,2345),),mask=0),
                                           mode=0o400,owner=0,reader=1234))

    def test_other_users_groups_owner_and_mode_mismatch_are_rejected(self):
        cases=[(credential(extra=((2,4,2345),)),0o440,0),
               (credential(extra=((8,4,2345),)),0o440,0),
               (credential(group=4),0o440,0), (credential(other=4),0o444,0),
               (credential(),0o440,2345), (credential(),0o400,0)]
        for raw,mode,owner in cases:
            with self.subTest(mode=mode,owner=owner,raw=raw):
                self.assertFalse(_private_access_acl(raw,mode=mode,owner=owner,reader=1234))

    def test_malformed_and_unsupported_acl_fail_closed(self):
        for raw in (b'',b'bad',credential()[:-1],credential()+b'x',
                    credential(extra=((2,4,1234),)), credential(extra=((64,4,1234),)),
                    credential(extra=((2,8,2345),)), credential(extra=((8,0,UNDEFINED),)),
                    acl((1,4,UNDEFINED),(4,0,UNDEFINED),(32,0,UNDEFINED)),
                    struct.pack('<I',99)+credential()[4:]):
            with self.subTest(raw=raw):
                self.assertFalse(_private_access_acl(raw,mode=0o440,owner=0,reader=1234))

    def test_regular_private_file_accepted_and_public_file_symlink_directory_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); path=root/'config'
            path.write_bytes(b'private configuration bytes');path.chmod(0o600)
            self.assertEqual(read_private_configuration(path),b'private configuration bytes')
            path.chmod(0o644)
            with self.assertRaises(ValueError):read_private_configuration(path)
            path.chmod(0o600);link=root/'linked';link.symlink_to(path)
            for candidate in (link,root):
                with self.assertRaises(ValueError):read_private_configuration(candidate)

    def test_foreign_owner_refuses_even_when_mode_bits_are_private(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-foreign-owner-') as temporary:
            path=Path(temporary)/'credential';path.write_bytes(b'SYNTHETIC private bytes');path.chmod(0o600)
            actual=os.fstat
            def foreign(fd):
                fields=list(actual(fd));fields[4]=os.geteuid()+1000
                return os.stat_result(fields)
            with patch('os.fstat',side_effect=foreign),self.assertRaisesRegex(ValueError,'runtime_configuration_requires_private_regular_file'):
                read_private_configuration(path)
            self.assertEqual(read_private_configuration(path),b'SYNTHETIC private bytes')

    @unittest.skipUnless(sys.platform=='linux', 'actual Linux POSIX ACL xattr required')
    def test_genuine_kernel_acl_is_checked_on_the_read_descriptor(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'credential';path.write_bytes(b'private credential')
            uid=os.geteuid()
            os.setxattr(path,'system.posix_acl_access',credential(uid))
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o440)
            self.assertEqual(read_private_configuration(path),b'private credential')
            other_uid=uid+1 if uid<65534 else uid-1
            os.setxattr(path,'system.posix_acl_access',credential(uid,extra=((2,4,other_uid),)))
            with self.assertRaises(ValueError):read_private_configuration(path)
            os.setxattr(path,'system.posix_acl_access',credential(uid,group=4))
            with self.assertRaises(ValueError):read_private_configuration(path)
            os.setxattr(path,'system.posix_acl_access',credential(uid,other=4))
            with self.assertRaises(ValueError):read_private_configuration(path)


if __name__=='__main__':
    unittest.main()
