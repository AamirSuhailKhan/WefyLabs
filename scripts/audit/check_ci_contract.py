"""Check the legacy CI smoke recipe against the current preview startup contract."""
from pathlib import Path
import yaml

ROOT=Path(__file__).resolve().parents[2]
path=ROOT/'.github/workflows/ci-cd.yml'
text=path.read_text(encoding='utf-8')
workflow=yaml.safe_load(text)
steps=workflow['jobs']['devsecops-pipeline']['steps']
smoke=next(step['run'] for step in steps if step['name']=='Real Health & Readiness Smoke Test')
checks={
    'locked runtime and test dependencies':'requirements.lock.txt' in text and 'requirements-test.txt' in text,
    'explicit migration before normal API startup':'alembic upgrade head' in smoke,
    'reviewed preview readiness path':'http://127.0.0.1:8000/health/readiness' in smoke,
    'preview profile explicit':'APPLICATION_PROFILE=recovery_preview' in smoke,
    'no signing placeholder in deployed smoke':'SUPABASE_JWT_SECRET=smoke_supabase_jwt_secret_placeholder' not in smoke,
    'no provider credential in smoke':'GEMINI_API_KEY=' not in smoke,
    'pgvector available to migrations':'pgvector/pgvector:pg16' in smoke,
    'loopback API publish':'127.0.0.1:8000:8000' in smoke,
    'always cleanup':any(step.get('if')=='always()' and 'docker rm' in step.get('run','') for step in steps),
}
for name,passed in checks.items(): print(('PASS ' if passed else 'FAIL ')+name)
raise SystemExit(0 if all(checks.values()) else 1)
