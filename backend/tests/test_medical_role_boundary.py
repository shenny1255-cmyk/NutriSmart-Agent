from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from starlette.requests import Request
from app.deps import enforce_admin_scope, require_role
from app.routers import expert


@pytest.mark.parametrize('method,path', [
    ('POST', '/api/v1/expert/documents'),
    ('PATCH', '/api/v1/expert/chat-flags/x/resolve'),
    ('GET', '/api/v1/expert/medical-reviews'),
    ('POST', '/api/v1/admin/users'),
    ('GET', '/api/v1/admin/users'),
    ('POST', '/api/v1/plans/generate'),
    ('DELETE', '/api/v1/admin/audit'),
])
def test_admin_is_only_audit_reader(method, path):
    with pytest.raises(HTTPException) as exc:
        enforce_admin_scope('ADMIN', method, path)
    assert exc.value.status_code == 403


def test_admin_can_read_audit_and_own_session():
    for path in ['/api/v1/admin/audit', '/api/v1/auth/me']:
        enforce_admin_scope('ADMIN', 'GET', path)
    enforce_admin_scope('EXPERT', 'PATCH', '/api/v1/expert/documents/x/review')


def test_expert_boundary_is_server_side():
    dependency = expert.expert_only.dependency
    req = Request({'type': 'http', 'method': 'GET', 'path': '/api/v1/expert/documents/pending', 'headers': []})
    for role in ['ADMIN', 'USER']:
        with pytest.raises(HTTPException):
            dependency(user=SimpleNamespace(role=role), request=req)
    assert dependency(user=SimpleNamespace(role='EXPERT'), request=req).role == 'EXPERT'
