from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from starlette.requests import Request
from app.deps import enforce_admin_scope
from app.routers import expert


@pytest.mark.parametrize('method,path', [
    ('GET','/api/v1/admin/users'), ('POST','/api/v1/admin/users'),
    ('PATCH','/api/v1/admin/users/00000000-0000-0000-0000-000000000001/role'),
    ('GET','/api/v1/expert/documents/pending'), ('GET','/api/v1/expert/chat-flags'),
    ('GET','/api/v1/expert/documents/00000000-0000-0000-0000-000000000001/preview'),
])
def test_admin_new_scope_allowed(method,path):
    enforce_admin_scope('ADMIN',method,path)


@pytest.mark.parametrize('method,path', [
    ('PATCH','/api/v1/expert/documents/00000000-0000-0000-0000-000000000001/review'),
    ('PATCH','/api/v1/expert/chat-flags/00000000-0000-0000-0000-000000000001/resolve'),
    ('GET','/api/v1/expert/medical-reviews'),('GET','/api/v1/medical/documents'),
    ('POST','/api/v1/expert/documents'),('DELETE','/api/v1/admin/audit'),
])
def test_admin_no_clinical_mutation_or_private_medical_access(method,path):
    with pytest.raises(HTTPException):
        enforce_admin_scope('ADMIN',method,path)


def test_read_dependency_accepts_admin_but_expert_write_does_not():
    request=Request({'type':'http','method':'GET','path':'/api/v1/expert/documents/pending','headers':[]})
    actor=SimpleNamespace(role='ADMIN')
    assert expert.expert_reader.dependency(user=actor,request=request) is actor
    with pytest.raises(HTTPException):
        expert.expert_only.dependency(user=actor,request=request)
