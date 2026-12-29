"""Diagnose Codex launch prerequisites without starting a mission."""
from pathlib import Path
import runpy
import os
import socket
import ssl
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
HERE = Path(__file__).resolve().parent
quota = runpy.run_path(str(HERE/'quota.py'))


def main():
    failed = False
    try:
        host = 'chatgpt.com'
        socket.getaddrinfo(host,443)
        print('OK    Supervisor DNS')
        with socket.create_connection((host,443), timeout=5) as conn:
            with ssl.create_default_context().wrap_socket(conn,server_hostname=host) as tls:
                print('OK    Supervisor TLS',tls.version())
    except socket.gaierror:
        print('CHECK Supervisor DNS failed')
        failed = True
    except OSError:
        print('CHECK Supervisor TLS connection failed')
        failed = True
    result = quota['observe']('codex','checkpoint',0)
    if not result['windows']:
        print('INFO  Codex quota unknown in this session')
        home = Path(os.environ.get('CODEX_HOME',Path.home()/'.codex'))
        if not os.access(home,os.W_OK):
            print('INFO  Codex profile is read-only for this process')
    elif any(w['used_percent'] >= 100 for w in result['windows']):
        print('CHECK Codex quota exhausted')
        failed = True
    else:
        print('OK    Codex quota available')
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
