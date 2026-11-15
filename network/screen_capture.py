import io
from typing import Optional
from PIL import Image, ImageGrab
from core.logger import app_logger

class ScreenCaptureEngine:
    """Captures desktop screen frames with dynamic resolution downscaling and JPEG compression."""

    def __init__(self, default_quality: int = 70):
        self.quality = default_quality
        self.last_frame_bytes: Optional[bytes] = None

    def capture_frame(self, max_width: int = 1280, quality: Optional[int] = None) -> Optional[bytes]:
        """Captures full screen, optionally resizes to max_width preserving aspect ratio, returns JPEG bytes."""
        try:
            # Grab desktop via PIL ImageGrab (Fast native Windows BitBlt implementation)
            img = ImageGrab.grab(all_screens=False)
            
            # Downscale if larger than max_width to optimize LAN bandwidth
            w, h = img.size
            if w > max_width:
                new_h = int(h * (max_width / w))
                img = img.resize((max_width, new_h), Image.Resampling.BILINEAR)

            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality or self.quality, optimize=True)
            self.last_frame_bytes = buf.getvalue()
            return self.last_frame_bytes
        except Exception as e:
            app_logger.error(f"Screen capture failed: {e}")
            return None

    def capture_thumbnail(self, width: int = 320, height: int = 180) -> Optional[bytes]:
        """Captures a lightweight thumbnail for the Master grid view."""
        try:
            img = ImageGrab.grab(all_screens=False)
            img = img.resize((width, height), Image.Resampling.BILINEAR)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=55, optimize=True)
            return buf.getvalue()
        except Exception as e:
            app_logger.error(f"Thumbnail capture failed: {e}")
            return None
