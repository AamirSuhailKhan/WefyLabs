"""Read actual isolated daemon capability without scanning any user file."""
import json
import socket

result = {}
for name, command in {'ping': b'zPING\0', 'version_commands': b'zVERSIONCOMMANDS\0'}.items():
    with socket.create_connection(('127.0.0.1', 3310), timeout=3) as connection:
        connection.sendall(command)
        data = bytearray()
        while not data.endswith(b'\0'):
            chunk = connection.recv(1024)
            if not chunk:
                break
            data.extend(chunk)
            assert len(data) <= 8192
        result[name] = data.rstrip(b'\0').decode()
assert result['ping'] == 'PONG' and 'INSTREAM' in result['version_commands']
print(json.dumps(result))
