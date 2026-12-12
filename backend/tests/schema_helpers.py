"""Đối chiếu schema trên PostgreSQL cài trực tiếp hoặc trong Docker."""
import os
import shutil
import subprocess
from sqlalchemy.engine import make_url
from app.config import settings


def dump_schema(database_name):
    executable = os.getenv('PG_DUMP_PATH') or shutil.which('pg_dump')
    env = os.environ.copy()
    if executable:
        url = make_url(settings.DATABASE_URL)
        if url.password: env['PGPASSWORD'] = url.password
        command = [executable, '--schema-only', '--host', url.host or 'localhost', '--port', str(url.port or 5432), '--username', url.username or 'postgres', '--dbname', database_name]
    else:
        command = ['docker', 'exec', 'nutrismart-db', 'pg_dump', '-s', '-U', 'postgres', '-d', database_name]
    result = subprocess.run(command, capture_output=True, text=True, encoding='utf8', check=True, env=env)
    return '\n'.join(line for line in result.stdout.splitlines() if not line.startswith(('-- Dumped', 'SET ', '\\restrict ', '\\unrestrict '))).strip()
