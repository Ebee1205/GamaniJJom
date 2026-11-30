"""Windows 단일 인스턴스 보장을 위한 named mutex 래퍼."""
import ctypes
from ctypes import wintypes as wt

ERROR_ALREADY_EXISTS = 183
DEFAULT_MUTEX_NAME = "Local\\GamaniJJom-SingleInstance"

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_create_mutex = _kernel32.CreateMutexW
_create_mutex.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
_create_mutex.restype = wt.HANDLE
_close_handle = _kernel32.CloseHandle
_close_handle.argtypes = [wt.HANDLE]
_close_handle.restype = wt.BOOL


class SingleInstanceGuard:
    def __init__(self, name: str = DEFAULT_MUTEX_NAME):
        self._handle = _create_mutex(None, False, name)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        # CreateMutex는 이미 존재하면 핸들을 돌려주면서 이 오류 코드를 남긴다.
        self.is_primary = ctypes.get_last_error() != ERROR_ALREADY_EXISTS

    def close(self) -> None:
        if self._handle:
            _close_handle(self._handle)
            self._handle = None
