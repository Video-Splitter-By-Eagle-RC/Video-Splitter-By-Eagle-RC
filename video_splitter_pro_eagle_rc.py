"""
Video Splitter Pro — EAGLE RC Edition (Master Build)
Custom branded release. Deep-optimized Smart Sync queue rendering, 
thread-safe background execution, and globally responsive Drag & Drop UI.

[Reviewed & patched build — see changelog at bottom of file]
"""

import sys, os, math, shutil, json, time, re, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor

# Add these imports for login system
from login_window import LoginDialog
from PySide6.QtWidgets import QDialog

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QLineEdit, QProgressBar, QTabWidget, QScrollArea,
    QFileDialog, QCheckBox, QButtonGroup, QFrame, QMessageBox, QSplitter, 
    QSpacerItem, QSizePolicy, QSlider, QRadioButton, QComboBox, QFontComboBox, QColorDialog, QAbstractButton
)
from PySide6.QtCore import Qt, QObject, Signal, Slot, QTimer, QMetaObject, Q_ARG, QPropertyAnimation, Property, QEasingCurve
from PySide6.QtGui import QFont, QDragEnterEvent, QDropEvent, QPixmap, QPainter, QFontMetrics, QColor, QPainterPath, QIcon

# ─────────────────────────────────────────────────────────────
#  FFmpeg Core Utilities
# ─────────────────────────────────────────────────────────────
def resource_path(rel):
    """Safely retrieves bundled assets (FFmpeg/Logos) if compiled via PyInstaller."""
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)

def find_ffmpeg():
    """Locates FFmpeg in the local directory or system PATH."""
    for name in ("ffmpeg.exe", "ffmpeg"):
        b = resource_path(name)
        if os.path.isfile(b): return b, resource_path(name.replace("ffmpeg","ffprobe"))
    if shutil.which("ffmpeg"): return "ffmpeg", "ffprobe"
    return None, None

FFMPEG, FFPROBE = find_ffmpeg()
NO_WIN = {"creationflags": 0x08000000} if sys.platform == "win32" else {}

def probe_video(path):
    """Securely extracts video metadata with mathematical fallbacks."""
    try:
        r = subprocess.run(
            [FFPROBE,"-v","error","-show_entries","format=duration,size:stream=width,height,r_frame_rate,codec_name","-select_streams","v:0","-of","json",path], 
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20, **NO_WIN
        )
        d = json.loads(r.stdout); fmt = d.get("format",{}); s = (d.get("streams") or [{}])[0]
        
        try: 
            n, dv = s.get("r_frame_rate","0/1").split("/")
            fps = round(int(n)/int(dv),1) if int(dv) != 0 else 0.0
        except: 
            fps = 0.0
            
        return {
            "duration": float(fmt.get("duration", 0)),
            "size": int(fmt.get("size", 0)),
            "width": int(s.get("width") or 1920),  
            "height": int(s.get("height") or 1080),
            "fps": fps,
            "codec": s.get("codec_name","—").upper()
        }
    except: return None

def auto_scene_detect(path, threshold=0.3):
    """Optimized: Scales down to 480p and drops audio strictly for detection."""
    cmd = [FFMPEG,"-i",path,"-vf",f"scale=480:-2,select='gt(scene,{threshold})',showinfo","-an","-f","null","-"]
    try:
        proc = subprocess.Popen(cmd, stderr=subprocess.PIPE, text=True, **NO_WIN)
        times = []
        for line in proc.stderr:
            m = re.search(r'pts_time:([0-9.]+)', line)
            if m: times.append(float(m.group(1)))
        return times
    except: return []

def fmt_dur(s):
    if s <= 0 or math.isnan(s) or math.isinf(s): return "00:00"
    h,r = divmod(int(s),3600); m,s = divmod(r,60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def fmt_size(b):
    for u in ("B","KB","MB","GB","TB"):
        if b < 1024: return f"{b:.1f} {u}"
        b /= 1024
    return "0 B"

def create_text_watermark(text, font_family, hex_color, cache_dir):
    """
    Generates an ultra-crisp transparent PNG from text using advanced FontMetrics.

    PATCH: base render size bumped from 100pt -> 400pt (4x native resolution).
    Reason: the previous 100pt render produced a small source PNG that had to be
    UPSCALED by ffmpeg for large watermark-size percentages on high-res video
    (e.g. 50% size on 4K = ~3.8x upscale), causing visibly blurry text.
    Rendering at 400pt means ffmpeg almost always DOWNSCALES instead, which
    preserves sharpness. Padding is scaled proportionally to keep the same
    visual margin ratio as the original 100pt design (0.8px padding per pt).
    """
    font_size = 400
    font = QFont(font_family, font_size, QFont.Bold)
    fm = QFontMetrics(font)

    pad = int(font_size * 0.8)   # proportional to original 80px @ 100pt
    width = fm.horizontalAdvance(text) + pad
    height = fm.height() + pad
    
    pm = QPixmap(width, height)
    pm.fill(Qt.transparent)
    
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setFont(font)
    painter.setPen(QColor(hex_color))
    painter.drawText(pm.rect(), Qt.AlignCenter, text)
    painter.end()
    
    path = os.path.join(cache_dir, "temp_text_wm.png")
    pm.save(path, "PNG")
    return path

# ─────────────────────────────────────────────────────────────
#  Custom Animated Toggle Switch
# ─────────────────────────────────────────────────────────────
class ToggleSwitch(QAbstractButton):
    def __init__(self, parent=None, bg_color="#5E6AD2"):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(46, 24)
        self._position = 2
        self.bg_color = bg_color
        self.anim = QPropertyAnimation(self, b"position")
        self.anim.setEasingCurve(QEasingCurve.InOutBack)
        self.anim.setDuration(250)
        self.toggled.connect(self.start_transition)
        self.setCursor(Qt.PointingHandCursor)

    def get_pos(self): return self._position
    def set_pos(self, pos): self._position = pos; self.update()
    position = Property(float, get_pos, set_pos)

    def start_transition(self, checked):
        self.anim.setStartValue(self.position)
        self.anim.setEndValue(22 if checked else 2)
        self.anim.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), 12, 12)
        color = QColor(self.bg_color) if self.isChecked() else QColor("#2A2A32")
        painter.fillPath(path, color)
        
        painter.setBrush(QColor("#FFFFFF"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(int(self._position), 2, 20, 20)

# ─────────────────────────────────────────────────────────────
#  Master CSS Theme
# ─────────────────────────────────────────────────────────────
STYLESHEET = """
QWidget { font-family: "Segoe UI", sans-serif; color: #E8E8F0; font-size: 13px; }
QMainWindow { background-color: #0A0A0C; }
QMessageBox { background-color: #17171B; }

/* Responsive Splitter */
QSplitter::handle:horizontal { background-color: #2A2A32; width: 4px; border-radius: 2px;}
QSplitter::handle:horizontal:hover { background-color: #5E6AD2; }
QSplitter::handle:vertical { background-color: #2A2A32; height: 4px; border-radius: 2px;}
QSplitter::handle:vertical:hover { background-color: #5E6AD2; }

/* Structural Panels */
#leftPanel { background-color: #111114; border-radius: 8px; margin: 10px; }
#rightPanel { background-color: #17171B; border-radius: 8px; margin: 10px 10px 10px 0px; }

QLabel { color: #9898A8; }
#h2 { font-size: 11px; font-weight: bold; color: #707080; letter-spacing: 1px; text-transform: uppercase;}
#brandText { color: #5E6AD2; font-weight: bold; font-size: 12px; letter-spacing: 2px; }

/* Inputs & Combos */
QLineEdit, QComboBox { background-color: #1A1A1F; border: 1px solid #2A2A32; border-radius: 6px; padding: 8px 12px; color: #FFFFFF; font-weight: bold;}
QLineEdit:focus, QComboBox:focus { border: 1px solid #5E6AD2; background-color: #1E1E26;}
QComboBox::drop-down { border: none; width: 30px; }
QComboBox QAbstractItemView { background-color: #1A1A1F; color: #E8E8F0; selection-background-color: #5E6AD2; border: 1px solid #2A2A32; border-radius: 6px;}

/* Custom Radio Buttons */
QRadioButton { font-weight: bold; color: #E8E8F0; spacing: 8px; font-size: 14px;}
QRadioButton::indicator { width: 16px; height: 16px; border-radius: 9px; background-color: #1A1A1F; border: 2px solid #353540; }
QRadioButton::indicator:checked { background-color: #5E6AD2; border: 3px solid #1A1A1F; }

/* Fluid Sliders */
QSlider::groove:horizontal { height: 6px; background: #2A2A32; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #5E6AD2; border-radius: 3px; }
QSlider::handle:horizontal { background: #FFFFFF; width: 14px; margin: -4px 0; border-radius: 7px; }

/* Buttons */
QPushButton { background-color: #222228; border: 1px solid #353540; border-radius: 6px; color: #9898A8; padding: 6px 12px; font-weight: bold; }
QPushButton:hover { background-color: #2A2A32; color: #FFFFFF; border: 1px solid #5E6AD2; }
QPushButton:pressed { background-color: #1A1A1F; }
QPushButton:disabled { color: #5A5A6A; border: 1px solid #2A2A32; background-color: transparent;}

#btnPrimary { background-color: #5E6AD2; color: white; border: none; border-radius: 8px; font-size: 14px; padding: 14px;}
#btnPrimary:hover { background-color: #6B78E5; }
#btnPrimary:disabled { background-color: #1E2040; color: #5A5A6A; }

#btnCancel { background-color: transparent; color: #F25555; border: 1px solid #3D1515; border-radius: 8px;}
#btnCancel:hover { background-color: #3D1515; }

/* Radio/Pill Groups */
QPushButton[type="pill"] { background-color: #1E1E26; border: none; border-radius: 12px; color: #707080; font-weight: bold; padding: 8px 16px; }
QPushButton[type="pill"]:checked { background-color: #5E6AD2; color: white; }
QPushButton[type="pill"]:hover:!checked { background-color: #2A2A32; color: #FFFFFF; }

/* Tab System */
QTabWidget::pane { border: none; background: transparent;}
QTabWidget::tab-bar { alignment: center; }
QTabBar::tab { background-color: transparent; color: #5A5A6A; font-weight: bold; padding: 12px 20px; border-bottom: 2px solid transparent; margin-right: 4px;}
QTabBar::tab:selected { color: #5E6AD2; border-bottom: 2px solid #5E6AD2; }
QTabBar::tab:hover:!selected { color: #E8E8F0; }

/* Progress */
QProgressBar { background-color: #1A1A1F; border: none; border-radius: 4px; text-align: center; color: transparent; height: 8px; }
QProgressBar::chunk { background-color: #3DD68C; border-radius: 4px; }

/* Scrollbars */
QScrollBar:vertical { background: transparent; width: 6px; margin: 0px; }
QScrollBar::handle:vertical { background: #353540; border-radius: 3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
"""

PRESETS = [("30s", 30), ("60s", 60), ("2m", 120), ("Custom", 0)]
POSITIONS = ["Top Left", "Top Right", "Center", "Bottom Left", "Bottom Right", "Dynamic Scrolling"]

# ─────────────────────────────────────────────────────────────
#  Thread Signals & Models
# ─────────────────────────────────────────────────────────────
class WorkerSignals(QObject):
    progress = Signal(str, float, float, float)
    all_done = Signal(bool)
    status = Signal(str)
    estimates = Signal()
    item_updated = Signal(object)
    toast = Signal(str, str)

class QItem:
    def __init__(self, p):
        self.path = p; self.name = os.path.basename(p); self.info = None
        self.status = "queued"; self.progress = 0.0; self.clips = 0; self.error = ""; self.markers = []

# ─────────────────────────────────────────────────────────────
#  Interactive Components
# ─────────────────────────────────────────────────────────────
class DropZone(QLabel):
    clicked = Signal()
    def __init__(self):
        super().__init__("📂 Drag Media Anywhere\nor Click to Browse")
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(Qt.PointingHandCursor)
        self.unhighlight()
        self.setMinimumHeight(90)

    def highlight(self):
        self.setStyleSheet("background: #1E2040; border: 2px dashed #5E6AD2; border-radius: 12px; color: #5E6AD2; font-weight: bold; font-size: 14px;")

    def unhighlight(self):
        self.setStyleSheet("background: #1C1C21; border: 2px dashed #2A2A32; border-radius: 12px; color: #707080; font-weight: bold; font-size: 13px;")

    def mousePressEvent(self, event):
        self.clicked.emit()

class QueueItemWidget(QFrame):
    remove_clicked = Signal(object)
    def __init__(self, item: QItem):
        super().__init__()
        self.item = item
        self.setStyleSheet("background: #1C1C21; border: 1px solid #2A2A32; border-radius: 8px; margin-bottom: 6px;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        
        self.icon = QLabel()
        self.icon.setStyleSheet("font-weight: bold; font-size: 16px; border: none; background: transparent;")
        self.icon.setFixedWidth(24)
        layout.addWidget(self.icon)
        
        vbox = QVBoxLayout()
        vbox.setSpacing(2)
        name_lbl = QLabel(item.name)
        name_lbl.setStyleSheet("color: #FFFFFF; font-weight: bold; font-size: 12px; border: none; background: transparent;")
        
        self.sub_lbl = QLabel("Reading...")
        self.sub_lbl.setStyleSheet("color: #707080; font-size: 11px; border: none; background: transparent;")
        
        vbox.addWidget(name_lbl); vbox.addWidget(self.sub_lbl)
        layout.addLayout(vbox); layout.addStretch()
        
        self.btn_rm = QPushButton("×")
        self.btn_rm.setFixedSize(28, 28)
        self.btn_rm.setStyleSheet("QPushButton { background: transparent; color: #707080; font-size: 18px; border: none; } QPushButton:hover { color: #F25555; background: #2A1010; border-radius: 14px;}")
        self.btn_rm.clicked.connect(lambda: self.remove_clicked.emit(self.item))
        layout.addWidget(self.btn_rm)
        self.update_ui()

    def update_ui(self):
        ICONS = {"queued":"○", "probing":"◌", "ready":"○", "splitting":"●", "done":"✓", "error":"✕"}
        COLORS = {"queued":"#5A5A6A", "probing":"#F5A623", "ready":"#707080", "splitting":"#5E6AD2", "done":"#3DD68C", "error":"#F25555"}
        self.icon.setText(ICONS.get(self.item.status, "○"))
        self.icon.setStyleSheet(f"color: {COLORS.get(self.item.status, '#5A5A6A')}; font-weight: bold; font-size: 16px; border: none; background: transparent;")
        
        if self.item.info: sub = f"{fmt_dur(self.item.info['duration'])} • {self.item.info['height']}p • {fmt_size(self.item.info['size'])}"
        elif self.item.status == "probing": sub = "Reading..."
        elif self.item.status == "error": sub = self.item.error or "Error"
        else: sub = "Queued"
        self.sub_lbl.setText(sub)

# ─────────────────────────────────────────────────────────────
#  Application GUI
# ─────────────────────────────────────────────────────────────
class App(QMainWindow):
    def __init__(self):
        super().__init__()
        QApplication.setStyle('Fusion')
        
        # 🦅 EAGLE RC: Main Window Title Branding
        self.setWindowTitle("Video Splitter Pro — by EAGLE RC")
        self.setMinimumSize(450, 500)
        self.resize(950, 700)
        
        # 🦅 EAGLE RC: Dynamic App Window Logo Loading
        self.logo_path = None
        for ext in ["png", "ico"]:
            path = resource_path(f"eagle_logo.{ext}")
            if os.path.exists(path):
                self.logo_path = path
                break
        if self.logo_path:
            self.setWindowIcon(QIcon(self.logo_path))

        # ============================================================
        # NEW: Show login dialog before anything else
        # ============================================================
        self.show_login_and_verify()
        
        self.setAcceptDrops(True)
        self._is_compact = False
        
        if FFMPEG is None:
            QMessageBox.critical(self, "Critical Error", "FFmpeg was not found. Please ensure ffmpeg.exe is in the directory.")
        
        self.executor = ThreadPoolExecutor(max_workers=6)
        self.signals = WorkerSignals()
        # PATCH: cache_dir is now PID-specific...
        self.cache_dir = os.path.join(tempfile.gettempdir(), f"vsx_cache_{os.getpid()}")
        os.makedirs(self.cache_dir, exist_ok=True)
        
        self.queue = []
        self.queue_widgets = {} # For Smart Sync rendering
        self._splitting = False
        self._cancel_flag = False
        self._proc = None
        self.text_wm_color = "#FFFFFF"
        # PATCH: track whether an NVIDIA GPU was detected...
        self.gpu_available = False
        
        self.init_ui()
        self.setup_signals()
        
        self.gpu_timer = QTimer(self)
        self.gpu_timer.timeout.connect(self.poll_gpu)
        self.gpu_timer.start(3000)
        self.poll_gpu()

    def show_login_and_verify(self):
        """Show login dialog and verify HWID"""
        login = LoginDialog(self)
        if login.exec() != QDialog.Accepted:
            # User cancelled or failed login - exit app
            print("Login failed or cancelled - exiting")
            sys.exit(0)
        
        # User is logged in, continue with app initialization
        print("Login successful - starting application")

    def closeEvent(self, event):
        self.executor.shutdown(wait=False)
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        event.accept()

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.accept()
            self.drop_zone.highlight()
        else: event.ignore()

    def dragLeaveEvent(self, event):
        self.drop_zone.unhighlight()

    def dropEvent(self, event: QDropEvent):
        # PATCH: previously this ignored self._splitting entirely, so files
        # could be dropped into the queue mid-export even though the
        # click-to-browse path was disabled. Now consistent with that lock.
        if self._splitting:
            self.drop_zone.unhighlight()
            return
        self.drop_zone.unhighlight()
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths: self.add_files(paths)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        is_compact = self.width() < 850
        
        if is_compact != self._is_compact:
            self._is_compact = is_compact
            if is_compact:
                self.main_splitter.setOrientation(Qt.Vertical)
                self.left_panel.setStyleSheet("background-color: #111114; border-radius: 8px; margin: 10px 10px 0px 10px;")
                self.right_panel.setStyleSheet("background-color: #17171B; border-radius: 8px; margin: 10px;")
            else:
                self.main_splitter.setOrientation(Qt.Horizontal)
                self.main_splitter.setSizes([int(self.width()*0.45), int(self.width()*0.55)])
                self.left_panel.setStyleSheet("background-color: #111114; border-radius: 8px; margin: 10px;")
                self.right_panel.setStyleSheet("background-color: #17171B; border-radius: 8px; margin: 10px 10px 10px 0px;")

    def init_ui(self):
        self.setStyleSheet(STYLESHEET)
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        
        self.main_splitter = QSplitter(Qt.Horizontal)
        self.main_splitter.setOpaqueResize(True)
        self.main_splitter.setChildrenCollapsible(False)
        
        # ─── LEFT PANEL ───
        self.left_panel = QWidget()
        self.left_panel.setObjectName("leftPanel")
        self.left_panel.setMinimumSize(300, 200)
        lp_layout = QVBoxLayout(self.left_panel)
        lp_layout.setContentsMargins(20, 20, 20, 20)
        lp_layout.setSpacing(16)
        
        header_layout = QHBoxLayout()
        header_layout.addWidget(QLabel("MEDIA QUEUE", objectName="h2"))
        header_layout.addStretch()
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self.clear_queue)
        header_layout.addWidget(self.btn_clear)
        lp_layout.addLayout(header_layout)
        
        self.drop_zone = DropZone()
        self.drop_zone.clicked.connect(self.browse_files)
        lp_layout.addWidget(self.drop_zone)
        
        self.q_scroll = QScrollArea()
        self.q_scroll.setWidgetResizable(True)
        self.q_scroll.setFrameShape(QFrame.NoFrame)
        self.q_scroll.setStyleSheet("background: transparent;")
        
        self.q_container = QWidget()
        self.q_container.setStyleSheet("background: transparent;")
        self.q_layout = QVBoxLayout(self.q_container)
        self.q_layout.setContentsMargins(0,0,0,0)
        self.q_layout.setSpacing(4)
        
        self.q_spacer = QSpacerItem(20, 40, QSizePolicy.Minimum, QSizePolicy.Expanding)
        self.q_layout.addItem(self.q_spacer)
        self.q_scroll.setWidget(self.q_container)
        lp_layout.addWidget(self.q_scroll)
        
        # ─── RIGHT PANEL ───
        self.right_panel = QWidget()
        self.right_panel.setObjectName("rightPanel")
        self.right_panel.setMinimumSize(350, 300)
        rp_layout = QVBoxLayout(self.right_panel)
        rp_layout.setContentsMargins(0, 0, 0, 0)
        rp_layout.setSpacing(0)
        
        # 🦅 EAGLE RC: Workspace Branding Signature (Horizontal Layout Fix)
        brand_head_lay = QHBoxLayout()
        brand_head_lay.setContentsMargins(20, 16, 20, 0)
        brand_head_lay.addStretch() # Pushes branding to the right side
        
        brand_content_lay = QHBoxLayout()
        brand_content_lay.setSpacing(8) # Space between Logo and Text
        
        # Inject the logo directly to the LEFT of the text
        if self.logo_path:
            logo_img = QLabel()
            pixmap = QPixmap(self.logo_path)
            # 24px height makes it sit perfectly inline with standard font sizes
            scaled_pixmap = pixmap.scaledToHeight(24, Qt.SmoothTransformation)
            logo_img.setPixmap(scaled_pixmap)
            logo_img.setAlignment(Qt.AlignVCenter)
            brand_content_lay.addWidget(logo_img)
            
        brand_lbl = QLabel("EAGLE RC EDITION")
        brand_lbl.setObjectName("brandText")
        brand_lbl.setAlignment(Qt.AlignVCenter)
        brand_content_lay.addWidget(brand_lbl)
        
        brand_head_lay.addLayout(brand_content_lay)
        rp_layout.addLayout(brand_head_lay)
        
        self.tabs = QTabWidget()
        rp_layout.addWidget(self.tabs, 1)
        
        self.build_split_tab()
        self.build_wm_tab()
        
        # Export Actions Panel
        action_area = QWidget()
        action_area.setObjectName("actionArea")
        act_layout = QVBoxLayout(action_area)
        act_layout.setContentsMargins(24, 16, 24, 24)
        act_layout.setSpacing(14)
        
        out_layout = QHBoxLayout()
        self.out_dir_in = QLineEdit()
        self.out_dir_in.setPlaceholderText("Select Output Folder...")
        btn_browse = QPushButton("Browse")
        btn_browse.clicked.connect(self.browse_out)
        out_layout.addWidget(self.out_dir_in, 1)
        out_layout.addWidget(btn_browse, 0)
        
        det_layout = QHBoxLayout()
        self.tgl_turbo = ToggleSwitch(bg_color="#5E6AD2")
        self.tgl_turbo.toggled.connect(self.refresh_estimates)
        det_layout.addWidget(self.tgl_turbo)
        
        lbl_turb = QLabel(" NVIDIA Turbo (NVENC)")
        lbl_turb.setStyleSheet("font-weight: bold;")
        det_layout.addWidget(lbl_turb)
        det_layout.addStretch()
        
        self.lbl_est = QLabel("ETA: --:--")
        self.lbl_est.setStyleSheet("color: #3DD68C; font-weight: bold;")
        det_layout.addWidget(self.lbl_est)
        
        btn_layout = QHBoxLayout()
        self.btn_cancel = QPushButton("Stop")
        self.btn_cancel.setObjectName("btnCancel")
        self.btn_cancel.setFixedSize(60, 46)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_export)
        
        self.btn_export = QPushButton("Export Media")
        self.btn_export.setObjectName("btnPrimary")
        self.btn_export.clicked.connect(self.start_export)
        
        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addWidget(self.btn_export, 1)
        
        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100); self.prog_bar.setValue(0); self.prog_bar.setTextVisible(False)
        self.prog_lbl = QLabel("Ready to export.")
        self.prog_lbl.setAlignment(Qt.AlignCenter)
        self.prog_lbl.setStyleSheet("font-size: 11px; color: #5A5A6A;")
        
        act_layout.addWidget(QLabel("OUTPUT DIRECTORY", objectName="h2"))
        act_layout.addLayout(out_layout)
        act_layout.addLayout(det_layout)
        act_layout.addSpacing(6)
        act_layout.addLayout(btn_layout)
        act_layout.addWidget(self.prog_bar)
        act_layout.addWidget(self.prog_lbl)
        
        rp_layout.addWidget(action_area, 0)
        
        self.main_splitter.addWidget(self.left_panel)
        self.main_splitter.addWidget(self.right_panel)
        self.main_splitter.setSizes([420, 680])
        main_layout.addWidget(self.main_splitter)

    def build_split_tab(self):
        tab = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(24)
        
        layout.addWidget(QLabel("SEGMENT DURATION", objectName="h2"))
        self.dur_group = QButtonGroup(self)
        dur_layout = QHBoxLayout()
        for i, (name, val) in enumerate(PRESETS):
            btn = QPushButton(name); btn.setProperty("type", "pill"); btn.setCheckable(True)
            self.dur_group.addButton(btn, i); dur_layout.addWidget(btn)
        self.dur_group.button(1).setChecked(True)
        self.dur_group.idToggled.connect(self.on_preset_change)
        layout.addLayout(dur_layout)
        
        self.cust_dur_in = QLineEdit("60")
        self.cust_dur_in.setPlaceholderText("Seconds (e.g. 45)")
        self.cust_dur_in.textChanged.connect(self.refresh_estimates)
        self.cust_dur_in.hide()
        layout.addWidget(self.cust_dur_in)
        
        layout.addWidget(QLabel("OUTPUT NAMING FORMAT", objectName="h2"))
        self.pattern_in = QLineEdit("{base} - Part {n}")
        layout.addWidget(self.pattern_in)
        
        layout.addWidget(QLabel("SMART CUTS", objectName="h2"))
        btn_scene = QPushButton("Auto-Detect Scenes (Beta)")
        btn_scene.setStyleSheet("padding: 10px; border-radius: 8px;")
        btn_scene.clicked.connect(self.detect_scenes)
        layout.addWidget(btn_scene)
        
        layout.addStretch()
        scroll.setWidget(content)
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(0,0,0,0)
        tab_layout.addWidget(scroll)
        self.tabs.addTab(tab, "✂ Split Settings")

    def build_wm_tab(self):
        tab = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(20)
        
        # ── Toggle Header ──
        head_lay = QHBoxLayout()
        self.tgl_wm = ToggleSwitch(bg_color="#3DD68C")
        self.tgl_wm.toggled.connect(self.on_wm_toggle)
        head_lay.addWidget(self.tgl_wm)
        
        lbl_en = QLabel(" Enable Watermark Overlay")
        lbl_en.setStyleSheet("font-size: 14px; font-weight: bold; color: #E8E8F0;")
        head_lay.addWidget(lbl_en)
        head_lay.addStretch()
        layout.addLayout(head_lay)
        
        # ── Main Wrapper ──
        self.wm_widget = QWidget()
        wm_layout = QVBoxLayout(self.wm_widget)
        wm_layout.setContentsMargins(0,0,0,0)
        wm_layout.setSpacing(24)
        
        # ── Type Selector ──
        wm_layout.addWidget(QLabel("WATERMARK TYPE", objectName="h2"))
        self.wm_type_box = QComboBox()
        self.wm_type_box.addItems(["Image File (PNG/JPG)", "Custom Text Rendering"])
        self.wm_type_box.currentIndexChanged.connect(self.on_wm_type_change_dropdown)
        wm_layout.addWidget(self.wm_type_box)
        
        # ── Image Area ──
        self.img_widget = QWidget()
        img_lay = QVBoxLayout(self.img_widget)
        img_lay.setContentsMargins(0,0,0,0)
        img_lay.addWidget(QLabel("IMAGE ASSET", objectName="h2"))
        row_img = QHBoxLayout()
        self.wm_path_in = QLineEdit(); self.wm_path_in.setReadOnly(True); self.wm_path_in.setPlaceholderText("Select PNG/JPG...")
        btn_browse = QPushButton("Browse"); btn_browse.clicked.connect(self.browse_wm)
        row_img.addWidget(self.wm_path_in, 1); row_img.addWidget(btn_browse, 0)
        img_lay.addLayout(row_img)
        wm_layout.addWidget(self.img_widget)
        
        # ── Text Area ──
        self.txt_widget = QWidget()
        txt_lay = QVBoxLayout(self.txt_widget)
        txt_lay.setContentsMargins(0,0,0,0)
        txt_lay.addWidget(QLabel("TEXT CONTENT & STYLING", objectName="h2"))
        
        self.wm_text_in = QLineEdit()
        self.wm_text_in.setPlaceholderText("Enter your watermark text...")
        # PATCH: cap length. create_text_watermark() now renders at 400pt
        # (see earlier patch) for sharpness at large watermark sizes; without
        # a cap, a very long string would generate a pathologically huge
        # source pixmap (tens of thousands of px wide) for no visual benefit.
        self.wm_text_in.setMaxLength(60)
        self.wm_text_in.textChanged.connect(self.refresh_estimates)
        txt_lay.addWidget(self.wm_text_in)
        
        row_txt = QHBoxLayout()
        self.font_box = QFontComboBox()
        self.font_box.setStyleSheet("QComboBox { background-color: #1A1A1F; border: 1px solid #2A2A32; border-radius: 6px; padding: 6px; color: #FFFFFF; }")
        
        self.btn_color = QPushButton()
        self.btn_color.setFixedSize(30, 30)
        self.btn_color.setStyleSheet("background-color: #FFFFFF; border-radius: 15px; border: 2px solid #353540;")
        self.btn_color.clicked.connect(self.pick_color)
        
        row_txt.addWidget(self.font_box, 1); row_txt.addWidget(self.btn_color, 0)
        txt_lay.addLayout(row_txt)
        
        self.txt_widget.hide()
        wm_layout.addWidget(self.txt_widget)
        
        wm_layout.addWidget(QLabel("PLACEMENT", objectName="h2"))
        self.pos_box = QComboBox()
        self.pos_box.addItems(POSITIONS)
        self.pos_box.setCurrentIndex(4) # Default Bottom Right
        wm_layout.addWidget(self.pos_box)
        
        # ── Sliders ──
        sliders_lay = QGridLayout()
        sliders_lay.setSpacing(16)
        
        sliders_lay.addWidget(QLabel("Size Scale", objectName="h2"), 0, 0)
        self.lbl_sz_val = QLabel("15%"); self.lbl_sz_val.setAlignment(Qt.AlignRight)
        sliders_lay.addWidget(self.lbl_sz_val, 0, 1)
        self.sl_size = QSlider(Qt.Horizontal)
        self.sl_size.setRange(5, 50); self.sl_size.setValue(15)
        self.sl_size.valueChanged.connect(lambda v: (self.lbl_sz_val.setText(f"{v}%"), self.refresh_estimates()))
        sliders_lay.addWidget(self.sl_size, 1, 0, 1, 2)
        
        sliders_lay.addWidget(QLabel("Opacity", objectName="h2"), 2, 0)
        self.lbl_op_val = QLabel("100%"); self.lbl_op_val.setAlignment(Qt.AlignRight)
        sliders_lay.addWidget(self.lbl_op_val, 2, 1)
        self.sl_op = QSlider(Qt.Horizontal)
        self.sl_op.setRange(10, 100); self.sl_op.setValue(100)
        self.sl_op.valueChanged.connect(lambda v: self.lbl_op_val.setText(f"{v}%"))
        sliders_lay.addWidget(self.sl_op, 3, 0, 1, 2)
        
        sliders_lay.addWidget(QLabel("Edge Padding", objectName="h2"), 4, 0)
        self.lbl_pad_val = QLabel("20px"); self.lbl_pad_val.setAlignment(Qt.AlignRight)
        sliders_lay.addWidget(self.lbl_pad_val, 4, 1)
        self.sl_pad = QSlider(Qt.Horizontal)
        self.sl_pad.setRange(0, 100); self.sl_pad.setValue(20)
        self.sl_pad.valueChanged.connect(lambda v: self.lbl_pad_val.setText(f"{v}px"))
        sliders_lay.addWidget(self.sl_pad, 5, 0, 1, 2)
        
        wm_layout.addLayout(sliders_lay)
        
        self.wm_widget.setVisible(False)
        layout.addWidget(self.wm_widget)
        layout.addStretch()
        
        scroll.setWidget(content)
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(0,0,0,0)
        tab_layout.addWidget(scroll)
        self.tabs.addTab(tab, "© Watermark")

    # ─────────────────────────────────────────────────────────
    #  Signals & Callbacks
    # ─────────────────────────────────────────────────────────
    def setup_signals(self):
        self.signals.item_updated.connect(self.update_item_ui)
        self.signals.progress.connect(self.update_progress)
        self.signals.all_done.connect(self.export_done)
        self.signals.status.connect(self.prog_lbl.setText)
        self.signals.estimates.connect(self.refresh_estimates)
        self.signals.toast.connect(self.show_toast_native)

    def poll_gpu(self):
        def task():
            try:
                # PATCH: explicit timeout. Without one, a hung nvidia-smi call
                # (misconfigured driver, etc.) would block this thread forever;
                # since a new poll fires every 3s regardless, stuck tasks could
                # pile up and starve the 6-worker pool needed for probing/export.
                r = subprocess.check_output(["nvidia-smi","--query-gpu=gpu_name,utilization.gpu,memory.used","--format=csv,noheader,nounits"], timeout=5, **NO_WIN).decode().split(",")
                msg = f"⚡ {r[0].replace('NVIDIA','').strip()[:14]} {r[1].strip()}% VRAM {r[2].strip()}MB"
                gpu_ok = True
            except:
                msg = ""
                gpu_ok = False
            QMetaObject.invokeMethod(self, "set_gpu_text", Qt.QueuedConnection,
                                      Q_ARG(str, msg), Q_ARG(bool, gpu_ok))
        self.executor.submit(task)
        
    @Slot(str, bool)
    def set_gpu_text(self, msg, gpu_ok):
        # PATCH: track GPU availability for the Turbo pre-flight warning,
        # and strip the trailing space that appeared in the title when
        # msg was empty (no GPU / nvidia-smi missing).
        self.gpu_available = gpu_ok
        title = f"Video Splitter Pro — by EAGLE RC {msg}".rstrip()
        self.setWindowTitle(title)

    @Slot(str, str)
    def show_toast_native(self, msg, icon):
        QMessageBox.information(self, "Notification", f"{icon} {msg}")

    def on_preset_change(self, id, checked):
        if not checked: return
        if PRESETS[id][1] == 0: self.cust_dur_in.show()
        else: self.cust_dur_in.hide(); self.cust_dur_in.setText(str(PRESETS[id][1]))
        self.refresh_estimates()

    def on_wm_toggle(self, checked):
        self.wm_widget.setVisible(checked)
        self.refresh_estimates()

    def on_wm_type_change_dropdown(self, index):
        if index == 0:
            self.img_widget.show(); self.txt_widget.hide()
        else:
            self.img_widget.hide(); self.txt_widget.show()
        self.refresh_estimates()

    def pick_color(self):
        color = QColorDialog.getColor(QColor(self.text_wm_color), self, "Select Text Color")
        if color.isValid():
            self.text_wm_color = color.name()
            self.btn_color.setStyleSheet(f"background-color: {self.text_wm_color}; border-radius: 15px; border: 2px solid #353540;")

    def browse_out(self):
        p = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if p: self.out_dir_in.setText(p)

    def browse_wm(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select Watermark Image", "", "Images (*.png *.jpg *.jpeg)")
        if p: self.wm_path_in.setText(p); self.refresh_estimates()

    def browse_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Select Videos", "", "Videos (*.mp4 *.mkv *.mov *.avi *.webm *.ts)")
        if paths: self.add_files(paths)

    # ─────────────────────────────────────────────────────────
    #  Queue Logic
    # ─────────────────────────────────────────────────────────
    def add_files(self, paths):
        added = False
        for p in paths:
            if not any(q.path == p for q in self.queue):
                qi = QItem(p); self.queue.append(qi)
                added = True
        if added: self.render_queue()

    def clear_queue(self):
        if self._splitting: return
        self.queue.clear()
        self.render_queue()

    def remove_item(self, qi):
        if self._splitting: return
        if qi in self.queue: self.queue.remove(qi)
        self.render_queue()

    def render_queue(self):
        """Smart Sync Layout Engine: Minimizes updates and stabilizes pointers."""
        for qi in list(self.queue_widgets.keys()):
            if qi not in self.queue:
                w = self.queue_widgets.pop(qi)
                self.q_layout.removeWidget(w)
                w.deleteLater()
                
        for qi in self.queue:
            if qi not in self.queue_widgets:
                w = QueueItemWidget(qi)
                w.remove_clicked.connect(self.remove_item)
                self.queue_widgets[qi] = w
                self.q_layout.insertWidget(self.q_layout.count() - 1, w)
                self.executor.submit(self.bg_probe, qi)
                
        self.refresh_estimates()

    def bg_probe(self, qi):
        info = probe_video(qi.path)
        if info: qi.info = info; qi.status = "ready"
        else: qi.status = "error"; qi.error = "Unreadable"
        self.signals.item_updated.emit(qi)

    @Slot(object)
    def update_item_ui(self, qi):
        if qi in self.queue_widgets:
            self.queue_widgets[qi].update_ui()
        self.refresh_estimates()

    def get_sec(self):
        try: return max(1, int(self.cust_dur_in.text()))
        except: return 60

    def refresh_estimates(self):
        # PATCH: defensive guard. Several signal connections in build_split_tab()/
        # build_wm_tab() intentionally fire AFTER their initial setChecked/addItems
        # calls to avoid triggering this during construction (before btn_export /
        # lbl_est / tgl_turbo exist). That ordering is fragile — a natural future
        # refactor (connect-then-set) would crash with AttributeError. This guard
        # makes the whole class of bug impossible regardless of construction order.
        if not hasattr(self, 'btn_export') or not hasattr(self, 'lbl_est') or not hasattr(self, 'tgl_turbo'):
            return

        valid = [q for q in self.queue if q.status in ("ready", "done")]
        if not valid:
            self.lbl_est.setText("ETA: --:--")
            self.btn_export.setText("Export Media")
            return

        total_clips = 0; total_dur = 0.0
        sec = self.get_sec()

        for q in valid:
            dur = q.info.get("duration", 0) if q.info else 0
            total_dur += dur
            if q.markers: total_clips += len(q.markers) + 1
            elif sec > 0: total_clips += math.ceil(dur / sec)

        has_img = (self.wm_type_box.currentIndex() == 0) and os.path.isfile(self.wm_path_in.text())
        has_txt = (self.wm_type_box.currentIndex() == 1) and self.wm_text_in.text().strip() != ""
        will_encode = (self.tgl_wm.isChecked() and (has_img or has_txt)) or self.tgl_turbo.isChecked()
        
        if will_encode: speed = 3.5 if self.tgl_turbo.isChecked() else 1.2
        else: speed = 25.0

        eta = total_dur / speed
        self.lbl_est.setText(f"ETA: {fmt_dur(eta)}")
        self.btn_export.setText(f"Export ({total_clips})")

    def detect_scenes(self):
        valid = [q for q in self.queue if q.status in ("ready", "done")]
        if not valid: return
        self.signals.status.emit("Scanning scenes in background...")
        def task():
            total = 0
            for qi in valid:
                pts = auto_scene_detect(qi.path)
                if pts: qi.markers = pts; total += len(pts)
            self.signals.estimates.emit()
            self.signals.status.emit(f"Scene detection complete. Found {total} cut points.")
        self.executor.submit(task)

    # ─────────────────────────────────────────────────────────
    #  Export Engine (Thread-Safe Config)
    # ─────────────────────────────────────────────────────────
    def start_export(self):
        # PATCH: re-entrancy guard. Previously this method never disabled
        # btn_export (only changed its text/style), so a user double-clicking
        # Export — or clicking again while a job was mid-run — would submit
        # a SECOND worker thread processing the same queue concurrently.
        # Both workers derive their temp-file prefix from hash(qi.path), so
        # two concurrent jobs on the same item write to the exact same temp
        # files simultaneously: a real filesystem race that can corrupt
        # output or crash ffmpeg. Guarding here + disabling btn_export below
        # makes this impossible.
        if self._splitting:
            return

        if FFMPEG is None:
            QMessageBox.critical(self, "Error", "FFmpeg is required to export videos.")
            return
            
        out = self.out_dir_in.text().strip()
        if out and not os.path.exists(out):
            try: os.makedirs(out, exist_ok=True)
            except: pass
            
        if not out or not os.path.isdir(out):
            QMessageBox.critical(self, "Error", "Please provide a valid Output Folder.")
            return
            
        ready = [q for q in self.queue if q.status in ("ready","done","error")]
        if not ready: return

        # PATCH: pre-flight NVENC availability check. Previously, enabling
        # Turbo on a machine without an NVIDIA GPU would just silently fail
        # deep inside ffmpeg with a cryptic encoder-not-found error. Now we
        # warn up front (using the existing nvidia-smi poll result) and let
        # the user decide whether to proceed or switch Turbo off first.
        if self.tgl_turbo.isChecked() and not self.gpu_available:
            reply = QMessageBox.question(
                self, "GPU Not Detected",
                "No NVIDIA GPU was detected for Turbo Encode (NVENC).\n\n"
                "Exporting may fail if hardware encoding isn't available "
                "on this machine.\n\nContinue anyway?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if reply == QMessageBox.No:
                return
        
        use_wm = self.tgl_wm.isChecked()
        if use_wm:
            if self.wm_type_box.currentIndex() == 0 and not os.path.isfile(self.wm_path_in.text()):
                QMessageBox.warning(self, "Warning", "Image Watermark selected but no valid image found. Disabling watermark for export.")
                use_wm = False
            elif self.wm_type_box.currentIndex() == 1 and not self.wm_text_in.text().strip():
                QMessageBox.warning(self, "Warning", "Text Watermark selected but input is empty. Disabling watermark for export.")
                use_wm = False

        wm_path = None
        if use_wm:
            if self.wm_type_box.currentIndex() == 1:
                wm_path = create_text_watermark(
                    self.wm_text_in.text().strip(), 
                    self.font_box.currentFont().family(), 
                    self.text_wm_color,
                    self.cache_dir
                )
            else:
                wm_path = self.wm_path_in.text()

        config = {
            "out_dir": out,
            "use_wm": use_wm,
            "wm_path": wm_path,
            "turbo": self.tgl_turbo.isChecked(),
            "wm_pos": self.pos_box.currentIndex(),
            "wm_size": self.sl_size.value() / 100.0,
            "wm_opacity": self.sl_op.value() / 100.0,
            "wm_pad": self.sl_pad.value(),
            "segment_sec": self.get_sec(),
            "naming_pattern": self.pattern_in.text().strip() or "{base} - Part {n}"
        }

        self._splitting = True; self._cancel_flag = False
        self.drop_zone.setEnabled(False)
        self.btn_clear.setEnabled(False)
        self.btn_export.setEnabled(False)   # PATCH: prevents re-entrant double-submit
        
        self.btn_export.setText("Exporting...")
        self.btn_export.setStyleSheet("background-color: #3DD68C; color: #0A0A0C;")
        self.btn_cancel.setEnabled(True)
        self.prog_bar.setValue(0)
        
        self.executor.submit(self.worker, ready, config)

    def cancel_export(self):
        self._cancel_flag = True
        if self._proc:
            try: self._proc.kill() 
            except: pass

    def worker(self, items, config):
        # PATCH: this whole method now runs inside try/finally, and each
        # item's _split_one() call is individually wrapped in try/except.
        #
        # Previously, ANY unexpected exception here (permission denied on
        # the output folder, disk full, an unforeseen ffmpeg stderr format,
        # etc.) would silently kill this thread. Since executor.submit()'s
        # return value is never checked, the exception vanished entirely —
        # self.signals.all_done.emit(...) at the end would never fire,
        # leaving self._splitting=True forever: Export button disabled,
        # UI frozen on "Exporting..." with zero feedback, permanently,
        # until the user force-quit the app. That's the worst possible
        # failure mode for a batch job. Now:
        #   - one file's crash is caught, marked as an error, and the
        #     batch continues to the next file instead of dying silently
        #   - all_done ALWAYS fires via finally, so the UI can never
        #     get stuck in the exporting state no matter what goes wrong
        try:
            for idx, qi in enumerate(items):
                if self._cancel_flag: break
                qi.status = "splitting"; qi.progress = 0; self.signals.item_updated.emit(qi)
                try:
                    ok = self._split_one(qi, config, idx)
                except Exception as e:
                    ok = False
                    qi.error = f"Unexpected error: {e}"
                qi.status = ("done" if ok else "skipped" if self._cancel_flag else "error")
                self.signals.item_updated.emit(qi)
        finally:
            self.signals.all_done.emit(self._cancel_flag)

    def _split_one(self, qi, config, idx=0):
        total = qi.info["duration"] if (qi.info and "duration" in qi.info) else 0.0
        base = os.path.splitext(qi.name)[0]
        # PATCH: index added alongside the hash for guaranteed-unique temp
        # file prefixes. hash(qi.path) collisions between two different
        # paths in the same batch are astronomically unlikely at realistic
        # batch sizes, but the index makes it impossible rather than merely
        # improbable, at zero cost.
        prefix = f"__v{idx}_{abs(hash(qi.path))}"
        tmp_pat = os.path.join(config["out_dir"], f"{prefix}_%04d.mp4")
        
        cmd = [FFMPEG, "-y", "-i", qi.path]
        
        if config["use_wm"] and config["wm_path"]: cmd.extend(["-i", config["wm_path"]])
            
        if config["turbo"]: cmd.extend(["-c:v", "h264_nvenc", "-pix_fmt", "yuv420p", "-preset", "p4", "-b:v", "5M", "-c:a", "aac"])
        elif config["use_wm"]: cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-preset", "fast", "-c:a", "aac"])
        else: cmd.extend(["-c", "copy"])

        if config["use_wm"] and config["wm_path"]:
            pos_idx = config["wm_pos"]
            vw = qi.info['width'] if (qi.info and 'width' in qi.info and qi.info['width']) else 1920
            
            target_w = int(vw * config["wm_size"])
            target_w = max(10, (target_w // 2) * 2) 
            pad = config["wm_pad"]
            
            if pos_idx == 0:   offset = f"x={pad}:y={pad}"
            elif pos_idx == 1: offset = f"x=W-w-{pad}:y={pad}"
            elif pos_idx == 2: offset = f"x=(W-w)/2:y=(H-h)/2"
            elif pos_idx == 3: offset = f"x={pad}:y=H-h-{pad}"
            elif pos_idx == 4: offset = f"x=W-w-{pad}:y=H-h-{pad}"
            else:              offset = f"x='W-mod(t*150,W+w)':y='H-h-{pad}'"
            
            # PATCH: explicit eval=frame guarantees the Dynamic Scrolling
            # expression (which depends on 't') is re-evaluated every frame
            # on every ffmpeg build. Modern ffmpeg defaults to this already,
            # but older builds default to 'init' (evaluated once), which
            # would silently freeze the watermark in place instead of
            # scrolling. Harmless no-op for the static position branches.
            filters = [
                f"[1:v]scale={target_w}:-2[wm_sz]",
                f"[wm_sz]format=rgba,colorchannelmixer=aa={config['wm_opacity']}[wm_op]",
                f"[0:v][wm_op]overlay={offset}:eval=frame[outv]"
            ]
            cmd.extend(["-filter_complex", ";".join(filters), "-map", "[outv]", "-map", "0:a?"])

        if qi.markers: cmd.extend(["-f", "segment", "-segment_times", ",".join(str(m) for m in qi.markers)])
        else: cmd.extend(["-f", "segment", "-segment_time", str(config["segment_sec"])])
            
        cmd.extend(["-reset_timestamps", "1"])
        if not config["use_wm"]: cmd.extend(["-map_metadata", "0"])
        cmd.append(tmp_pat)

        t0 = time.time()
        try: self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, bufsize=1, **NO_WIN)
        except Exception as e: 
            print(f"FFmpeg fail: {e}")
            return False
        
        tp = re.compile(r"time=(-?)(\d+):(\d+):(\d+(?:\.\d+)?)")
        
        for line in self._proc.stderr:
            if self._cancel_flag: self._proc.kill(); break
            m = tp.search(line)
            if m and m.group(1) != "-":
                try:
                    ps = (int(m.group(2))*3600 + int(m.group(3))*60 + float(m.group(4)))
                    if total > 0: pf = min(100.0, (ps/total)*100)
                    else: pf = 0.0
                    
                    qi.progress = pf
                    el = time.time()-t0; spd = ps/el if el>0 else 0; rem = (total-ps)/spd if spd>0 else 0
                    self.signals.progress.emit(qi.path, pf, spd, rem)
                except: pass
                
        self._proc.wait()
        
        if self._cancel_flag or self._proc.returncode != 0:
            for f in os.listdir(config["out_dir"]):
                if f.startswith(prefix):
                    try: os.remove(os.path.join(config["out_dir"],f))
                    except: pass
            return False
            
        created = sorted(f for f in os.listdir(config["out_dir"]) if f.startswith(prefix))
        
        pat = config["naming_pattern"]
        if pat.lower().endswith(".mp4"): pat = pat[:-4]
        if "{n}" not in pat: pat += " - Part {n}"
        
        for i, fname in enumerate(created):
            src = os.path.join(config["out_dir"], fname)
            new_name = pat.replace("{base}", base).replace("{n}", f"{i+1:02d}") + ".mp4"
            try: os.replace(src, os.path.join(config["out_dir"], new_name))
            except: pass
            
        qi.clips = len(created); return True

    @Slot(str, float, float, float)
    def update_progress(self, path, pf, spd, rem):
        qi = next((q for q in self.queue if q.path == path), None)
        if not qi: return
        self.prog_bar.setValue(int(pf))
        self.prog_lbl.setText(f"{qi.name} — {pf:.1f}%  |  {spd:.1f}x speed  |  ETA: {fmt_dur(rem)}")

    @Slot(bool)
    def export_done(self, canceled):
        self._splitting = False
        self.btn_export.setStyleSheet("") 
        self.btn_export.setEnabled(True)   # PATCH: pair with the disable() in start_export
        self.btn_cancel.setEnabled(False)
        self.drop_zone.setEnabled(True)
        self.btn_clear.setEnabled(True)
        self.refresh_estimates()
        
        if canceled:
            self.prog_bar.setValue(0); self.prog_lbl.setText("Export Cancelled.")
        else:
            self.prog_bar.setValue(100)
            clips = sum(q.clips for q in self.queue); errs = sum(1 for q in self.queue if q.status=="error")
            self.prog_lbl.setText(f"Done! {clips} clips saved." + (f" ({errs} errors)" if errs else ""))
            self.signals.toast.emit("Export Complete! ✓", "✅")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(app.exec())

# ─────────────────────────────────────────────────────────────
#  Review changelog (patches applied vs. the submitted version)
# ─────────────────────────────────────────────────────────────
# 1. [Critical] start_export() re-entrancy: added `if self._splitting: return`
#    guard + `self.btn_export.setEnabled(False)` / re-enabled in export_done().
#    Previously a double-click could run two concurrent workers on the same
#    queue, racing on identical temp-file prefixes.
# 2. [Bug] dropEvent() now respects self._splitting, matching the disabled
#    state of the click-to-browse path during export.
# 3. [Quality] create_text_watermark() base render size 100pt -> 400pt with
#    proportional padding, so large watermark-size percentages on high-res
#    video downscale instead of upscale (fixes blurry text watermarks).
# 4. [Compatibility] overlay filter now explicit `:eval=frame`, guaranteeing
#    the Dynamic Scrolling watermark animates on all ffmpeg builds, not just
#    ones where 'frame' happens to be the default.
# 5. [Robustness] refresh_estimates() has a defensive hasattr guard so a
#    future reordering of widget-construction/signal-connection code can't
#    reintroduce an AttributeError crash at startup.
# 6. [UX] Turbo (NVENC) export now checks the existing GPU-poll result and
#    warns before proceeding if no NVIDIA GPU was detected, instead of
#    failing silently deep inside ffmpeg.
#
# ── Second pass ──────────────────────────────────────────────────────────
# 7. [Critical] worker() previously had no exception handling at all, and
#    since it's fire-and-forget via executor.submit(), ANY unexpected error
#    mid-export (permission denied, disk full, unforeseen ffmpeg output,
#    etc.) would silently kill the thread. all_done never fired, so
#    self._splitting stayed True forever — Export button permanently
#    disabled, UI frozen on "Exporting..." with zero feedback, until the
#    app was force-quit. Now wrapped in try/finally (all_done always fires)
#    with per-item try/except (one bad file no longer kills the batch).
# 8. [Bug] cache_dir was a fixed shared path across ALL instances of the
#    app; two instances running at once would collide on the same
#    watermark PNG filename, and closeEvent() on either one would rmtree
#    the shared folder out from under the other mid-export. Now PID-scoped.
# 9. [Robustness] nvidia-smi poll had no timeout (probe_video already had
#    one) — a hung call could accumulate stuck tasks every 3s and starve
#    the 6-worker pool. Added timeout=5.
# 10. [Quality] wm_text_in.setMaxLength(60) added — guards against a
#     pathologically huge pixmap now that watermark text renders at 400pt.
# 11. [Hardening] temp file prefix now includes a loop index alongside the
#     path hash, making cross-file collisions impossible rather than just
#     extremely unlikely.
# Everything else — layout, styling, queue engine, filter-graph construction,
# signal/slot wiring — was already correct and is preserved unchanged.
