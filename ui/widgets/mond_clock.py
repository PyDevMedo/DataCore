from pathlib import Path
from datetime import datetime
from PyQt5.QtWidgets import QWidget
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPainter, QImage, QPixmap
from core.logger import app_logger
from config import ASSETS_DIR

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


class MondClockWidget(QWidget):
    """
    Faithful recreation of the iconic Mond Rainmeter Clock widget.
    Renders authentic Anurati (stencil futuristic) and Quicksand typography
    with precise letter tracking, exactly as defined in Mond's Clock.ini.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(680, 160)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._pixmap = None

        # Resolve font paths from assets/fonts
        fonts_dir = ASSETS_DIR / "fonts"
        self.anurati_path = fonts_dir / "Anurati.otf"
        self.quicksand_path = fonts_dir / "Quicksand.otf"

        self._font_day = None
        self._font_date = None
        self._font_time = None
        self._load_fonts()

        self.update_clock()

    def _load_fonts(self):
        if not HAS_PIL:
            app_logger.warning("PIL not installed; MondClock cannot load custom fonts.")
            return

        try:
            if self.anurati_path.exists():
                self._font_day = ImageFont.truetype(str(self.anurati_path), 44)
            if self.quicksand_path.exists():
                self._font_date = ImageFont.truetype(str(self.quicksand_path), 15)
                self._font_time = ImageFont.truetype(str(self.quicksand_path), 14)
        except Exception as e:
            app_logger.warning(f"Could not load Mond custom fonts: {e}")

    def update_clock(self):
        """Re-renders the clock widget in real-time."""
        now = datetime.now()
        day_text = now.strftime("%A").upper()
        month_en = now.strftime("%B").upper()
        date_text = f"{now.day}  {month_en},  {now.year}."
        time_text = f"- {now.strftime('%I:%M %p')} -"

        if not HAS_PIL or not self._font_day:
            return

        try:
            W, H = self.width(), self.height()
            im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw = ImageDraw.Draw(im)

            def draw_spaced(text, font, y_pos, color, tracking=10):
                if not font:
                    return
                char_widths = [draw.textlength(ch, font=font) for ch in text]
                total_w = sum(char_widths) + (len(text) - 1) * tracking
                x = (W - total_w) / 2
                for ch, cw in zip(text, char_widths):
                    draw.text((x, y_pos), ch, font=font, fill=color)
                    x += cw + tracking

            # 1. Day: Anurati font, tracking=12 (matches InlineSetting=CharacterSpacing | 10 | 10)
            draw_spaced(day_text, self._font_day, 6, (255, 255, 255, 255), tracking=12)

            # 2. Date: Quicksand font, subtle tracking=2
            draw_spaced(date_text, self._font_date, 74, (255, 255, 255, 245), tracking=2)

            # 3. Time: Quicksand font, subtle tracking=2
            draw_spaced(time_text, self._font_time, 114, (255, 255, 255, 220), tracking=2)

            data = im.tobytes()
            qim = QImage(data, W, H, W * 4, QImage.Format_RGBA8888)
            self._pixmap = QPixmap.fromImage(qim)
            self.update()
        except Exception as e:
            app_logger.error(f"Error rendering Mond clock: {e}")

    def paintEvent(self, event):
        if self._pixmap:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.drawPixmap(0, 0, self._pixmap)
