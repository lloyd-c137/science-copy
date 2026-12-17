"""Exercise an extracted release with a disposable non-demo database on loopback."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
from urllib.request import urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from proposal_app import server

with tempfile.TemporaryDirectory() as tmp:
    db = Path(tmp) / 'test.sqlite3'
    try:
        server.serve(db, 0, '0.0.0.0', demo=False)
    except ValueError as error:
        assert 'HTTPS' in str(error)
    else:
        raise AssertionError('Missing canonical HTTPS origin accepted')
    with server.serve(db, 0, demo=False) as service:
        thread = threading.Thread(target=service.serve_forever, daemon=True)
        thread.start()
        try:
            for route in ('/healthz','/readyz','/manage.html','/agent-connections.html','/codex-onboarding.js','/codex-bootstrap.mjs','/agent.md','/skills/research-tutor/SKILL.md',
                          '/.well-known/oauth-authorization-server','/.well-known/oauth-protected-resource/mcp','/api/me'):
                for attempt in range(20):
                    try:
                        with urlopen(f'http://127.0.0.1:{service.server_port}{route}', timeout=3) as response:
                            data = response.read()
                            assert response.status == 200 and data
                            if route == '/api/me':
                                assert server.json.loads(data) == {'user':None,'demo':False}
                            print(route, response.status)
                        break
                    except HTTPError as error:
                        if route != '/readyz' or error.code != 503 or attempt == 19:
                            raise
                        time.sleep(.1)
        finally:
            service.shutdown()
            thread.join()
    restored = db.with_name('restore.sqlite3')
    with closing(sqlite3.connect(db)) as src, closing(sqlite3.connect(restored)) as dst:
        src.backup(dst)
        assert dst.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    server.init_db(restored, demo=False)
    with closing(server.connect(restored)) as dst:
        assert not dst.execute('PRAGMA foreign_key_check').fetchall()
        assert dst.execute('SELECT count(*) FROM users').fetchone()[0] == 0
        print('Restored schema',dst.execute("SELECT value FROM v2_meta WHERE key='schema_version'").fetchone()[0])
