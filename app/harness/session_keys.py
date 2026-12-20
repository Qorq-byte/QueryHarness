"""Storage and lock keys for tenant-aware conversation sessions."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from hashlib import sha256

from app.auth.tenant import DEFAULT_TENANT_ID, get_current_tenant_id
from app.db.runtime import temporary_gate


def scoped_session_key(session_id: str) -> str | bytes:
    """Keep legacy text keys separate from all non-default tenant keys."""
    tenant_id = get_current_tenant_id()
    if tenant_id == DEFAULT_TENANT_ID:
        return session_id
    # Invalid as a UTF-8 leading byte, so no legacy text ID can hash to this input.
    return b"\xff" + f"{tenant_id}:{session_id}".encode()


def shared_session_digest(session_id: str) -> str:
    """Use the same digest for MySQL snapshots and their coordination locks."""
    key = scoped_session_key(session_id)
    return sha256(key.encode() if isinstance(key, str) else key).hexdigest()


@asynccontextmanager
async def session_gate(session_id: str) -> AsyncIterator[None]:
    """Serialize queries and version mutations on the same tenant's session."""
    async with temporary_gate(("session", scoped_session_key(session_id))):
        yield
