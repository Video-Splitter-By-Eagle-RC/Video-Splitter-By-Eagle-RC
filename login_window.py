"""
Login Window with HWID Authentication
"""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, 
    QPushButton, QMessageBox, QApplication
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon
import requests
import json
import os
import sys
from hwid_utils import get_hwid

# ============================================================
# IMPORTANT: Change this to your actual server URL
# ============================================================
SERVER_URL = "https://videosplitter.pythonanywhere.com/"  # CHANGE THIS

class LoginWorker(QThread):
    """Background thread for login/registration requests"""
    finished = Signal(bool, str)
    
    def __init__(self, username, password, hwid, mode='login'):
        super().__init__()
        self.username = username
        self.password = password
        self.hwid = hwid
        self.mode = mode  # 'login' or 'register'

    def run(self):
        try:
            url = f"{SERVER_URL}/{self.mode}"
            payload = {
                'username': self.username,
                'password': self.password,
                'hwid': self.hwid
            }
            
            response = requests.post(url, json=payload, timeout=10)
            data = response.json()
            
            if response.status_code == 200 and data.get('success'):
                self.finished.emit(True, data.get('message', 'Success'))
            else:
                self.finished.emit(False, data.get('message', 'Unknown error'))
                
        except requests.exceptions.Timeout:
            self.finished.emit(False, 'Connection timeout - check your internet')
        except requests.exceptions.ConnectionError:
            self.finished.emit(False, 'Cannot connect to server - check internet')
        except Exception as e:
            self.finished.emit(False, f'Error: {str(e)}')

class LoginDialog(QDialog):
    """Login dialog with HWID verification"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("EAGLE RC - Login")
        self.setFixedSize(420, 350)
        self.setWindowFlags(Qt.WindowCloseButtonHint | Qt.WindowTitleHint)
        
        # Try to load logo
        self.logo_path = None
        try:
            # Try to find logo from resource path
            from video_splitter_pro_eagle_rc import resource_path
            for ext in ["png", "ico"]:
                path = resource_path(f"eagle_logo.{ext}")
                if os.path.exists(path):
                    self.logo_path = path
                    self.setWindowIcon(QIcon(path))
                    break
        except:
            pass
        
        self.hwid = get_hwid()
        self.worker = None
        self.init_ui()
        
    def init_ui(self):
        """Initialize the UI"""
        layout = QVBoxLayout()
        layout.setSpacing(15)
        layout.setContentsMargins(30, 30, 30, 30)
        
        # Title with logo
        title_layout = QHBoxLayout()
        title_layout.setAlignment(Qt.AlignCenter)
        
        # Logo if available
        if self.logo_path:
            logo_label = QLabel()
            pixmap = QIcon(self.logo_path).pixmap(32, 32)
            logo_label.setPixmap(pixmap)
            title_layout.addWidget(logo_label)
        
        title = QLabel("EAGLE RC")
        title.setStyleSheet("font-size: 28px; font-weight: bold; color: #5E6AD2;")
        title_layout.addWidget(title)
        layout.addLayout(title_layout)
        
        subtitle = QLabel("Video Splitter Pro")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("color: #9898A8; font-size: 14px; margin-bottom: 10px;")
        layout.addWidget(subtitle)
        
        # Username
        username_label = QLabel("Username")
        username_label.setStyleSheet("font-weight: bold; color: #E8E8F0;")
        layout.addWidget(username_label)
        
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter your username")
        self.username_input.setStyleSheet("""
            QLineEdit {
                background-color: #1A1A1F;
                border: 1px solid #2A2A32;
                border-radius: 6px;
                padding: 10px 12px;
                color: #FFFFFF;
                font-size: 13px;
            }
            QLineEdit:focus {
                border: 1px solid #5E6AD2;
            }
        """)
        layout.addWidget(self.username_input)
        
        # Password
        password_label = QLabel("Password")
        password_label.setStyleSheet("font-weight: bold; color: #E8E8F0;")
        layout.addWidget(password_label)
        
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Enter your password")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setStyleSheet("""
            QLineEdit {
                background-color: #1A1A1F;
                border: 1px solid #2A2A32;
                border-radius: 6px;
                padding: 10px 12px;
                color: #FFFFFF;
                font-size: 13px;
            }
            QLineEdit:focus {
                border: 1px solid #5E6AD2;
            }
        """)
        layout.addWidget(self.password_input)
        
        layout.addSpacing(10)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)
        
        self.register_btn = QPushButton("Register")
        self.register_btn.setStyleSheet("""
            QPushButton {
                background-color: #222228;
                border: 1px solid #353540;
                border-radius: 6px;
                color: #9898A8;
                padding: 10px 20px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #2A2A32;
                color: #FFFFFF;
                border: 1px solid #5E6AD2;
            }
        """)
        self.register_btn.clicked.connect(self.register_user)
        
        self.login_btn = QPushButton("Login")
        self.login_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E6AD2;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 10px 30px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #6B78E5;
            }
            QPushButton:disabled {
                background-color: #1E2040;
                color: #5A5A6A;
            }
        """)
        self.login_btn.clicked.connect(self.login_user)
        
        button_layout.addWidget(self.register_btn)
        button_layout.addWidget(self.login_btn)
        layout.addLayout(button_layout)
        
        # Status label
        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("color: #F25555; font-size: 12px; min-height: 20px;")
        layout.addWidget(self.status_label)
        
        # HWID display (optional - for debugging)
        hwid_label = QLabel(f"Device ID: {self.hwid[:20]}...")
        hwid_label.setAlignment(Qt.AlignCenter)
        hwid_label.setStyleSheet("color: #5A5A6A; font-size: 10px;")
        layout.addWidget(hwid_label)
        
        self.setLayout(layout)
        
        # Enter key to login
        self.password_input.returnPressed.connect(self.login_user)
        self.username_input.returnPressed.connect(self.password_input.setFocus)
        
    def login_user(self):
        """Handle login attempt"""
        username = self.username_input.text().strip()
        password = self.password_input.text().strip()
        
        if not username or not password:
            self.status_label.setText("Please enter username and password")
            return
        
        self.login_btn.setEnabled(False)
        self.register_btn.setEnabled(False)
        self.status_label.setText("Logging in...")
        self.status_label.setStyleSheet("color: #F5A623; font-size: 12px;")
        
        self.worker = LoginWorker(username, password, self.hwid, 'login')
        self.worker.finished.connect(self.on_login_finished)
        self.worker.start()
    
    def register_user(self):
        """Handle registration attempt"""
        username = self.username_input.text().strip()
        password = self.password_input.text().strip()
        
        if not username or not password:
            self.status_label.setText("Please enter username and password")
            return
        
        if len(password) < 4:
            self.status_label.setText("Password must be at least 4 characters")
            return
        
        # Confirm registration
        reply = QMessageBox.question(
            self, "Register",
            f"Register new user '{username}' on this device?\n\n"
            "This will bind the account to this machine's hardware ID.\n"
            "You will not be able to use this account on another device.",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.No:
            return
        
        self.login_btn.setEnabled(False)
        self.register_btn.setEnabled(False)
        self.status_label.setText("Registering...")
        self.status_label.setStyleSheet("color: #F5A623; font-size: 12px;")
        
        self.worker = LoginWorker(username, password, self.hwid, 'register')
        self.worker.finished.connect(self.on_register_finished)
        self.worker.start()
    
    def on_login_finished(self, success, message):
        """Handle login response"""
        self.login_btn.setEnabled(True)
        self.register_btn.setEnabled(True)
        
        if success:
            self.status_label.setText("✓ Login successful!")
            self.status_label.setStyleSheet("color: #3DD68C; font-size: 12px;")
            self.accept()  # Close dialog with success
        else:
            self.status_label.setText(f"✗ {message}")
            self.status_label.setStyleSheet("color: #F25555; font-size: 12px;")
            self.password_input.clear()
            self.password_input.setFocus()
    
    def on_register_finished(self, success, message):
        """Handle registration response"""
        self.login_btn.setEnabled(True)
        self.register_btn.setEnabled(True)
        
        if success:
            QMessageBox.information(
                self, "Registration Successful",
                f"User '{self.username_input.text()}' registered successfully!\n\n"
                "This account is now bound to this device.\n"
                "You can now login with your credentials."
            )
            self.status_label.setText("✓ Registration successful! Please login.")
            self.status_label.setStyleSheet("color: #3DD68C; font-size: 12px;")
            self.password_input.clear()
            self.username_input.setFocus()
        else:
            self.status_label.setText(f"✗ {message}")
            self.status_label.setStyleSheet("color: #F25555; font-size: 12px;")