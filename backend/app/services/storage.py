"""Where uploaded files live.

Callers use storage keys such as ``orders/12/<uuid>.pdf`` (the value kept in
``order_attachments.file_path``) and never touch the filesystem directly, so
an object-storage backend can be added here without changing the routers.
"""
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.core.errors import NotFound


class Storage(Protocol):
    async def save(self, key: str, data: bytes) -> None: ...
    async def delete(self, key: str) -> None: ...
    async def download(self, key: str, media_type: str, filename: str) -> Response: ...


class LocalStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise NotFound("File not found")
        return path

    async def save(self, key: str, data: bytes) -> None:
        path = self._path(key)

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        await run_in_threadpool(write)

    async def delete(self, key: str) -> None:
        await run_in_threadpool(self._path(key).unlink, missing_ok=True)

    async def download(self, key: str, media_type: str, filename: str) -> Response:
        path = self._path(key)
        if not path.is_file():
            raise NotFound("File missing from storage")
        return FileResponse(path=str(path), media_type=media_type, filename=filename)


@lru_cache
def get_storage() -> Storage:
    if settings.STORAGE_BACKEND == "local":
        return LocalStorage(settings.UPLOAD_DIR)
    raise RuntimeError(f"Unknown STORAGE_BACKEND: {settings.STORAGE_BACKEND}")
