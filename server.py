"""
Backend Server for HWID Authentication
Deploy on PythonAnywhere, Render, or Railway
"""

from flask import Flask, request, jsonify
import sqlite3
import hashlib
from datetime import datetime
import os

app = Flask(__name__)
DB_PATH = 'users.db'

# ============================================================
# CHANGE THIS ADMIN KEY TO SOMETHING SECURE
# ============================================================
ADMIN_KEY = "your_secret_admin_key_here"  # CHANGE THIS

def init_db():
    """Initialize the database"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            hwid TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP,
            is_active INTEGER DEFAULT 1,
            login_count INTEGER DEFAULT 0
        )
    ''')
    conn.commit()
    conn.close()

@app.route('/register', methods=['POST'])
def register():
    """Register a new user with HWID binding"""
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    hwid = data.get('hwid')
    
    if not username or not password or not hwid:
        return jsonify({'success': False, 'message': 'Missing required fields'}), 400
    
    # Simple validation
    if len(username) < 3:
        return jsonify({'success': False, 'message': 'Username must be at least 3 characters'}), 400
    
    if len(password) < 4:
        return jsonify({'success': False, 'message': 'Password must be at least 4 characters'}), 400
    
    # Hash password
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    try:
        c.execute(
            'INSERT INTO users (username, password_hash, hwid) VALUES (?, ?, ?)',
            (username, password_hash, hwid)
        )
        conn.commit()
        return jsonify({'success': True, 'message': 'User registered successfully'})
    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'message': 'Username already exists'}), 400
    finally:
        conn.close()

@app.route('/login', methods=['POST'])
def login():
    """Login with HWID verification"""
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    hwid = data.get('hwid')
    
    if not username or not password or not hwid:
        return jsonify({'success': False, 'message': 'Missing required fields'}), 400
    
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute(
        'SELECT hwid, is_active FROM users WHERE username = ? AND password_hash = ?',
        (username, password_hash)
    )
    result = c.fetchone()
    
    if not result:
        return jsonify({'success': False, 'message': 'Invalid credentials'}), 401
    
    stored_hwid, is_active = result
    
    if not is_active:
        return jsonify({'success': False, 'message': 'Account is disabled'}), 401
    
    # Check HWID match
    if stored_hwid and stored_hwid != hwid:
        return jsonify({
            'success': False, 
            'message': 'This account is already bound to another device'
        }), 401
    
    # Update HWID if not set or update last login
    if not stored_hwid:
        c.execute(
            'UPDATE users SET hwid = ?, last_login = CURRENT_TIMESTAMP, login_count = login_count + 1 WHERE username = ?',
            (hwid, username)
        )
    else:
        c.execute(
            'UPDATE users SET last_login = CURRENT_TIMESTAMP, login_count = login_count + 1 WHERE username = ?',
            (username,)
        )
    
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'message': 'Login successful'})

@app.route('/verify', methods=['POST'])
def verify():
    """Verify if HWID matches stored HWID for a user"""
    data = request.get_json()
    username = data.get('username')
    hwid = data.get('hwid')
    
    if not username or not hwid:
        return jsonify({'success': False, 'message': 'Missing required fields'}), 400
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute('SELECT hwid, is_active FROM users WHERE username = ?', (username,))
    result = c.fetchone()
    conn.close()
    
    if not result:
        return jsonify({'success': False, 'message': 'User not found'}), 404
    
    stored_hwid, is_active = result
    
    if not is_active:
        return jsonify({'success': False, 'message': 'Account is disabled'}), 401
    
    if stored_hwid != hwid:
        return jsonify({
            'success': False, 
            'message': 'HWID mismatch - this account is bound to another device'
        }), 401
    
    return jsonify({'success': True, 'message': 'HWID verified'})

@app.route('/admin/reset_hwid', methods=['POST'])
def reset_hwid():
    """Reset HWID for a user (admin only)"""
    data = request.get_json()
    admin_key = data.get('admin_key')
    username = data.get('username')
    
    if admin_key != ADMIN_KEY:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403
    
    if not username:
        return jsonify({'success': False, 'message': 'Username required'}), 400
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('UPDATE users SET hwid = NULL WHERE username = ?', (username,))
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'message': f'HWID reset for user: {username}'})

@app.route('/admin/users', methods=['GET'])
def list_users():
    """List all users (admin only)"""
    admin_key = request.args.get('admin_key')
    
    if admin_key != ADMIN_KEY:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT username, hwid, created_at, last_login, login_count, is_active FROM users')
    users = c.fetchall()
    conn.close()
    
    user_list = []
    for user in users:
        user_list.append({
            'username': user[0],
            'hwid': user[1] if user[1] else 'Not bound',
            'created_at': user[2],
            'last_login': user[3] if user[3] else 'Never',
            'login_count': user[4],
            'is_active': bool(user[5])
        })
    
    return jsonify({'success': True, 'users': user_list})

@app.route('/admin/disable_user', methods=['POST'])
def disable_user():
    """Disable a user account (admin only)"""
    data = request.get_json()
    admin_key = data.get('admin_key')
    username = data.get('username')
    
    if admin_key != ADMIN_KEY:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403
    
    if not username:
        return jsonify({'success': False, 'message': 'Username required'}), 400
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('UPDATE users SET is_active = 0 WHERE username = ?', (username,))
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'message': f'User disabled: {username}'})

if __name__ == '__main__':
    init_db()
    
    # Create test admin user
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        admin_hash = hashlib.sha256('admin123'.encode()).hexdigest()
        c.execute(
            'INSERT OR IGNORE INTO users (username, password_hash, is_active) VALUES (?, ?, ?)',
            ('admin', admin_hash, 1)
        )
        conn.commit()
    except:
        pass
    conn.close()
    
    # Run server
    # For local testing: host='0.0.0.0', port=5000
    # For PythonAnywhere: leave as default
    app.run(host='0.0.0.0', port=5000, debug=True)