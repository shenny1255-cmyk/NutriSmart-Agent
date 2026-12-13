from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import User
from app.security import decode_token

bearer = HTTPBearer(auto_error=False)


def enforce_admin_scope(role: str, method: str, path: str) -> None:
    """ADMIN quản trị tài khoản, tài liệu và phản hồi AI; Expert duyệt lộ trình."""
    import re
    path = path.rstrip('/')
    allowed = method == 'GET' and path in (
        '/api/v1/admin/audit', '/api/v1/auth/me', '/api/v1/admin/users',
        '/api/v1/expert/documents/pending', '/api/v1/expert/chat-flags', '/api/v1/admin/doc-categories', '/api/v1/sources',
    )
    # Để FastAPI trả 422 cho ID sai định dạng sau khi kiểm tra phạm vi route.
    identifier = r'[^/]+'
    allowed = allowed or (method == 'GET' and (path.startswith('/api/v1/articles') or path.startswith('/api/v1/sources/')))
    allowed = allowed or (method == 'GET' and path == '/api/v1/catalog/document-categories')
    allowed = allowed or (method == 'PATCH' and re.fullmatch(r'/api/v1/expert/(documents/[^/]+/(review|category)|chat-flags/[^/]+/resolve)', path))
    allowed = allowed or (method == 'GET' and re.fullmatch(r'/api/v1/expert/documents/' + identifier + r'/preview', path))
    allowed = allowed or (method == 'PUT' and path == '/api/v1/auth/me/avatar')
    allowed = allowed or (method == 'POST' and path == '/api/v1/admin/users')
    allowed = allowed or (method == 'DELETE' and path == '/api/v1/admin/users/bulk-delete')
    allowed = allowed or (method == 'DELETE' and re.fullmatch(r'/api/v1/admin/users/' + identifier, path))
    allowed = allowed or (method == 'PATCH' and re.fullmatch(r'/api/v1/admin/users/' + identifier + r'/role', path))
    if role == 'ADMIN' and not allowed:
        raise HTTPException(403, 'ADMIN không có quyền thực hiện thao tác chuyên môn này.')


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    request: Request,
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if cred is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Thiếu token")

    payload = decode_token(cred.credentials)
    if payload is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token không hợp lệ")

    import uuid
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token không hợp lệ")
    user = db.query(User).filter(User.id == user_id).first()  # type: ignore
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Người dùng không tồn tại")

    # Đăng nhập đơn thiết bị: lần đăng nhập mới tăng token_version nên token cũ lệch "tv".
    # Miễn trừ cho các tài khoản demo để phục vụ trình diễn và chấm điểm đồ án nhiều người cùng lúc.
    demo_emails = {
        "demo@nutrismart.vn",
        "bacsi@nutrismart.vn",
        "30ngay@nutrismart.vn",
        "bobua@nutrismart.vn",
        "choduyet@nutrismart.vn",
        "taikhoanmoi@nutrismart.vn",
        "user1@nutrismart.vn",
        "user2@nutrismart.vn",
        "expert1@nutrismart.vn",
    }
    if str(user.email).lower() not in demo_emails and payload.get("tv") != user.token_version:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Phiên đăng nhập đã hết hạn hoặc tài khoản đã được đăng nhập trên thiết bị khác",
        )

    enforce_admin_scope(str(user.role), request.method, request.url.path)
    return user
def require_role(*allowed_roles: str):
    """Trả về dependency chặn nếu role người dùng không nằm trong allowed_roles."""
    def checker(user: User = Depends(get_current_user), request: Request = None) -> User:
        if request is not None:
            enforce_admin_scope(str(user.role), request.method, request.url.path)
        if user.role not in allowed_roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"Yêu cầu quyền: {', '.join(allowed_roles)}",
            )
        return user
    return checker
