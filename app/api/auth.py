"""Auth API endpoints — register, login, current-user, password change, avatar, account deletion.

POST   /api/v1/auth/register  — create account (returns JWT)
POST   /api/v1/auth/login     — authenticate (returns JWT)
GET    /api/v1/auth/me        — get current user (requires Bearer token)
PUT    /api/v1/auth/password  — change password
POST   /api/v1/auth/avatar    — upload avatar image
DELETE /api/v1/auth/account   — delete account
"""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import AsyncIterator, Callable, Coroutine, Sequence
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Any

from aiomysql import Cursor, Error, IntegrityError
from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool
from starlette.types import Message

from app.auth import database
from app.auth.avatars import MAX_BYTES, avatar_type, save_avatar
from app.auth.database import get_connection
from app.auth.models import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.auth.tenant import DEFAULT_TENANT_ID, normalize_tenant_id


def _bounded_avatar_form(request: Request) -> Request:
    """Enforce the upload bound before multipart parsing can spool a large file."""
    # The exact file cap is checked separately. Allow room for multipart headers.
    remaining = MAX_BYTES + 64 * 1024

    async def receive() -> Message:
        nonlocal remaining
        message = await request.receive()
        remaining -= len(message.get("body", b""))
        if remaining < 0:
            raise HTTPException(400, "头像上传请求过大，图片大小不能超过 5MB")
        return message

    return Request(request.scope, receive=receive)


class AuthRoute(APIRoute):
    """Validation errors must never include a password or raw registration body."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                if self.path.endswith("/avatar"):
                    request = _bounded_avatar_form(request)
                return await original(request)
            except RequestValidationError as exc:
                errors = [
                    {k: item[k] for k in ("loc", "msg", "type") if k in item}
                    for item in exc.errors()
                ]
                raise HTTPException(422, detail=errors) from None

        return handle


router = APIRouter(route_class=AuthRoute)
_security = HTTPBearer(auto_error=False)
_ACCOUNT_KEY = "id = %s AND tenant_id = %s AND token_version = %s"


@asynccontextmanager
async def _account_cursor() -> AsyncIterator[Cursor]:
    """A ready pool can still lose connectivity between requests."""
    try:
        async with get_connection() as conn, conn.cursor() as cursor:
            yield cursor
    except IntegrityError:
        raise
    except (Error, OSError, RuntimeError):
        raise HTTPException(503, "账号数据库暂不可用，请稍后重试") from None


def _account_params(user: dict[str, Any]) -> tuple[int, int, int]:
    return user["user_id"], user["tenant_id"], user["token_version"]


def _auth_column_names(description: Sequence[Sequence[object]] | None) -> list[str]:
    """A fetched auth row requires valid DB-API column metadata."""
    if not description:
        raise HTTPException(status_code=503, detail="Authentication database metadata unavailable")
    names = []
    for column in description:
        if not column:
            raise HTTPException(
                status_code=503, detail="Authentication database metadata unavailable"
            )
        name = column[0]
        if not isinstance(name, str):
            raise HTTPException(
                status_code=503, detail="Authentication database metadata unavailable"
            )
        names.append(name)
    return names

# Avatar upload directory
_AVATAR_DIR = Path(__file__).parent.parent.parent / "data" / "avatars"


def _check_password_input(*passwords: str) -> None:
    if any(len(password.encode("utf-8")) > 72 for password in passwords):
        raise HTTPException(status_code=422, detail="密码不能超过 72 个 UTF-8 字节")
    if not database.auth_database_ready():
        raise HTTPException(status_code=503, detail="账号数据库暂不可用，请稍后重试")


# ── Helper: build response from a row ───────────────────────────


def _row_to_response(row: dict[str, Any]) -> UserResponse:
    """Convert a users table row dict to a UserResponse."""
    return UserResponse(
        id=row["id"],
        username=row["username"],
        email=row["email"],
        tenant_id=normalize_tenant_id(row.get("tenant_id", DEFAULT_TENANT_ID)),
        avatar_url=row.get("avatar_url", ""),
        created_at=row["created_at"].isoformat()
        if hasattr(row["created_at"], "isoformat")
        else str(row["created_at"]),
    )


def _row_to_token(row: dict[str, Any]) -> TokenResponse:
    """Convert a users table row dict to a TokenResponse with JWT."""
    user_id = row["id"]
    username = row["username"]
    tenant_id = normalize_tenant_id(row.get("tenant_id", DEFAULT_TENANT_ID))
    token = create_access_token(user_id, username, tenant_id, token_version=row["token_version"])
    return TokenResponse(
        access_token=token,
        user=_row_to_response(row),
    )


# ── Auth dependency ─────────────────────────────────────────────


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_security)],
) -> dict[str, Any]:
    """Authenticate the signed claims against the current account before authorization."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
    except Exception:
        raise HTTPException(status_code=401, detail="登入已过期，请重新登入") from None

    user_id = payload.get("sub")
    username = payload.get("username")
    if not user_id or not username:
        raise HTTPException(status_code=401, detail="无效的认证令牌")

    try:
        numeric_id = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token subject") from None
    if not 1 <= numeric_id <= 2**31 - 1:
        raise HTTPException(status_code=401, detail="Invalid token subject")
    tenant_id = payload.get("tenant_id", DEFAULT_TENANT_ID)
    if type(tenant_id) is not int or tenant_id < 1:
        raise HTTPException(status_code=401, detail="Invalid tenant claim")
    version = payload.get("token_version", 0)
    if type(version) is not int or version < 0:
        raise HTTPException(status_code=401, detail="Invalid token version")
    try:
        state = await database.read_token_state(numeric_id)
    except Exception:
        raise HTTPException(status_code=503, detail="Authentication database unavailable") from None
    if state != (tenant_id, version):
        raise HTTPException(status_code=401, detail="Session expired, sign in again")
    return {
        "user_id": numeric_id, "username": username,
        "tenant_id": tenant_id, "token_version": version,
    }


# ── Endpoints ───────────────────────────────────────────────────


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(
    body: RegisterRequest,
    registration_token: Annotated[str | None, Header(alias="X-Registration-Token")] = None,
) -> TokenResponse:
    """Register a new user account. Returns a JWT token on success."""
    from app.config.settings import settings

    if not settings.registration_token:
        raise HTTPException(status_code=403, detail="注册暂未开放，请联系管理员")
    if not secrets.compare_digest(
        (registration_token or "").encode("utf-8"), settings.registration_token.encode("utf-8")
    ):
        raise HTTPException(status_code=403, detail="邀请码无效，请检查后重试")
    _check_password_input(body.password)

    try:
        async with _account_cursor() as cur:
            # Check for duplicate email
            await cur.execute("SELECT id FROM users WHERE email = %s", (body.email,))
            if await cur.fetchone():
                raise HTTPException(status_code=409, detail="该邮箱已被注册")

            # Check for duplicate username
            await cur.execute("SELECT id FROM users WHERE username = %s", (body.username,))
            if await cur.fetchone():
                raise HTTPException(status_code=409, detail="该用户名已被使用")

            # Insert new user
            pw_hash = await asyncio.to_thread(hash_password, body.password)
            await cur.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
                (body.username, body.email, pw_hash),
            )
            user_id = cur.lastrowid

            # Fetch back the inserted row
            await cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
            row = await cur.fetchone()
            if row is None:
                raise HTTPException(status_code=500, detail="注册失败，请稍后重试")

            # Build response (dict keyed by column name)
            cols = _auth_column_names(cur.description)
            user_row = dict(zip(cols, row, strict=True))

    except HTTPException:
        raise
    except IntegrityError as e:
        if e.args and e.args[0] == 1062:
            raise HTTPException(status_code=409, detail="该邮箱或用户名已被注册") from None
        raise HTTPException(status_code=500, detail="注册失败，请稍后重试") from e
    except Exception as e:
        raise HTTPException(status_code=500, detail="数据库连接失败，请稍后重试") from e

    return _row_to_token(user_row)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest) -> TokenResponse:
    """Authenticate with email + password. Returns a JWT token."""
    _check_password_input(body.password)
    try:
        async with _account_cursor() as cur:
            await cur.execute("SELECT * FROM users WHERE email = %s", (body.email,))
            row = await cur.fetchone()
            if row is None:
                raise HTTPException(status_code=401, detail="邮箱或密码错误")

            cols = _auth_column_names(cur.description)
            user_row = dict(zip(cols, row, strict=True))

            if not await asyncio.to_thread(
                verify_password, body.password, user_row["password_hash"]
            ):
                raise HTTPException(status_code=401, detail="邮箱或密码错误")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="数据库连接失败，请稍后重试") from e

    return _row_to_token(user_row)


@router.get("/me", response_model=UserResponse)
async def me(current_user: Annotated[dict[str, Any], Depends(get_current_user)]) -> UserResponse:
    """Return the currently authenticated user's profile."""
    try:
        async with _account_cursor() as cur:
            await cur.execute(
                f"SELECT * FROM users WHERE {_ACCOUNT_KEY}", _account_params(current_user),
            )
            row = await cur.fetchone()
            if row is None:
                raise HTTPException(status_code=401, detail="Session expired, sign in again")

            cols = _auth_column_names(cur.description)
            user_row = dict(zip(cols, row, strict=True))

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="数据库连接失败，请稍后重试") from e

    return _row_to_response(user_row)


@router.get("/workspace")
async def workspace(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
    response: Response,
) -> dict[str, Any]:
    from app.auth.access import workspace_access
    from app.config.settings import settings

    response.headers["Cache-Control"] = "no-store"
    access = workspace_access(current_user)
    return {
        "id": current_user["user_id"],
        "tenant_id": current_user["tenant_id"],
        "username": current_user["username"],
        "access": access,
        **({"configuration_read_only": True} if access in {"system", "tenant"}
           and settings.shared_worker_release else {}),
    }


@router.put("/password")
async def change_password(
    body: ChangePasswordRequest,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> dict[str, Any]:
    """Change the current user's password."""
    _check_password_input(body.old_password, body.new_password)
    try:
        async with _account_cursor() as cur:
            # Fetch current user
            params = _account_params(current_user)
            await cur.execute(f"SELECT * FROM users WHERE {_ACCOUNT_KEY}", params)
            row = await cur.fetchone()
            if row is None:
                raise HTTPException(status_code=401, detail="Session expired, sign in again")

            cols = _auth_column_names(cur.description)
            user_row = dict(zip(cols, row, strict=True))

            # Verify old password
            if not await asyncio.to_thread(
                verify_password, body.old_password, user_row["password_hash"]
            ):
                raise HTTPException(status_code=400, detail="当前密码错误")

            # Update password
            new_hash = await asyncio.to_thread(hash_password, body.new_password)
            changed = await cur.execute(
                f"UPDATE users SET password_hash = %s WHERE {_ACCOUNT_KEY} AND password_hash = %s",
                (new_hash, *params, user_row["password_hash"]),
            )
            if changed != 1:
                raise HTTPException(status_code=401, detail="Account changed, sign in again")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="密码修改失败，请稍后重试") from e

    return {"status": "ok", "message": "密码修改成功"}


@router.post("/avatar")
async def upload_avatar(
    file: Annotated[UploadFile, File()],
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> dict[str, Any]:
    """Upload a new avatar image for the current user."""
    contents = await file.read(MAX_BYTES + 1)
    if len(contents) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="图片大小不能超过 5MB")
    try:
        mime = await run_in_threadpool(avatar_type, contents)
        if mime != file.content_type:
            raise ValueError("Mismatched image type")
    except ValueError:
        raise HTTPException(400, detail="请上传有效的 JPEG、PNG、GIF 或 WebP 图片") from None

    try:
        filepath = await run_in_threadpool(
            save_avatar, _AVATAR_DIR, current_user["user_id"], contents, mime
        )
    except OSError:
        raise HTTPException(503, detail="头像存储暂不可用，请稍后重试") from None
    avatar_url = f"/avatars/{filepath.name}"

    # Update database
    try:
        async with _account_cursor() as cur:
            changed = await cur.execute(
                f"UPDATE users SET avatar_url = %s WHERE {_ACCOUNT_KEY}",
                (avatar_url, *_account_params(current_user)),
            )
            if changed != 1:
                raise HTTPException(status_code=401, detail="Session expired, sign in again")
    except BaseException as exc:
        with suppress(OSError):
            filepath.unlink(missing_ok=True)
        if isinstance(exc, HTTPException) or not isinstance(exc, Exception):
            raise
        raise HTTPException(status_code=503, detail="头像更新失败，请稍后重试") from exc

    return {"status": "ok", "avatar_url": avatar_url, "message": "头像更新成功"}


@router.delete("/account")
async def delete_account(
    body: DeleteAccountRequest,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> dict[str, Any]:
    """Permanently delete the current user's account."""
    _check_password_input(body.password)
    try:
        async with _account_cursor() as cur:
            # Fetch current user
            params = _account_params(current_user)
            await cur.execute(f"SELECT * FROM users WHERE {_ACCOUNT_KEY}", params)
            row = await cur.fetchone()
            if row is None:
                raise HTTPException(status_code=401, detail="Session expired, sign in again")

            cols = _auth_column_names(cur.description)
            user_row = dict(zip(cols, row, strict=True))

            # Verify password
            if not await asyncio.to_thread(
                verify_password, body.password, user_row["password_hash"]
            ):
                raise HTTPException(status_code=400, detail="密码错误，无法注销账号")

            # Delete user
            removed = await cur.execute(
                f"DELETE FROM users WHERE {_ACCOUNT_KEY} AND password_hash = %s",
                (*params, user_row["password_hash"]),
            )
            if removed != 1:
                raise HTTPException(status_code=401, detail="Account changed, sign in again")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="账号注销失败，请稍后重试") from e

    return {"status": "ok", "message": "账号已注销"}
