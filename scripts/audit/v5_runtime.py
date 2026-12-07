"""Shared local-only guard for audit child processes. Never use for production."""
import os
import socket


def install_guard():
    import dotenv

    dotenv.load_dotenv = lambda *args, **kwargs: False
    os.environ.setdefault("ENV", "testing")
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def guarded(method, sock, address):
        if not isinstance(address, tuple) or address[0] not in {"127.0.0.1", "::1", "localhost"}:
            raise PermissionError("Audit blocks external network connections")
        return method(sock, address)

    socket.socket.connect = lambda sock, address: guarded(original_connect, sock, address)
    socket.socket.connect_ex = lambda sock, address: guarded(original_connect_ex, sock, address)
