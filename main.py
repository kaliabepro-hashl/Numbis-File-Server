import os
import sqlite3
import shutil
import hashlib
import secrets
import traceback
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

# Load environment variables from .env file
load_dotenv('config/.env')

app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(24)
DB_PATH = 'config/rename_data.db'
OUTPUT_DIR = 'output/processed_folders'
TEMP_DIR = os.path.join('output', 'temp_uploads')
LOG_FILE = 'background_worker.log'

# Ensure directories exist
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)

executor = ThreadPoolExecutor(max_workers=4)

def get_db_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

# Database setup
def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('PRAGMA journal_mode=WAL;')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS rename_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            original_name TEXT NOT NULL,
            random_name TEXT NOT NULL,
            hash TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            upload_status TEXT DEFAULT 'pending',
            azure_link TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    ''')
    cursor.execute("SELECT id FROM users LIMIT 1")
    if cursor.fetchone() is None:
        print("No users found. Creating default admin user...")
        username = 'admin'
        password = 'password'
        password_hash = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, password_hash)
        )
    conn.commit()
    conn.close()

def log_message(message):
    with open(LOG_FILE, 'a') as f:
        f.write(f"{message}\n")

def process_folder_in_background(temp_folder_path, original_folder_name):
    log_message(f"Starting processing for: {original_folder_name} at {temp_folder_path}")
    try:
        hasher = hashlib.sha256()
        for root, _, files in os.walk(temp_folder_path):
            for name in sorted(files):
                file_path = os.path.join(root, name)
                try:
                    with open(file_path, 'rb') as f:
                        while chunk := f.read(4096):
                            hasher.update(chunk)
                except (IOError, OSError) as e:
                    log_message(f"Could not read file for hashing: {file_path}, error: {e}")
                    continue
        folder_hash = hasher.hexdigest()
        log_message(f"Calculated hash for {original_folder_name}: {folder_hash}")

        conn = get_db_connection()
        existing_entry = conn.execute(
            'SELECT id FROM rename_data WHERE original_name = ? AND hash = ?',
            (original_folder_name, folder_hash)
        ).fetchone()

        if existing_entry:
            log_message(f"Skipping unchanged folder: {original_folder_name}")
        else:
            random_folder_name = secrets.token_hex(30)
            log_message(f"Generated random name: {random_folder_name}")
            final_path = os.path.join(OUTPUT_DIR, random_folder_name)

            shutil.move(temp_folder_path, final_path)

            conn.execute(
                'INSERT INTO rename_data (original_name, random_name, hash) VALUES (?, ?, ?)',
                (original_folder_name, random_folder_name, folder_hash)
            )
            conn.commit()
            log_message(f"Processed and moved new/updated folder: {original_folder_name} to {random_folder_name}")

        conn.close()

    except Exception as e:
        log_message(f"Error during background processing of {original_folder_name}: {e}")
        log_message(traceback.format_exc())
    finally:
        if os.path.exists(temp_folder_path):
             shutil.rmtree(temp_folder_path, ignore_errors=True)
             log_message(f"Cleaned up temporary folder: {temp_folder_path}")

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def dashboard():
    return render_template('dashboard.html')

@app.route('/upload', methods=['POST'])
@login_required
def upload_files():
    files = request.files.getlist('files')
    if not files:
        return jsonify({'error': 'No files uploaded'}), 400

    session_dir = os.path.join(TEMP_DIR, secrets.token_hex(8))
    os.makedirs(session_dir, exist_ok=True)
    top_level_folders = set()
    for f in files:
        relative_path = f.filename
        if '..' in relative_path or os.path.isabs(relative_path):
             continue
        parts = relative_path.split(os.sep)
        top_level_folders.add(parts[0])
        dest_path = os.path.join(session_dir, relative_path)
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        f.save(dest_path)

    for folder_name in top_level_folders:
        temp_folder_path = os.path.join(session_dir, folder_name)
        if os.path.isdir(temp_folder_path):
             executor.submit(process_folder_in_background, temp_folder_path, folder_name)
        else:
             log_message(f"Skipping top-level item that is not a directory: {folder_name}")
             if os.path.exists(temp_folder_path):
                os.remove(temp_folder_path)
    return jsonify({'message': f'Processing {len(top_level_folders)} item(s) in the background.'})

@app.route('/timeline')
@login_required
def timeline(): return render_template('timeline.html')
@app.route('/logs')
@login_required
def logs(): return render_template('logs.html')
@app.route('/settings')
@login_required
def settings(): return render_template('settings.html')
@app.route('/download')
@login_required
def download(): return render_template('download.html')
@app.route('/analytics')
@login_required
def analytics(): return render_template('analytics.html')

if __name__ == '__main__':
    # Clear log file on start
    if os.path.exists(LOG_FILE):
        os.remove(LOG_FILE)
    init_db()
    port = int(os.environ.get('APP_PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
