"""Local synthetic test isolation. No inherited app credentials or external sockets."""
import os
import socket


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

    def guarded(method, sock, address):
        if not isinstance(address, tuple) or address[0] not in {'127.0.0.1', '::1', 'localhost'}:
            raise PermissionError('V6 tests block external network')
        return method(sock, address)

    socket.socket.connect = lambda sock, address: guarded(original_connect, sock, address)
    socket.socket.connect_ex = lambda sock, address: guarded(original_connect_ex, sock, address)
