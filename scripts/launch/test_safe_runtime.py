"""Prove the local Python guard rejects DNS and UDP before any OS network call."""
import socket
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from safe_runtime import install_guard


class RuntimeGuardTests(unittest.TestCase):
    def setUp(self):
        stack=ExitStack();self.addCleanup(stack.close)
        self.original={}
        for owner,name in [(socket,'getaddrinfo'),(socket,'gethostbyname'),(socket,'gethostbyname_ex'),
                           (socket,'gethostbyaddr'),(socket,'getnameinfo'),
                           (socket.socket,'connect'),(socket.socket,'connect_ex'),(socket.socket,'sendto')]:
            self.original[name]=stack.enter_context(patch.object(owner,name))
        stack.enter_context(patch('dotenv.load_dotenv'))
        install_guard()

    def test_external_dns_is_rejected_before_resolver(self):
        for name in ['getaddrinfo','gethostbyname','gethostbyname_ex','gethostbyaddr']:
            with self.subTest(name=name):
                with self.assertRaises(PermissionError):
                    getattr(socket,name)('provider.synthetic.invalid',443) if name=='getaddrinfo' else getattr(socket,name)('provider.synthetic.invalid')
                self.original[name].assert_not_called()

    def test_external_reverse_lookup_is_rejected_before_resolver(self):
        with self.assertRaises(PermissionError):socket.getnameinfo(('203.0.113.9',443),0)
        self.original['getnameinfo'].assert_not_called()

    def test_external_tcp_and_udp_are_rejected_before_os_call(self):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            for name,args in [('connect',(('203.0.113.9',443),)),('connect_ex',(('203.0.113.9',443),)),
                              ('sendto',(b'synthetic',('203.0.113.9',53))),('sendto',(b'synthetic',0,('203.0.113.9',53)))]:
                with self.subTest(name=name):
                    with self.assertRaises(PermissionError):getattr(sock,name)(*args)
                    self.original[name].assert_not_called()

    def test_loopback_resolution_and_transport_remain_available(self):
        socket.getaddrinfo('localhost',443)
        socket.gethostbyname('127.0.0.1')
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.connect(('127.0.0.1',9));sock.connect_ex(('127.0.0.1',9))
            sock.sendto(b'synthetic',('127.0.0.1',9))
        for name in ['getaddrinfo','gethostbyname','connect','connect_ex','sendto']:
            self.original[name].assert_called_once()


if __name__=='__main__':
    import argparse
    import io
    import json
    from evidence_source import ROOT,source_identity
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label');args=parser.parse_args()
    if not args.label:unittest.main(argv=['test_safe_runtime'],verbosity=2)
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid evidence label')
    identity=source_identity();stream=io.StringIO()
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(RuntimeGuardTests))
    out=ROOT/'docs/launch/evidence'
    record={**identity,'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
            'successful':result.wasSuccessful(),'scope':'All underlying resolver/TCP/UDP methods explicitly mocked; no network calls'}
    (out/(args.label+'.json')).write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    (out/(args.label+'.log')).write_text(stream.getvalue(),encoding='utf-8')
    print(json.dumps(record,indent=2))
    raise SystemExit(0 if result.wasSuccessful() else 1)
