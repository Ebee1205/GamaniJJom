"""One-shot DXGI capture for DirectX/fullscreen desktop content."""
import ctypes
import time

from PySide6.QtGui import QImage, QPixmap


def _output_indices(device_name: str) -> tuple[int, int]:
    # These typed DXGI helpers are supplied by the pinned dxcam 0.3.0 dependency.
    # Match the Windows display name: Qt/Win32 monitor order need not match DXGI.
    from dxcam._libs.dxgi import DXGI_OUTPUT_DESC
    from dxcam.util.io import enum_dxgi_adapters, enum_dxgi_outputs

    device_index = 0
    for adapter in enum_dxgi_adapters():
        outputs = enum_dxgi_outputs(adapter)
        if not outputs:
            continue  # DXcam omits adapters without outputs from its device list.
        for output_index, output in enumerate(outputs):
            desc = DXGI_OUTPUT_DESC()
            output.GetDesc(ctypes.byref(desc))
            if desc.AttachedToDesktop and desc.DeviceName.casefold() == device_name.casefold():
                return device_index, output_index
        device_index += 1
    raise OSError(f"GPU 캡처 대상 모니터를 찾을 수 없습니다: {device_name}")


def grab_monitor(device_name: str) -> QPixmap:
    """Return fresh native-resolution pixels; never reuse a pre-capture cached frame."""
    try:
        import dxcam

        device_index, output_index = _output_indices(device_name)
        # BGRA + the bundled NumPy processor avoids an OpenCV dependency.
        with dxcam.create(device_idx=device_index, output_idx=output_index,
                          output_color='BGRA', processor_backend='numpy',
                          backend='dxgi', max_buffer_len=2) as camera:
            deadline = time.monotonic() + 0.6
            while time.monotonic() < deadline:
                frame = camera.grab()
                if frame is not None:
                    if len(frame.shape) != 3 or frame.shape[2] != 4:
                        raise OSError("GPU 캡처 이미지 형식이 올바르지 않습니다.")
                    height, width = frame.shape[:2]
                    # Desktop alpha is undefined: RGB32 keeps the screenshot opaque.
                    image = QImage(frame.tobytes(), width, height, width * 4,
                                   QImage.Format.Format_RGB32).copy()
                    if image.isNull():
                        raise OSError("GPU 캡처 이미지가 비어 있습니다.")
                    return QPixmap.fromImage(image)
                time.sleep(0.01)
        raise OSError("GPU 캡처 프레임을 받지 못했습니다. 게임 화면을 활성화하고 다시 시도해주세요.")
    except ImportError as error:
        raise OSError("GPU 캡처 모듈이 없습니다. requirements.txt의 패키지를 설치해주세요.") from error
    except Exception as error:
        raise OSError(f"GPU 화면 캡처 실패: {error}") from error
