from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QFrame
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QFont
from network.master_server import master_control
from ui.fluent_styles import DARK_THEME_QSS
from core.logger import app_logger

class RemoteTaskManagerDialog(QDialog):
    """Real-Time Remote Process Inspector and Task Manager for Workstations."""

    def __init__(self, pc_name: str, parent=None):
        super().__init__(parent)
        self.pc_name = pc_name
        self.setWindowTitle(f"DataCore - مدير المهام عن بُعد: {pc_name}")
        self.resize(750, 520)
        self.setStyleSheet(DARK_THEME_QSS + """
            QDialog {
                background-color: #0E121E;
            }
            QTableWidget {
                background-color: #121624;
                border: 1px solid #1E2538;
                border-radius: 8px;
            }
            QHeaderView::section {
                background-color: #161B2C;
                color: #94A3B8;
                font-weight: 700;
                padding: 8px;
                border: none;
                border-bottom: 1px solid #232B40;
            }
        """)

        self.processes = []
        self._init_ui()
        self._request_refresh()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Header Bar
        top_h = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel(f"⚡ مدير المهام والعمليات النشطة — {self.pc_name}")
        lbl_title.setStyleSheet("font-size: 16px; font-weight: 800; color: #FFFFFF;")
        self.lbl_sub = QLabel("جاري جلب قائمة العمليات الجارية من المحطة...")
        self.lbl_sub.setStyleSheet("font-size: 11px; color: #94A3B8;")
        v_title.addWidget(lbl_title)
        v_title.addWidget(self.lbl_sub)
        top_h.addLayout(v_title)
        top_h.addStretch()

        self.btn_refresh = QPushButton("🔄 تحديث العمليات")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.setStyleSheet("background-color: #1E293B; color: #F8FAFC; border: 1px solid #334155; border-radius: 6px; padding: 6px 14px; font-weight: 700; font-size: 11px;")
        self.btn_refresh.clicked.connect(self._request_refresh)
        top_h.addWidget(self.btn_refresh)

        layout.addLayout(top_h)

        # Filter Box
        self.txt_filter = QLineEdit()
        self.txt_filter.setPlaceholderText("🔍 ابحث عن اسم العملية أو PID...")
        self.txt_filter.setStyleSheet("background-color: #161B29; border: 1px solid #242D42; border-radius: 8px; padding: 7px 14px; color: #FFFFFF; font-size: 12px;")
        self.txt_filter.textChanged.connect(self._filter_table)
        layout.addWidget(self.txt_filter)

        # Processes Table
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([
            "اسم البرنامج / العملية", "PID", "استهلاك الذاكرة (RAM)", "المستخدم", "الإجراء"
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        layout.addWidget(self.table)

    def _request_refresh(self):
        self.btn_refresh.setEnabled(False)
        self.lbl_sub.setText("⏳ جاري استرجاع قائمة العمليات الجارية من الجهاز عبر الشبكة...")
        master_control.request_process_list(self.pc_name, self._on_process_list_received)

    def _on_process_list_received(self, processes: list):
        self.processes = processes
        QTimer.singleShot(0, self._render_table)

    def _render_table(self):
        self.btn_refresh.setEnabled(True)
        query = self.txt_filter.text().strip().lower()
        filtered = [
            p for p in self.processes
            if query in p.get("name", "").lower() or query in str(p.get("pid", ""))
        ]

        total_mem = sum(p.get("memory_mb", 0) for p in self.processes)
        self.lbl_sub.setText(f"إجمالي العمليات: {len(self.processes)} عملية | إجمالي الذاكرة المستخدمة: {total_mem:.1f} MB")

        self.table.setRowCount(len(filtered))
        for row, p in enumerate(filtered):
            pid = p.get("pid", 0)
            p_name = p.get("name", "Unknown")
            mem = f"{p.get('memory_mb', 0)} MB"
            user = p.get("user", "")

            # Name item
            it_name = QTableWidgetItem(f"⚙️ {p_name}")
            it_name.setForeground(QColor("#FFFFFF"))
            it_name.setFont(QFont("Segoe UI", 9, QFont.Bold))
            self.table.setItem(row, 0, it_name)

            # PID item
            it_pid = QTableWidgetItem(str(pid))
            it_pid.setForeground(QColor("#94A3B8"))
            it_pid.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, it_pid)

            # Memory item
            it_mem = QTableWidgetItem(mem)
            it_mem.setForeground(QColor("#38BDF8"))
            it_mem.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 2, it_mem)

            # User item
            it_user = QTableWidgetItem(user if user else "-")
            it_user.setForeground(QColor("#94A3B8"))
            it_user.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 3, it_user)

            # Kill Button
            btn_kill = QPushButton("إنهاء العملية ❌")
            btn_kill.setCursor(Qt.PointingHandCursor)
            btn_kill.setStyleSheet("""
                QPushButton {
                    background-color: rgba(220, 38, 38, 0.2);
                    color: #F87171;
                    border: 1px solid rgba(220, 38, 38, 0.4);
                    border-radius: 6px;
                    padding: 3px 10px;
                    font-size: 11px;
                    font-weight: 700;
                }
                QPushButton:hover {
                    background-color: #DC2626;
                    color: #FFFFFF;
                }
            """)
            btn_kill.clicked.connect(lambda _, p_id=pid, p_n=p_name: self._kill_process(p_id, p_n))
            self.table.setCellWidget(row, 4, btn_kill)

    def _filter_table(self):
        self._render_table()

    def _kill_process(self, pid: int, name: str):
        self.lbl_sub.setText(f"⏳ جاري إنهاء العملية {name} (PID: {pid})...")
        master_control.kill_process(self.pc_name, pid, name, self._on_process_killed)

    def _on_process_killed(self, result: dict):
        QTimer.singleShot(500, self._request_refresh)
