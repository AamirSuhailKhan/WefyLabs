"""Local synthetic test isolation. No inherited app credentials or external sockets."""
import os
import socket
import ipaddress


def clean_environment():
    allow = {'systemroot', 'windir', 'comspec', 'path', 'pathext', 'temp', 'tmp',
             'userprofile', 'localappdata', 'appdata', 'programfiles', 'programfiles(x86)',
             'programdata', 'number_of_processors', 'processor_architecture'}
    env = {k: v for k, v in os.environ.items() if k.lower() in allow}
    env.update({'PYTHONIOENCODING': 'utf-8', 'PYTHONDONTWRITEBYTECODE': '1', 'ENV': 'testing',
                'DATABASE_URL': 'sqlite+aiosqlite:///:memory:', 'REDIS_URL': 'redis://127.0.0.1:1/0',
                'SUPABASE_JWT_SECRET': 'v6-local-synthetic-jwt-not-a-provider-secret',
                'CI': '1', 'NEXT_TELEMETRY_DISABLED': '1',
                'NEXT_PUBLIC_API_URL': 'http://127.0.0.1:1/api/v1', 'BACKEND_INTERNAL_URL': 'http://127.0.0.1:1/api/v1'})
    return env


def install_guard():
    import dotenv
    dotenv.load_dotenv = lambda *args, **kwargs: False
    original_connect, original_connect_ex = socket.socket.connect, socket.socket.connect_ex
    original_sendto = socket.socket.sendto

    def loopback(host):
        if isinstance(host,bytes):
            try:host=host.decode('ascii')
            except UnicodeError:return False
        if isinstance(host,str) and host.lower()=='localhost':return True
        try:return ipaddress.ip_address(host).is_loopback
        except (ValueError,TypeError):return False

    def guarded(method, sock, address):
        if not isinstance(address, tuple) or not address or not loopback(address[0]):
            raise PermissionError('V6 tests block external network')
        return method(sock, address)

    socket.socket.connect = lambda sock, address: guarded(original_connect, sock, address)
    socket.socket.connect_ex = lambda sock, address: guarded(original_connect_ex, sock, address)

    def sendto(sock,*args):
        address=args[-1] if args else None
        if not isinstance(address,tuple) or not address or not loopback(address[0]):
            raise PermissionError('V6 tests block external UDP')
        return original_sendto(sock,*args)
    socket.socket.sendto=sendto

    # Block before resolution: connect() alone runs after a client may already
    # have leaked its target hostname through DNS. None means a local bind or
    # unspecified local address; it does not request resolution of a hostname.
    def resolver(method,host,*args,**kwargs):
        if host is not None and not loopback(host):
            raise PermissionError('V6 tests block external DNS')
        return method(host,*args,**kwargs)
    for name in ('getaddrinfo','gethostbyname','gethostbyname_ex','gethostbyaddr'):
        original=getattr(socket,name)
        def resolve(host,*args,_method=original,**kwargs):
            return resolver(_method,host,*args,**kwargs)
        setattr(socket,name,resolve)
    original_getnameinfo=socket.getnameinfo
    def getnameinfo(address,*args,**kwargs):
        if not isinstance(address,tuple) or not address or not loopback(address[0]):
            raise PermissionError('V6 tests block external reverse DNS')
        return original_getnameinfo(address,*args,**kwargs)
    socket.getnameinfo=getnameinfo
