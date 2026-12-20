"""Auth boundaries, public avatar delivery and standalone HTTP transports."""

import base64
import io
from contextlib import asynccontextmanager

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
from starlette.datastructures import Headers

from app.api import auth, create_app
from app.auth import avatars, database
from app.config.settings import settings
from app.mcp.fastmcp_server import create_nl2sql_server
from tests.api_client import authenticated_client

# One-pixel fixtures independent of a host imaging library.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YA"
    "AAAASUVORK5CYII="
)
GIF = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==")
JPEG = base64.b64decode(
    "/9j/2wBDAAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEB"
    "AQEBAQEBAQEBAQEBAQH/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAAAP/EABQQAQAA"
    "AAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AP//Z"
)
WEBP = base64.b64decode("UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD+JaQAA3AAAAAA")


@pytest.mark.parametrize("secret", ["", "short", " " * 32, "change-me-in-production"])
def test_both_http_transports_share_rest_jwt_boundary(monkeypatch, secret):
    monkeypatch.setattr(settings, "jwt_secret", secret)
    server = create_nl2sql_server()
    for transport in ("sse", "streamable-http"):
        with pytest.raises(ValueError, match="JWT_SECRET"):
            server.http_app(transport=transport)
    with pytest.raises(ValueError, match="JWT_SECRET"):
        create_app()


@pytest.mark.parametrize("method,path,field,other", [
    ("POST", "login", "password", {"email": "test@example.test"}),
    ("PUT", "password", "old_password", {"new_password": "synthetic"}),
    ("PUT", "password", "new_password", {"old_password": "synthetic"}),
    ("DELETE", "account", "password", {}),
])
def test_all_password_fields_bound_utf8_before_using_bcrypt(method, path, field, other):
    marker = "密" * 25
    response = authenticated_client(create_app()).request(
        method, "/api/v1/auth/" + path, json={field: marker, **other},
    )
    assert response.status_code == 422
    assert "72" in response.text and marker not in response.text


def test_validation_does_not_echo_password_or_raw_request():
    response = TestClient(create_app()).post(
        "/api/v1/auth/login", json={"email": "a@example.test", "password": "private-" * 18},
    )
    assert response.status_code == 422
    assert "private-" not in response.text and "password" in response.text


@pytest.mark.parametrize("path", ["register", "login"])
def test_account_unavailable_has_explicit_status(monkeypatch, path):
    monkeypatch.setattr(database, "auth_database_ready", lambda: False)
    monkeypatch.setattr(settings, "registration_token", "test-invitation")
    response = TestClient(create_app()).post(
        "/api/v1/auth/" + path, headers={"X-Registration-Token": "test-invitation"},
        json={"email": "a@example.test", "password": "密" * 24, "username": "fixture"},
    )
    assert response.status_code == 503


@pytest.mark.parametrize("content,mime", [
    (b"", "image/jpeg"), (b"plain text", "image/png"), (PNG, "image/jpeg"),
    (JPEG[:-1], "image/jpeg"), (JPEG[:10] + JPEG[-2:], "image/jpeg"),
    (GIF[:-1], "image/gif"), (PNG[:12], "image/png"), (PNG, "text/plain"),
    (b"RIFF\x04\0\0\0WEBP", "image/webp"),
    (PNG.replace(b"IDAT", b"IDAT" + b"fake"), "image/png"),
    (WEBP[:16] + b"\xff" * 4 + WEBP[20:], "image/webp"),
])
def test_avatar_invalid_bytes_never_persist(tmp_path, monkeypatch, content, mime):
    monkeypatch.setattr(auth, "_AVATAR_DIR", tmp_path)
    result = authenticated_client(create_app()).post(
        "/api/v1/auth/avatar", files={"file": ("test.png", content, mime)},
    )
    assert result.status_code == 400
    assert not list(tmp_path.iterdir())


def test_avatar_request_is_bounded_before_multipart_spooling(monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "_AVATAR_DIR", tmp_path)
    client = authenticated_client(create_app())
    response = client.post("/api/v1/auth/avatar", files={
        "file": ("photo.png", b"0" * (auth.MAX_BYTES + 65536), "image/png")
    })
    assert response.status_code == 400
    assert "上传请求过大" in response.json()["detail"]
    assert not list(tmp_path.iterdir())


def test_account_connection_loss_is_explicit_and_redacted(monkeypatch):
    @asynccontextmanager
    async def dropped():
        raise OSError("private database host")
        yield

    monkeypatch.setattr(auth, "get_connection", dropped)
    response = TestClient(create_app()).post(
        "/api/v1/auth/login", json={"email": "a@example.test", "password": "密" * 24},
    )
    assert response.status_code == 503
    assert "private database" not in response.text


async def test_avatar_read_is_bounded_before_writing(monkeypatch, tmp_path):
    class LimitedUpload(UploadFile):
        async def read(self, size=-1):
            assert 0 < size <= 5 * 1024 * 1024 + 1
            return b"0" * size

    monkeypatch.setattr(auth, "_AVATAR_DIR", tmp_path)
    with pytest.raises(HTTPException) as error:
        await auth.upload_avatar(
            LimitedUpload(io.BytesIO(), headers=Headers({"content-type": "image/png"})),
            {"user_id": 1, "tenant_id": 1, "token_version": 0},
        )
    assert error.value.status_code == 400 and not list(tmp_path.iterdir())


@pytest.mark.parametrize("data,mime,ext", [
    (PNG, "image/png", ".png"), (GIF, "image/gif", ".gif"),
    (WEBP, "image/webp", ".webp"), (JPEG, "image/jpeg", ".jpg"),
])
def test_avatar_mime_comes_from_data_and_old_images_remain_available(
    monkeypatch, tmp_path, data, mime, ext,
):
    monkeypatch.setattr(auth, "_AVATAR_DIR", tmp_path)
    client = TestClient(create_app())
    generated = avatars.save_avatar(tmp_path, 1, data, avatars.avatar_type(data))
    assert generated.suffix == ext and len(generated.stem.removeprefix("1_")) == 32
    assert client.get("/avatars/" + generated.name).content == data
    name = "1_1234abcd" + ext
    (tmp_path / name).write_bytes(data)
    response = client.get("/avatars/" + name)
    assert response.status_code == 200 and response.content == data
    assert response.headers["content-type"] == mime
    assert response.headers["x-content-type-options"] == "nosniff"
    for invalid in ("1_abcd1234.html", "1_87654321.png", "1_123abcde.jpg"):
        (tmp_path / invalid).write_bytes(b"not an image")
        assert client.get("/avatars/" + invalid).status_code == 404


async def test_conflicting_account_does_not_leave_new_avatar(monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "_AVATAR_DIR", tmp_path)
    old = tmp_path / "1_1234abcd.png"
    old.write_bytes(PNG)

    @asynccontextmanager
    async def expired_account():
        assert len(list(tmp_path.glob("*.png"))) == 2
        assert not list(tmp_path.glob("*.html"))
        raise HTTPException(401, "expired session")
        yield

    monkeypatch.setattr(auth, "get_connection", expired_account)
    upload = UploadFile(
        io.BytesIO(PNG), filename="ignored.html", headers=Headers({"content-type": "image/png"}),
    )
    with pytest.raises(HTTPException) as error:
        await auth.upload_avatar(upload, {"user_id": 1, "tenant_id": 1, "token_version": 0})
    assert error.value.status_code == 401
    assert list(tmp_path.iterdir()) == [old] and old.read_bytes() == PNG
