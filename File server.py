import os
import io
import csv
import json
import math
import time
import base64
import hashlib
import mimetypes
import secrets
import sqlite3
import zipfile
import re
import shutil
import qrcode
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from flask import (
    Flask,
    g,
    request,
    session,
    redirect,
    url_for,
    render_template,
    flash,
    send_file,
    abort,
    Response,
    jsonify,
    make_response,
)

from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from jinja2 import DictLoader
from getpass import getpass

# ------------------------------------------------------------------------------
# Global Constants & Paths
# ------------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
DB_PATH = ASSETS_DIR / "storage.db"
STORAGE_DIR = ASSETS_DIR / "storage"
PROFILE_DIR = ASSETS_DIR / "profiles"
GLOBAL_SHARED_DIR = STORAGE_DIR / "shared_global"
CHAT_MEDIA_DIR = ASSETS_DIR / "chat_media"
ZIP_DIR = ASSETS_DIR / "zips"
BACKUP_DIR = ASSETS_DIR / "backups"
QR_DIR = ASSETS_DIR / "qr_codes"
MAX_GUEST_TOKEN_LENGTH = 16
UPLOAD_CHUNK_SIZE = 1024 * 1024
ALLOWED_PREVIEW_MIME_PREFIXES = ("image/", "audio/", "video/", "text/", "application/pdf")

ASSETS_DIR.mkdir(exist_ok=True)
STORAGE_DIR.mkdir(exist_ok=True)
PROFILE_DIR.mkdir(exist_ok=True)
GLOBAL_SHARED_DIR.mkdir(exist_ok=True)
CHAT_MEDIA_DIR.mkdir(exist_ok=True)
ZIP_DIR.mkdir(exist_ok=True)
BACKUP_DIR.mkdir(exist_ok=True)
QR_DIR.mkdir(exist_ok=True)

executor = ThreadPoolExecutor(max_workers=8)

# ------------------------------------------------------------------------------
# Flask App Configuration
# ------------------------------------------------------------------------------

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FILEVAULT_SECRET_KEY", secrets.token_hex(32))

# ------------------------------------------------------------------------------
# Template Definitions (Embedded)
# ------------------------------------------------------------------------------
BASE_TEMPLATE = r'''
{% set user = g.user %}
<!DOCTYPE html>
<html lang="en" class="dark">
<head>
    <meta charset="UTF-8">
    <title>{{ title|default("NimbusVault") }}</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        :root {
            --bg-dark: #111827;
            --bg-dark-alt: #1f2937;
            --surface-dark: #374151;
            --surface-dark-muted: #4b5563;
            --border-dark: #4b5563;
            --text-dark: #f9fafb;
            --text-dark-soft: #d1d5db;
            --muted-dark: #9ca3af;

            --bg-light: #f9fafb;
            --bg-light-alt: #f3f4f6;
            --surface-light: #ffffff;
            --surface-light-muted: #e5e7eb;
            --border-light: #d1d5db;
            --text-light: #1f2937;
            --text-light-soft: #374151;
            --muted-light: #6b7280;

            --accent: #3b82f6;
            --accent-soft: rgba(59, 130, 246, 0.15);
            --accent-strong: #2563eb;
            --accent-gradient: linear-gradient(135deg, #3b82f6 0%, #8b5cf6 100%);

            --danger: #ef4444;
            --warning: #f59e0b;
            --success: #10b981;

            --shadow-lg: 0 25px 50px -12px rgba(0, 0, 0, 0.25);
            --shadow-md: 0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05);
            --radius-xl: 24px;
            --radius-lg: 18px;
            --radius: 12px;
            --radius-sm: 8px;
            --focus-ring: 0 0 0 3px rgba(59, 130, 246, 0.4);
        }

        .dark {
            --bg: var(--bg-dark);
            --bg-alt: var(--bg-dark-alt);
            --surface: var(--surface-dark);
            --surface-muted: var(--surface-dark-muted);
            --border: var(--border-dark);
            --text: var(--text-dark);
            --text-soft: var(--text-dark-soft);
            --muted: var(--muted-dark);
        }

        html:not(.dark) {
            --bg: var(--bg-light);
            --bg-alt: var(--bg-light-alt);
            --surface: var(--surface-light);
            --surface-muted: var(--surface-light-muted);
            --border: var(--border-light);
            --text: var(--text-light);
            --text-soft: var(--text-light-soft);
            --muted: var(--muted-light);
        }

        *, *::before, *::after { box-sizing: border-box; }

        body {
            margin: 0;
            min-height: 100vh;
            background: var(--bg);
            color: var(--text);
            font-family: 'Inter', 'Segoe UI', 'Roboto', sans-serif;
            line-height: 1.6;
            transition: background 0.3s ease, color 0.3s ease;
        }

        a { color: inherit; text-decoration: none; }

        .app-header {
            position: sticky;
            top: 0;
            z-index: 1200;
            backdrop-filter: blur(16px);
            background: rgba(17, 24, 39, 0.85); /* Dark background for header */
            border-bottom: 1px solid var(--border-dark);
        }

        .dark .app-header {
            background: rgba(17, 24, 39, 0.85);
            border-bottom: 1px solid var(--border-dark);
        }

        html:not(.dark) .app-header {
            background: rgba(255, 255, 255, 0.85);
            border-bottom: 1px solid var(--border-light);
        }


        .header-inner {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 1rem 2rem;
            gap: 1rem;
        }

        .brand {
            display: flex;
            align-items: center;
            gap: 0.9rem;
        }

        .brand-mark {
            width: 48px;
            height: 48px;
            border-radius: 14px;
            background: var(--accent-gradient);
            display: grid;
            place-items: center;
            font-weight: 700;
            color: white;
            font-size: 1rem;
            box-shadow: var(--shadow-md);
        }

        .brand h1 {
            margin: 0;
            font-size: 1.5rem;
            font-weight: 800;
            color: var(--text-dark);
        }

        html:not(.dark) .brand h1 {
             color: var(--text-light);
        }

        .main-nav {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            background: var(--surface-dark);
            border-radius: 999px;
            padding: 0.4rem;
            box-shadow: var(--shadow-md);
        }

        html:not(.dark) .main-nav {
             background: var(--surface-light-muted);
        }

        .main-nav a {
            padding: 0.6rem 1.4rem;
            border-radius: 999px;
            font-weight: 600;
            font-size: 0.9rem;
            color: var(--muted-dark);
            transition: all 0.2s ease;
        }

        html:not(.dark) .main-nav a {
            color: var(--muted-light);
        }

        .main-nav a.active {
            background: var(--accent-gradient);
            color: white;
            box-shadow: 0 10px 20px rgba(59, 130, 246, 0.2);
        }

        .main-nav a:hover:not(.active) {
            background: var(--surface-dark-muted);
            color: var(--text-dark);
        }

        html:not(.dark) .main-nav a:hover:not(.active) {
             background: var(--surface-light);
             color: var(--text-light);
        }

        .user-tray {
            display: flex;
            align-items: center;
            gap: 1rem;
        }

        .user-card {
            display: flex;
            align-items: center;
            gap: 0.8rem;
            padding: 0.4rem;
            border-radius: 999px;
            background: var(--surface-dark);
        }

        html:not(.dark) .user-card {
            background: var(--surface-light-muted);
        }

        .user-card img {
            width: 44px;
            height: 44px;
            border-radius: 50%;
            object-fit: cover;
            border: 2px solid var(--accent);
        }

        .user-details { display: none; }

        .theme-switcher {
            width: 44px;
            height: 44px;
            border-radius: 50%;
            background: var(--surface-dark);
            color: var(--text-dark);
            border: none;
            cursor: pointer;
            font-size: 1.2rem;
        }
        html:not(.dark) .theme-switcher {
            background: var(--surface-light-muted);
            color: var(--text-light);
        }


        .app-main {
            width: min(1440px, 96vw);
            margin: 2rem auto;
            display: grid;
            gap: 2rem;
        }

        .surface {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: var(--radius-xl);
            box-shadow: var(--shadow-md);
            padding: 2rem;
            transition: background 0.3s ease, border 0.3s ease;
        }

        .btn {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 0.5rem;
            padding: 0.75rem 1.5rem;
            border-radius: var(--radius);
            font-weight: 600;
            border: 1px solid transparent;
            cursor: pointer;
            transition: all 0.2s ease;
            font-size: 0.95rem;
        }
        .btn:focus-visible {
            outline: none;
            box-shadow: var(--focus-ring);
        }
        .btn-primary {
            background: var(--accent-gradient);
            color: white;
            box-shadow: 0 8px 20px rgba(59, 130, 246, 0.25);
        }
        .btn-primary:hover {
            transform: translateY(-2px);
            box-shadow: 0 12px 28px rgba(59, 130, 246, 0.3);
        }
        .btn-outline {
            background: transparent;
            border-color: var(--border);
            color: var(--text);
        }
        .btn-outline:hover {
            border-color: var(--accent);
            color: var(--accent);
        }

        /* Add more styles for other components like cards, modals, etc. */

    </style>
</head>
<body class="app-body {{ body_class|default('') }}">
    {% if user %}
    <header class="app-header">
        <div class="header-inner">
            <div class="brand">
                <div class="brand-mark">NV</div>
                <h1>NimbusVault</h1>
            </div>
            <nav class="main-nav">
                <a href="{{ url_for('dashboard') }}" class="{{ 'active' if active_page == 'dashboard' else '' }}">Dashboard</a>
                <a href="{{ url_for('files', scope='personal') }}" class="{{ 'active' if active_page == 'my-files' else '' }}">My Files</a>
                <a href="{{ url_for('files', scope='shared') }}" class="{{ 'active' if active_page == 'shared-folder' else '' }}">Shared Folder</a>
                <a href="{{ url_for('messages_view') }}" class="{{ 'active' if active_page == 'messages' else '' }}">Messages</a>
                <a href="{{ url_for('shares_center') }}" class="{{ 'active' if active_page == 'shares' else '' }}">Share Center</a>
                <a href="{{ url_for('settings_view') }}" class="{{ 'active' if active_page == 'settings' else '' }}">Settings</a>
                {% if user['role'] in ('admin', 'super_admin') %}
                    <a href="{{ url_for('admin_panel') }}" class="{{ 'active' if active_page == 'admin' else '' }}">Admin</a>
                {% endif %}
            </nav>
            <div class="user-tray">
                <button class="theme-switcher" id="theme-switcher">🌓</button>
                <div class="user-card">
                    <img src="{{ url_for('profile_photo', user_id=user['id']) }}" alt="Avatar" onerror="this.src='data:image/svg+xml;utf8,<svg xmlns=&quot;http://www.w3.org/2000/svg&quot; viewBox=&quot;0 0 24 24&quot; fill=&quot;%233b82f6&quot;><path d=&quot;M12 12a5 5 0 1 1 0-10 5 5 0 0 1 0 10zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z&quot;/></svg>';"/>
                </div>
                <form action="{{ url_for('logout') }}" method="post">
                    <button class="btn btn-outline" type="submit">Logout</button>
                </form>
            </div>
        </div>
    </header>
    {% endif %}

    <main class="app-main">
        {% with messages = get_flashed_messages(with_categories=true) %}
            {% if messages %}
            <div class="toast-stack" style="position:relative; bottom:auto; right:auto;">
                {% for category, message in messages %}
                    <div class="toast {{ category }} show">
                        <span>{{ message }}</span>
                    </div>
                {% endfor %}
            </div>
            {% endif %}
        {% endwith %}
        {% block content %}{% endblock %}
    </main>
    <div id="drop-overlay" class="upload-overlay">Drop files or folders to upload</div>
    <div id="modal-root"></div>
    <div class="toast-stack" id="toast-container"></div>
    <div class="selection-toolbar" id="selection-toolbar">
        <strong id="selection-count">0 selected</strong>
        <button class="btn btn-primary" id="download-selection">Download selection (ZIP)</button>
        <button class="btn btn-ghost" id="clear-selection">Clear</button>
    </div>

    <script>
        // Theme switcher logic
        const themeSwitcher = document.getElementById('theme-switcher');
        const doc = document.documentElement;

        const setTheme = (theme) => {
            if (theme === 'dark') {
                doc.classList.add('dark');
                themeSwitcher.textContent = '☀️';
            } else {
                doc.classList.remove('dark');
                themeSwitcher.textContent = '🌓';
            }
            localStorage.setItem('theme', theme);
        };

        themeSwitcher.addEventListener('click', () => {
            const currentTheme = localStorage.getItem('theme') || 'dark';
            setTheme(currentTheme === 'dark' ? 'light' : 'dark');
        });

        // Set initial theme
        setTheme(localStorage.getItem('theme') || 'dark');

        const Toast = (() => {
            const container = document.getElementById("toast-container");
            function show(message, type = "info", timeout = 4500) {
                if (!container) return;
                const toast = document.createElement("div");
                toast.className = `toast ${type}`;
                toast.innerHTML = `
                    <span>${message}</span>
                    <button type="button" aria-label="Close">×</button>
                `;
                toast.querySelector("button").addEventListener("click", () => {
                    toast.remove();
                });
                container.appendChild(toast);
                setTimeout(() => toast.remove(), timeout);
            }
            return { show };
        })();

        function copyToClipboard(text) {
            if (!text) {
                Toast.show("Nothing to copy", "warning");
                return;
            }
            navigator.clipboard.writeText(text)
                .then(() => Toast.show("Copied to clipboard", "success"))
                .catch(() => Toast.show("Copy failed", "error"));
        }

        async function fetchJSON(url, options = {}) {
            const opts = { ...options };
            opts.headers = opts.headers || {};
            if (!(opts.body instanceof FormData)) {
                opts.headers["Content-Type"] = opts.headers["Content-Type"] || "application/json";
            }
            opts.headers["X-Requested-With"] = "XMLHttpRequest";
            const response = await fetch(url, opts);
            if (!response.ok) {
                let detail = response.statusText;
                try {
                    const payload = await response.json();
                    detail = payload.message || payload.error || detail;
                } catch (err) {
                    /* ignore */
                }
                throw new Error(detail);
            }
            const contentType = response.headers.get("Content-Type") || "";
            if (contentType.includes("application/json")) {
                return response.json();
            }
            return response;
        }

        function formatBytes(bytes) {
            if (bytes === null || bytes === undefined) return "—";
            const thresh = 1024;
            if (Math.abs(bytes) < thresh) return bytes + " B";
            const units = ["KB", "MB", "GB", "TB", "PB"];
            let u = -1;
            do {
                bytes /= thresh;
                ++u;
            } while (Math.abs(bytes) >= thresh && u < units.length - 1);
            return bytes.toFixed(1) + " " + units[u];
        }

        function formatDate(iso) {
            if (!iso) return "—";
            try {
                const date = new Date(iso);
                return date.toLocaleString(undefined, {
                    year: "numeric",
                    month: "short",
                    day: "numeric",
                    hour: "2-digit",
                    minute: "2-digit"
                });
            } catch (err) {
                return iso;
            }
        }

        const Modal = (() => {
            const activeClass = "active";
            function show(id) {
                const modal = document.getElementById(id);
                if (!modal) return;
                modal.classList.add(activeClass);
                document.body.style.overflow = "hidden";
            }
            function hide(id) {
                const modal = document.getElementById(id);
                if (!modal) return;
                modal.classList.remove(activeClass);
                if (!document.querySelector(".modal-backdrop.active")) {
                    document.body.style.overflow = "";
                }
            }
            function hideFromEvent(e) {
                if (e.target.classList.contains("modal-backdrop")) {
                    hide(e.target.id);
                }
            }
            document.addEventListener("click", (event) => {
                if (event.target.matches("[data-close-modal]")) {
                    const modalId = event.target.dataset.closeModal;
                    if (modalId) hide(modalId);
                    else {
                        const parentModal = event.target.closest(".modal-backdrop");
                        if (parentModal) hide(parentModal.id);
                    }
                }
            });
            document.addEventListener("click", hideFromEvent);
            return { show, hide };
        })();

        document.addEventListener("click", (event) => {
            if (event.target.matches("[data-copy]")) {
                const text = event.target.getAttribute("data-copy");
                event.preventDefault();
                copyToClipboard(text);
            }
        });
    </script>
    {% block scripts %}{% endblock %}
</body>
</html>
'''

LOGIN_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Sign in · NimbusVault" %}
{% block content %}
<section class="surface" style="max-width: 480px; margin: 6rem auto; text-align:center; padding: 3rem 2rem;">
    <div style="margin-bottom: 2rem;">
        <div class="brand-mark" style="margin:0 auto 1.5rem; width:64px; height:64px; border-radius:18px; font-size:1.5rem;">NV</div>
        <h1 style="font-size: 2rem; font-weight: 800; margin-bottom:0.5rem;">Welcome Back</h1>
        <p class="muted">Enter your credentials to access your vault.</p>
    </div>
    <form action="{{ url_for('login') }}" method="post" autocomplete="off" style="display:grid; gap:1.5rem; text-align:left;">
        <div>
            <label for="username" style="font-weight:600; font-size:0.9rem; display:block; margin-bottom:0.5rem;">Username</label>
            <input id="username" name="username" required placeholder="e.g., alex.morgan" autofocus style="width:100%; padding:0.8rem 1rem; border-radius:var(--radius); border:1px solid var(--border); background:var(--bg-alt); color:var(--text);">
        </div>
        <div>
            <label for="password" style="font-weight:600; font-size:0.9rem; display:block; margin-bottom:0.5rem;">Password</label>
            <input id="password" type="password" name="password" required placeholder="••••••••" style="width:100%; padding:0.8rem 1rem; border-radius:var(--radius); border:1px solid var(--border); background:var(--bg-alt); color:var(--text);">
        </div>
        <button class="btn btn-primary" type="submit" style="padding: 1rem;">Sign In</button>
    </form>
</section>
{% endblock %}
"""

DASHBOARD_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Dashboard · NimbusVault" %}
{% block content %}
<style>
    .metric-card {
        background: var(--surface);
        padding: 1.5rem;
        border-radius: var(--radius-lg);
        display: flex;
        flex-direction: column;
        gap: 0.5rem;
    }
    .metric-card .value {
        font-size: 2.5rem;
        font-weight: 800;
        color: var(--accent);
    }
    .usage-bar {
        height: 12px;
        background: var(--surface-muted);
        border-radius: 999px;
        overflow: hidden;
        margin-top: auto;
    }
    .usage-bar span {
        display: block;
        height: 100%;
        background: var(--accent-gradient);
        transition: width 0.5s ease;
    }
</style>
<section class="grid" style="grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1.5rem;">
    <div class="metric-card">
        <span class="muted">Total Files</span>
        <span class="value">{{ stats.total_files }}</span>
        <span class="text-soft">Accessible files in your scope</span>
    </div>
    <div class="metric-card">
        <span class="muted">Personal Storage</span>
        <span class="value">{{ stats.storage_used|humansize }}</span>
        <span class="text-soft">of {{ stats.quota|humansize if stats.quota else 'Unlimited' }}</span>
        {% if stats.quota %}
        <div class="usage-bar" style="margin-top:1rem;">
            <span style="width: {{ stats.usage_percent }}%;"></span>
        </div>
        {% endif %}
    </div>
    <div class="metric-card">
        <span class="muted">Shared Storage</span>
        <span class="value">{{ stats.shared_storage|humansize }}</span>
        <span class="text-soft">Across the organization</span>
    </div>
    <div class="metric-card">
        <span class="muted">Active Shares</span>
        <span class="value">{{ stats.active_shares }}</span>
        <span class="text-soft">{{ stats.guest_shares }} guest · {{ stats.mention_shares }} internal</span>
    </div>
</section>

<section class="grid" style="grid-template-columns: 1fr 1fr; gap: 1.5rem; margin-top: 1.5rem;">
    <div class="surface">
        <h2 style="margin-bottom: 1.5rem;">Recent Files</h2>
        {% if recent_uploads %}
        <div style="display:grid; gap:1rem;">
            {% for file in recent_uploads %}
            <div class="item-card" style="display:flex; justify-content:space-between; align-items:center; padding:1rem; background:var(--surface-muted); border-radius:var(--radius);">
                <div>
                    <div style="font-weight:600;">{{ file['filename'] }}</div>
                    <div class="muted" style="font-size:0.85rem;">{{ file['size']|humansize }} · {{ file['created_at']|humandate }}</div>
                </div>
                <div>
                    <a class="btn btn-outline" href="{{ url_for('download_file', file_id=file['id']) }}">Download</a>
                </div>
            </div>
            {% endfor %}
        </div>
        {% else %}
        <p class="muted">No recent files.</p>
        {% endif %}
    </div>
    <div class="surface">
        <h2 style="margin-bottom: 1.5rem;">Top Downloads</h2>
        {% if top_downloads %}
        <div style="display:grid; gap:1rem;">
            {% for item in top_downloads %}
            <div class="item-card" style="display:flex; justify-content:space-between; align-items:center; padding:1rem; background:var(--surface-muted); border-radius:var(--radius);">
                <div>
                    <div style="font-weight:600;">{{ item['filename'] }}</div>
                    <div class="muted" style="font-size:0.85rem;">{{ item['download_count'] }} downloads · {{ item['size']|humansize }}</div>
                </div>
                <div>
                    <a class="btn btn-outline" href="{{ url_for('download_file', file_id=item['id']) }}">Download</a>
                </div>
            </div>
            {% endfor %}
        </div>
        {% else %}
        <p class="muted">No download activity yet.</p>
        {% endif %}
    </div>
</section>
{% endblock %}
"""

FILES_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = heading ~ " · NimbusVault" %}
{% block content %}
<style>
    .file-browser-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
        gap: 1.5rem;
    }
    .item-card {
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: var(--radius-lg);
        padding: 1.5rem;
        display: flex;
        flex-direction: column;
        gap: 1rem;
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    .item-card:hover {
        transform: translateY(-4px);
        box-shadow: var(--shadow-lg);
    }
    .item-card .item-name {
        font-weight: 600;
        font-size: 1.1rem;
    }
    .item-card .item-meta {
        font-size: 0.85rem;
        color: var(--muted);
    }
    .item-actions {
        margin-top: auto;
        display: flex;
        gap: 0.5rem;
    }
</style>
<section class="surface">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:2rem;">
        <div>
            <h1 style="font-size:2rem; font-weight:800;">{{ heading }}</h1>
            <p class="muted">{{ subheading }}</p>
        </div>
        <div>
            {% if can_upload %}
            <button class="btn btn-primary" id="btn-upload">Upload Files</button>
            {% endif %}
            {% if can_create_folder %}
            <button class="btn btn-outline" id="btn-folder">New Folder</button>
            {% endif %}
        </div>
    </div>

    <div class="file-browser-grid">
        {% for folder in folders %}
        <div class="item-card">
            <div class="item-name">📁 {{ folder.name }}</div>
            <div class="item-meta">{{ folder.folder_count }} folders · {{ folder.file_count }} files</div>
            <div class="item-actions">
                <a class="btn btn-outline" href="{{ url_for('view_folder', folder_id=folder.id) }}">Open</a>
                {% if folder.can_share %}
                <button class="btn btn-outline" data-action="share" data-type="folder" data-id="{{ folder.id }}">Share</button>
                {% endif %}
            </div>
        </div>
        {% endfor %}
        {% for file in files %}
        <div class="item-card">
            <div class="item-name">📄 {{ file.filename }}</div>
            <div class="item-meta">{{ file.size|humansize }} · {{ file.download_count }} downloads</div>
            <div class="item-actions">
                <a class="btn btn-outline" href="{{ url_for('download_file', file_id=file.id) }}">Download</a>
                {% if file.can_share %}
                <button class="btn btn-outline" data-action="share" data-type="file" data-id="{{ file.id }}">Share</button>
                {% endif %}
            </div>
        </div>
        {% endfor %}
    </div>
    {% if not folders and not files %}
        <p class="muted">This folder is empty.</p>
    {% endif %}
</section>

<!-- Modals will be added here -->
<input type="file" id="file-input" multiple hidden>
<input type="file" id="folder-input" webkitdirectory directory multiple hidden>
{% endblock %}
{% block scripts %}
<script>
// Simplified script for brevity. Full implementation will be added later.
document.getElementById('btn-upload')?.addEventListener('click', () => {
    document.getElementById('file-input').click();
});
document.getElementById('btn-folder')?.addEventListener('click', () => {
    // Logic to show a 'create folder' modal
    alert('Create folder functionality to be implemented.');
});
</script>
{% endblock %}
"""

FOLDER_TEMPLATE = FILES_TEMPLATE.replace("{{ target_folder['id'] }}", "{{ folder['id'] }}") \
    .replace("{{ heading }}", "{{ folder['name'] }}") \
    .replace("{{ subheading }}", "{{ folder_description }}") \
    .replace("data-scope=\"{{ scope }}\"", "data-scope=\"{{ 'shared' if folder['visibility']=='global' else 'personal' }}\"") \
    .replace("{{ shareable_users }}", "{{ shareable_users }}")

SHARE_CENTER_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Share Center · NimbusVault" %}
{% block content %}
<section class="surface">
    <h1 style="font-size:2rem; font-weight:800; margin-bottom:2rem;">Share Center</h1>
    <div class="grid" style="grid-template-columns: 1fr 1fr; gap: 1.5rem;">
        <div>
            <h2 style="margin-bottom:1.5rem;">Shared by Me</h2>
            {% if shares_created %}
            <div style="display:grid; gap:1rem;">
                {% for share in shares_created %}
                <div class="item-card" style="background:var(--surface-muted); padding:1rem;">
                    <div style="font-weight:600;">{{ share.item_name }}</div>
                    <div class="muted">{{ share.item_type|title }} · {{ share.share_type|title }}</div>
                    {% if share.share_type == 'guest' and share.link %}
                    <input type="text" readonly value="{{ share.link }}" style="width:100%; padding:0.5rem; border-radius:var(--radius-sm); border:1px solid var(--border); background:var(--bg-alt); color:var(--text); margin-top:0.5rem;">
                    {% endif %}
                    <div class="item-actions">
                        <button class="btn btn-outline danger" data-revoke="{{ share.id }}">Revoke</button>
                    </div>
                </div>
                {% endfor %}
            </div>
            {% else %}
            <p class="muted">You haven't shared any items yet.</p>
            {% endif %}
        </div>
        <div>
            <h2 style="margin-bottom:1.5rem;">Shared with Me</h2>
            {% if shares_received %}
            <div style="display:grid; gap:1rem;">
                {% for share in shares_received %}
                <div class="item-card" style="background:var(--surface-muted); padding:1rem;">
                    <div style="font-weight:600;">{{ share.item_name }}</div>
                    <div class="muted">From {{ share.owner_name }}</div>
                    <div class="item-actions">
                        {% if share.item_type == 'file' %}
                        <a class="btn btn-outline" href="{{ url_for('download_file', file_id=share.item_id) }}">Download</a>
                        {% else %}
                        <a class="btn btn-outline" href="{{ url_for('view_folder', folder_id=share.item_id) }}">Open</a>
                        {% endif %}
                    </div>
                </div>
                {% endfor %}
            </div>
            {% else %}
            <p class="muted">No items have been shared with you.</p>
            {% endif %}
        </div>
    </div>
</section>
{% endblock %}
{% block scripts %}
<script>
document.addEventListener("click", (event) => {
    const id = event.target.getAttribute("data-revoke");
    if (!id) return;
    if (!confirm("Are you sure you want to revoke this share?")) return;
    fetchJSON(`{{ url_for('revoke_share', share_id=0)[:-1] }}${id}`, { method: "DELETE" })
        .then(() => {
            Toast.show("Share revoked", "success");
            setTimeout(() => window.location.reload(), 600);
        })
        .catch(err => Toast.show(err.message || "Unable to revoke share", "error"));
});
</script>
{% endblock %}
"""

MESSAGES_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Messages · NimbusVault" %}
{% block content %}
<style>
    .message-layout {
        display: grid;
        grid-template-columns: 300px 1fr;
        gap: 1.5rem;
        height: 70vh;
    }
    .conversation-list ul {
        list-style: none;
        padding: 0;
        margin: 0;
    }
    .conversation-list li {
        padding: 1rem;
        border-radius: var(--radius);
        cursor: pointer;
        font-weight: 600;
    }
    .conversation-list li.active {
        background: var(--accent-soft);
        color: var(--accent-strong);
    }
    .chat-surface {
        display: flex;
        flex-direction: column;
        background: var(--surface);
        border-radius: var(--radius-lg);
        overflow: hidden;
    }
    .chat-messages {
        flex: 1;
        padding: 1.5rem;
        overflow-y: auto;
    }
    .chat-compose {
        padding: 1rem;
        border-top: 1px solid var(--border);
    }
    .message-bubble {
        padding: 0.8rem 1rem;
        border-radius: var(--radius-lg);
        margin-bottom: 0.5rem;
        max-width: 80%;
    }
    .message-bubble.self {
        background: var(--accent-gradient);
        color: white;
        margin-left: auto;
    }
    .message-bubble.other {
        background: var(--surface-muted);
    }
</style>
<section class="message-layout">
    <div class="surface">
        <h2 style="margin-bottom:1.5rem;">Conversations</h2>
        <div class="conversation-list">
            <ul id="conversation-users">
                <li data-user="all" class="active">🌐 Everyone</li>
                {% for user in teammates %}
                <li data-user="{{ user['id'] }}">👤 {{ user['username'] }}</li>
                {% endfor %}
            </ul>
        </div>
    </div>
    <div class="chat-surface">
        <div class="chat-messages" id="chat-messages">
            <!-- Messages will be loaded here -->
        </div>
        <div class="chat-compose">
            <form id="chat-form" style="display:flex; gap:1rem;">
                <input type="text" id="chat-text" placeholder="Type a message..." style="flex:1; padding:0.8rem; border-radius:var(--radius); border:1px solid var(--border); background:var(--bg-alt); color:var(--text);">
                <button class="btn btn-primary" type="submit">Send</button>
            </form>
        </div>
    </div>
</section>
{% endblock %}
{% block scripts %}
<script>
// Simplified chat script for brevity
(function() {
    const conversationList = document.getElementById("conversation-users");
    const chatMessages = document.getElementById("chat-messages");
    const chatForm = document.getElementById("chat-form");
    const chatText = document.getElementById("chat-text");
    let currentRecipient = "all";

    function fetchMessages() {
        fetchJSON(`{{ url_for('fetch_messages') }}?recipient=${currentRecipient}`)
            .then(data => {
                chatMessages.innerHTML = '';
                data.messages.forEach(msg => {
                    const bubble = document.createElement('div');
                    bubble.className = `message-bubble ${msg.self ? 'self' : 'other'}`;
                    bubble.textContent = `${msg.sender}: ${msg.body}`;
                    chatMessages.appendChild(bubble);
                });
                chatMessages.scrollTop = chatMessages.scrollHeight;
            });
    }

    conversationList.addEventListener('click', (e) => {
        if (e.target.tagName === 'LI') {
            currentRecipient = e.target.dataset.user;
            conversationList.querySelector('.active').classList.remove('active');
            e.target.classList.add('active');
            fetchMessages();
        }
    });

    chatForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const body = chatText.value.trim();
        if (!body) return;

        const formData = new FormData();
        formData.append('body', body);
        formData.append('recipient', currentRecipient);

        fetch("{{ url_for('send_message') }}", {
            method: 'POST',
            body: formData,
            headers: { "X-Requested-With": "XMLHttpRequest" }
        }).then(() => {
            chatText.value = '';
            fetchMessages();
        });
    });

    fetchMessages();
    setInterval(fetchMessages, 5000);
})();
</script>
{% endblock %}
"""

SETTINGS_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Settings · NimbusVault" %}
{% block content %}
<section class="surface">
    <h1 style="font-size:2rem; font-weight:800; margin-bottom:2rem;">Settings</h1>
    <div class="grid" style="grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 1.5rem;">
        <div class="surface" style="background:var(--surface-muted);">
            <h2 style="margin-bottom:1rem;">Profile</h2>
            <form action="{{ url_for('update_username') }}" method="post">
                <label for="username">Username</label>
                <input id="username" name="username" value="{{ g.user['username'] }}" style="width:100%; padding:0.8rem; border-radius:var(--radius); border:1px solid var(--border); background:var(--bg-alt); color:var(--text); margin-top:0.5rem;">
                <button type="submit" class="btn btn-primary" style="margin-top:1rem;">Save</button>
            </form>
        </div>
        <div class="surface" style="background:var(--surface-muted);">
            <h2 style="margin-bottom:1rem;">Change Password</h2>
            <form action="{{ url_for('update_password') }}" method="post" style="display:grid; gap:1rem;">
                <input type="password" name="current_password" placeholder="Current Password" style="width:100%; padding:0.8rem; border-radius:var(--radius); border:1px solid var(--border); background:var(--bg-alt); color:var(--text);">
                <input type="password" name="new_password" placeholder="New Password" style="width:100%; padding:0.8rem; border-radius:var(--radius); border:1px solid var(--border); background:var(--bg-alt); color:var(--text);">
                <input type="password" name="confirm_password" placeholder="Confirm New Password" style="width:100%; padding:0.8rem; border-radius:var(--radius); border:1px solid var(--border); background:var(--bg-alt); color:var(--text);">
                <button type="submit" class="btn btn-primary">Update Password</button>
            </form>
        </div>
        <div class="surface" style="background:var(--surface-muted);">
            <h2 style="margin-bottom:1rem;">Storage</h2>
            <p>You are using <strong>{{ usage.used|humansize }}</strong> of <strong>{{ usage.quota|humansize if usage.quota else 'Unlimited' }}</strong>.</p>
            <div class="usage-bar" style="height: 12px; background: var(--surface); border-radius: 999px; overflow: hidden; margin-top:1rem;">
                <span style="display:block; height:100%; background: var(--accent-gradient); width: {{ usage.percent }}%;"></span>
            </div>
        </div>
    </div>
</section>
{% endblock %}
"""

ADMIN_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Admin Panel · NimbusVault" %}
{% block content %}
<section class="surface">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:2rem;">
        <h1 style="font-size:2rem; font-weight:800;">Admin Panel</h1>
        {% if g.user['role'] == 'super_admin' %}
        <button class="btn btn-primary" id="add-user-btn">Add User</button>
        {% endif %}
    </div>

    <div style="overflow-x:auto;">
        <table style="width:100%; border-collapse: collapse; text-align:left;">
            <thead>
                <tr style="border-bottom: 1px solid var(--border);">
                    <th style="padding:1rem;">User</th>
                    <th style="padding:1rem;">Role</th>
                    <th style="padding:1rem;">Quota</th>
                    <th style="padding:1rem;">Usage</th>
                    <th style="padding:1rem;">Status</th>
                    <th style="padding:1rem;">Actions</th>
                </tr>
            </thead>
            <tbody>
                {% for user in users %}
                <tr style="border-bottom: 1px solid var(--border);">
                    <td style="padding:1rem;">{{ user['username'] }}</td>
                    <td style="padding:1rem;">{{ user['role'] }}</td>
                    <td style="padding:1rem;">{{ user['quota_mb'] }} GB</td>
                    <td style="padding:1rem;">{{ user['used_bytes']|humansize }}</td>
                    <td style="padding:1rem;">{{ 'Active' if user['is_active'] else 'Inactive' }}</td>
                    <td style="padding:1rem;">
                        {% if g.user['role'] == 'super_admin' and not user['is_super_admin'] %}
                        <button class="btn btn-outline" data-action="role" data-user="{{ user['id'] }}">Role</button>
                        <button class="btn btn-outline" data-action="quota" data-user="{{ user['id'] }}">Quota</button>
                        {% endif %}
                    </td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>
</section>
{% endblock %}
"""

ADMIN_ACTIVITY_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Activity Log · NimbusVault" %}
{% block content %}
<section class="surface">
    <h1 style="font-size:2rem; font-weight:800; margin-bottom:2rem;">Activity Log</h1>
    <div style="overflow-x:auto;">
        <table style="width:100%; border-collapse: collapse; text-align:left;">
            <thead>
                <tr style="border-bottom: 1px solid var(--border);">
                    <th style="padding:1rem;">User</th>
                    <th style="padding:1rem;">Action</th>
                    <th style="padding:1rem;">Details</th>
                    <th style="padding:1rem;">Timestamp</th>
                </tr>
            </thead>
            <tbody>
                {% for audit in audit_trail %}
                <tr style="border-bottom: 1px solid var(--border);">
                    <td style="padding:1rem;">{{ audit['username'] or 'System' }}</td>
                    <td style="padding:1rem;">{{ audit['action'] }}</td>
                    <td style="padding:1rem;">{{ audit['details'] }}</td>
                    <td style="padding:1rem;">{{ audit['created_at']|humandate }}</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>
</section>
{% endblock %}
"""

PREVIEW_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Preview · " ~ file['filename'] %}
{% block content %}
<section class="surface">
    <div style="margin-bottom:2rem;">
        <h1 style="font-size:2rem; font-weight:800;">{{ file['filename'] }}</h1>
        <p class="muted">{{ file['size']|humansize }} · {{ file['mime_type'] or 'Unknown type' }}</p>
        <a class="btn btn-primary" href="{{ url_for('download_file', file_id=file['id']) }}">Download</a>
    </div>
    <div style="background:var(--bg-alt); border-radius:var(--radius-lg); padding:2rem; min-height:400px; display:grid; place-items:center;">
        {% if file['mime_type'] and file['mime_type'].startswith('image/') %}
            <img src="{{ url_for('stream_file_content', file_id=file['id']) }}" alt="{{ file['filename'] }}" style="max-width:100%; border-radius:var(--radius);">
        {% elif file['mime_type'] and file['mime_type'].startswith('video/') %}
            <video controls style="width:100%; border-radius:var(--radius);">
                <source src="{{ url_for('stream_file_content', file_id=file['id']) }}" type="{{ file['mime_type'] }}">
            </video>
        {% else %}
            <p class="muted">Preview not available for this file type.</p>
        {% endif %}
    </div>
</section>
{% endblock %}
"""

GUEST_SHARE_TEMPLATE = r"""
<!DOCTYPE html>
<html lang="en" class="dark">
<head>
    <meta charset="UTF-8">
    <title>Guest Share · NimbusVault</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        :root {
            --bg-dark: #111827;
            --surface-dark: #1f2937;
            --border-dark: #374151;
            --text-dark: #f9fafb;
            --accent-gradient: linear-gradient(135deg, #3b82f6 0%, #8b5cf6 100%);
            --radius: 18px;
        }
        body {
            font-family: 'Inter', sans-serif;
            background: var(--bg-dark);
            color: var(--text-dark);
            display: flex;
            align-items: center;
            justify-content: center;
            min-height: 100vh;
            padding: 2rem;
        }
        .share-container {
            width: min(600px, 90vw);
            background: var(--surface-dark);
            border-radius: var(--radius);
            padding: 2.5rem;
            border: 1px solid var(--border-dark);
        }
        .btn {
            display: block;
            width: 100%;
            padding: 1rem;
            border-radius: var(--radius);
            background: var(--accent-gradient);
            color: white;
            text-align: center;
            font-weight: 600;
            text-decoration: none;
        }
    </style>
</head>
<body>
    <div class="share-container">
        <h1>{{ heading }}</h1>
        <p>Shared by {{ owner_name }}</p>
        {% for item in items %}
        <div style="background:#374151; padding:1.5rem; border-radius:12px; margin-bottom:1rem; display:flex; justify-content:space-between; align-items:center;">
            <span>{{ item['filename'] }} ({{ item['size']|humansize }})</span>
            <a href="{{ url_for('guest_download', token=token, file_id=item['id']) }}" style="padding:0.5rem 1rem; background:var(--accent-gradient); color:white; border-radius:8px; text-decoration:none;">Download</a>
        </div>
        {% endfor %}
    </div>
</body>
</html>
"""

# ------------------------------------------------------------------------------
# Jinja Loader & Filters Registration
# ------------------------------------------------------------------------------

app.jinja_loader = DictLoader({
    "base.html": BASE_TEMPLATE,
    "login.html": LOGIN_TEMPLATE,
    "dashboard.html": DASHBOARD_TEMPLATE,
    "files.html": FILES_TEMPLATE,
    "folder.html": FOLDER_TEMPLATE,
    "shares.html": SHARE_CENTER_TEMPLATE,
    "messages.html": MESSAGES_TEMPLATE,
    "settings.html": SETTINGS_TEMPLATE,
    "admin.html": ADMIN_TEMPLATE,
    "admin_activity.html": ADMIN_ACTIVITY_TEMPLATE,
    "preview.html": PREVIEW_TEMPLATE,
    "guest_share.html": GUEST_SHARE_TEMPLATE,
})

def humansize(value):
    if value is None:
        return "—"
    value = float(value)
    if value < 1024:
        return f"{value:.0f} B"
    for unit in ["KB", "MB", "GB", "TB", "PB"]:
        value /= 1024.0
        if value < 1024.0:
            return f"{value:.1f} {unit}"
    return f"{value:.1f} EB"

def humandate(value):
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(value)
    except Exception:
        return value
    return dt.strftime("%b %d, %Y · %H:%M")

app.jinja_env.filters["humansize"] = humansize
app.jinja_env.filters["humandate"] = humandate

# ------------------------------------------------------------------------------
# Utilities
# ------------------------------------------------------------------------------

FILENAME_PATTERN = re.compile(r"[^\w\s.\-()@]")

def normalize_filename(raw_name):
    if not raw_name:
        return None
    name = raw_name.replace("\\\\", "/").split("/")[-1]
    name = name.strip().replace("\x00", "")
    name = name.replace("..", ".")
    name = FILENAME_PATTERN.sub("", name)
    name = re.sub(r"\s+", " ", name)
    name = name.strip(". ").strip()
    if not name:
        return None
    return name[:180]

def normalize_folder_name(raw_name):
    if not raw_name:
        return None
    name = raw_name.strip().replace("\\\\", " ").replace("/", " ")
    name = name.replace("\x00", "")
    name = FILENAME_PATTERN.sub("", name)
    name = re.sub(r"\s+", " ", name)
    name = name.strip(". ").strip()
    if not name:
        return None
    return name[:80]

def schedule_usage_refresh(user_id):
    if user_id:
        executor.submit(update_storage_usage, user_id)

def safe_join_path(base_path: Path, relative_segments):
    current = base_path
    for segment in relative_segments:
        safe_segment = normalize_folder_name(segment)
        if not safe_segment:
            continue
        current = current / safe_segment
    return current

def generate_qr_code(text):
    qr = qrcode.QRCode(version=1, box_size=10, border=4)
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    img_buffer = io.BytesIO()
    img.save(img_buffer, format="PNG")
    img_buffer.seek(0)

    qr_base64 = base64.b64encode(img_buffer.getvalue()).decode()
    return f"data:image/png;base64,{qr_base64}"

# ------------------------------------------------------------------------------
# Database Helpers
# ------------------------------------------------------------------------------

def get_db():
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        g.db = conn
    return g.db

@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    cursor = conn.cursor()

    cursor.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('super_admin','admin','user')),
        quota_mb INTEGER DEFAULT 20,
        used_bytes INTEGER DEFAULT 0,
        profile_pic TEXT,
        is_active INTEGER DEFAULT 1,
        is_super_admin INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS folders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_id INTEGER,
        name TEXT NOT NULL,
        parent_id INTEGER,
        visibility TEXT NOT NULL CHECK(visibility IN ('private','shared','global')),
        path TEXT NOT NULL,
        is_root INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        FOREIGN KEY(owner_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_id INTEGER NOT NULL,
        folder_id INTEGER,
        filename TEXT NOT NULL,
        filepath TEXT NOT NULL,
        size INTEGER NOT NULL,
        visibility TEXT NOT NULL CHECK(visibility IN ('private','shared','global')),
        mime_type TEXT,
        checksum TEXT,
        locked INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(owner_id) REFERENCES users(id),
        FOREIGN KEY(folder_id) REFERENCES folders(id)
    );

    CREATE TABLE IF NOT EXISTS shared_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_type TEXT NOT NULL CHECK(item_type IN ('file','folder')),
        item_id INTEGER NOT NULL,
        owner_id INTEGER NOT NULL,
        shared_with_user INTEGER,
        share_type TEXT NOT NULL CHECK(share_type IN ('mention','guest')),
        can_edit INTEGER DEFAULT 0,
        token TEXT UNIQUE,
        password_hash TEXT,
        access_mode TEXT NOT NULL DEFAULT 'download',
        expires_at TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(owner_id) REFERENCES users(id),
        FOREIGN KEY(shared_with_user) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_id INTEGER NOT NULL,
        recipient_id INTEGER,
        body TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(sender_id) REFERENCES users(id),
        FOREIGN KEY(recipient_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS message_attachments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        message_id INTEGER NOT NULL,
        filename TEXT NOT NULL,
        filepath TEXT NOT NULL,
        mime_type TEXT,
        size INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(message_id) REFERENCES messages(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS downloads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_id INTEGER NOT NULL,
        user_id INTEGER,
        guest_token TEXT,
        ip TEXT,
        user_agent TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(file_id) REFERENCES files(id),
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS logins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        ip TEXT,
        user_agent TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT NOT NULL,
        details TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS zip_packages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        token TEXT UNIQUE NOT NULL,
        filepath TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    """)

    columns = {col["name"] for col in cursor.execute("PRAGMA table_info(shared_items)").fetchall()}
    if "password_hash" not in columns:
        cursor.execute("ALTER TABLE shared_items ADD COLUMN password_hash TEXT")

    rel_path = str(GLOBAL_SHARED_DIR.relative_to(STORAGE_DIR))
    cursor.execute("SELECT id FROM folders WHERE visibility='global' AND is_root=1")
    if not cursor.fetchone():
        now = datetime.utcnow().isoformat()
        cursor.execute("""
            INSERT INTO folders (owner_id, name, parent_id, visibility, path, is_root, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (None, "Shared Folder", None, "global", rel_path, 1, now))

    conn.commit()
    conn.close()

def ensure_super_admin():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT id, username FROM users WHERE role='super_admin' AND is_super_admin=1")
    if cursor.fetchone():
        conn.close()
        return
    print("⚙️  NimbusVault bootstrap: no Super Admin found.")
    while True:
        username = input("Enter Super Admin username: ").strip()
        if not username:
            print("Username is required.")
            continue
        cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            print("Username already exists. Choose a different one.")
            continue
        password = getpass("Enter Super Admin password: ").strip()
        confirm = getpass("Confirm password: ").strip()
        if not password:
            print("Password cannot be empty.")
            continue
        if password != confirm:
            print("Passwords do not match.")
            continue
        now = datetime.utcnow().isoformat()
        password_hash = generate_password_hash(password)
        cursor.execute("""
            INSERT INTO users (username, password_hash, role, quota_mb, used_bytes, is_super_admin, created_at, updated_at)
            VALUES (?, ?, 'super_admin', ?, 0, 1, ?, ?)
        """, (username, password_hash, 1024, now, now))
        conn.commit()
        super_admin_id = cursor.lastrowid
        conn.close()
        create_user_folders(super_admin_id)
        print(f"✅ Super Admin '{username}' created successfully.")
        break

def create_user_folders(user_id):
    user_dir = STORAGE_DIR / f"user_{user_id}"
    private_dir = user_dir / "private"
    shared_dir = user_dir / "shared"
    user_dir.mkdir(exist_ok=True)
    private_dir.mkdir(exist_ok=True)
    shared_dir.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    now = datetime.utcnow().isoformat()

    def ensure_folder(name, visibility, path):
        cursor.execute("""
            SELECT id FROM folders
            WHERE owner_id = ? AND visibility = ? AND is_root = 1
        """, (user_id, visibility))
        if cursor.fetchone():
            return
        cursor.execute("""
            INSERT INTO folders (owner_id, name, parent_id, visibility, path, is_root, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
        """, (user_id, name, None, visibility, path, now))

    priv_rel = str(private_dir.relative_to(STORAGE_DIR))
    shared_rel = str(shared_dir.relative_to(STORAGE_DIR))
    ensure_folder("My Files", "private", priv_rel)
    ensure_folder("Legacy Shared", "shared", shared_rel)
    conn.commit()
    conn.close()

def get_user_by_id(user_id):
    return get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

def log_audit(user_id, action, details=None):
    db = get_db()
    db.execute("""
        INSERT INTO audit_log (user_id, action, details, created_at)
        VALUES (?, ?, ?, ?)
    """, (user_id, action, details, datetime.utcnow().isoformat()))
    db.commit()

def update_storage_usage(user_id):
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    cursor = db.cursor()
    cursor.execute("SELECT filepath, size FROM files WHERE owner_id = ?", (user_id,))
    total = sum(row["size"] or 0 for row in cursor.fetchall())
    cursor.execute("UPDATE users SET used_bytes = ?, updated_at = ? WHERE id = ?",
                   (total, datetime.utcnow().isoformat(), user_id))
    db.commit()
    db.close()

def folder_full_path(folder_row):
    rel = folder_row["path"]
    return STORAGE_DIR / rel

def file_full_path(file_row):
    rel = file_row["filepath"]
    return STORAGE_DIR / rel

def get_root_folder(user_id, visibility):
    return get_db().execute("""
        SELECT * FROM folders WHERE owner_id = ? AND visibility = ? AND is_root = 1
    """, (user_id, visibility)).fetchone()

def get_global_root():
    return get_db().execute("""
        SELECT * FROM folders WHERE visibility = 'global' AND is_root = 1
    """).fetchone()

def fetch_folder(folder_id):
    return get_db().execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()

def fetch_file(file_id):
    return get_db().execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()

def has_user_access_to_file(user, file_row):
    if not user or not file_row:
        return False
    if user["role"] == "super_admin":
        return True
    if file_row["owner_id"] == user["id"]:
        return True
    if file_row["visibility"] == "global":
        return True
    if file_row["visibility"] == "shared":
        share = get_db().execute("""
            SELECT 1 FROM shared_items
            WHERE item_type='file' AND item_id=? AND share_type='mention' AND shared_with_user=?
        """, (file_row["id"], user["id"])).fetchone()
        if share:
            return True
        folder_id = file_row["folder_id"]
        while folder_id:
            share = get_db().execute("""
                SELECT 1 FROM shared_items
                WHERE item_type='folder' AND item_id=? AND share_type='mention' AND shared_with_user=?
            """, (folder_id, user["id"])).fetchone()
            if share:
                return True
            parent = get_db().execute("SELECT parent_id FROM folders WHERE id = ?", (folder_id,)).fetchone()
            folder_id = parent["parent_id"] if parent else None
    return False

def has_user_write_access_to_folder(user, folder_row):
    if not user or not folder_row:
        return False
    if user["role"] == "super_admin":
        return True
    if folder_row["owner_id"] == user["id"]:
        return True
    if folder_row["visibility"] == "global" and user["role"] in ("admin",):
        return True
    share = get_db().execute("""
        SELECT can_edit FROM shared_items
        WHERE item_type='folder' AND item_id=? AND shared_with_user=? AND share_type='mention'
    """, (folder_row["id"], user["id"])).fetchone()
    if share and share["can_edit"]:
        return True
    return False

def generate_guest_token():
    token = secrets.token_urlsafe(12).replace("-", "").replace("_", "")
    return token[:MAX_GUEST_TOKEN_LENGTH]

def generate_random_password(length=12):
    chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789!@#$%"
    return ''.join(secrets.choice(chars) for _ in range(length))

def calculate_checksum(path, file_id):
    hash_obj = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                hash_obj.update(chunk)
        checksum = hash_obj.hexdigest()
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE files SET checksum = ? WHERE id = ?", (checksum, file_id))
        conn.commit()
        conn.close()
    except FileNotFoundError:
        pass

def build_breadcrumbs(folder):
    crumbs = []
    current = folder
    while current:
        if current["is_root"]:
            name = "Shared Folder" if current["visibility"] == "global" else "My Files"
            url = url_for('files', scope='shared' if current["visibility"] == "global" else 'personal')
        else:
            name = current["name"]
            url = url_for('view_folder', folder_id=current["id"])
        crumbs.append({"name": name, "url": url if current != folder else None})
        parent_id = current["parent_id"]
        current = fetch_folder(parent_id) if parent_id else None
    crumbs.reverse()
    return crumbs

def enrich_folder_rows(rows, user):
    enriched = []
    for row in rows:
        can_manage = user["role"] == "super_admin" or (row["owner_id"] == user["id"])
        can_share = can_manage
        can_rename = can_manage
        can_delete = can_manage
        if row["visibility"] == "global" and user["role"] != "super_admin" and row["owner_id"] != user["id"]:
            can_share = user["role"] in ("admin",)
            can_rename = False
            can_delete = False
        enriched.append({
            "id": row["id"],
            "name": row["name"],
            "owner_name": row["owner_name"],
            "folder_count": row["folder_count"],
            "file_count": row["file_count"],
            "updated_at": row["created_at"],
            "can_share": can_share,
            "can_rename": can_rename,
            "can_delete": can_delete and not row["is_root"],
        })
    return enriched

def enrich_file_rows(rows, user, show_owner=False):
    enriched = []
    for row in rows:
        can_manage = user["role"] == "super_admin" or (row["owner_id"] == user["id"])
        can_share = can_manage
        can_rename = can_manage
        can_delete = can_manage and not row["locked"]
        if row["visibility"] == "global" and user["role"] != "super_admin" and row["owner_id"] != user["id"]:
            if user["role"] == "admin":
                can_share = True
            else:
                can_share = False
            can_rename = False
            can_delete = False
        enriched.append({
            "id": row["id"],
            "filename": row["filename"],
            "size": row["size"],
            "created_at": row["created_at"],
            "download_count": row["download_count"],
            "owner_name": row["owner_name"] if show_owner else None,
            "mime_type": row["mime_type"],
            "can_share": can_share,
            "can_rename": can_rename,
            "can_delete": can_delete,
        })
    return enriched

def ensure_child_folder(parent_folder, child_name, owner_id):
    db = get_db()
    child = db.execute("""
        SELECT * FROM folders WHERE parent_id=? AND name=?
    """, (parent_folder["id"], child_name)).fetchone()
    if child:
        return child
    new_path = folder_full_path(parent_folder) / child_name
    new_path.mkdir(parents=True, exist_ok=True)
    rel_path = str(new_path.relative_to(STORAGE_DIR))
    now = datetime.utcnow().isoformat()
    db.execute("""
        INSERT INTO folders (owner_id, name, parent_id, visibility, path, is_root, created_at)
        VALUES (?, ?, ?, ?, ?, 0, ?)
    """, (owner_id, child_name, parent_folder["id"], parent_folder["visibility"], rel_path, now))
    db.commit()
    return db.execute("SELECT * FROM folders WHERE id = last_insert_rowid()").fetchone()

def ensure_folder_hierarchy(target_folder, relative_path, owner_id):
    if not relative_path:
        return target_folder
    parts = [part for part in Path(relative_path).parts if part]
    if not parts:
        return target_folder
    folder_parts = parts[:-1] if "." in parts[-1] else parts
    current = target_folder
    for part in folder_parts:
        name = normalize_folder_name(part)
        if not name:
            continue
        current = ensure_child_folder(current, name, owner_id)
    return current

def purge_folder_contents(folder_row, include_root=False):
    db = get_db()
    folder_queue = [folder_row["id"]]
    visited = set()
    while folder_queue:
        current_id = folder_queue.pop()
        if current_id in visited:
            continue
        visited.add(current_id)
        files = db.execute("SELECT * FROM files WHERE folder_id=?", (current_id,)).fetchall()
        for file in files:
            path = file_full_path(file)
            if path.exists():
                try:
                    path.unlink()
                except Exception:
                    pass
            db.execute("DELETE FROM files WHERE id=?", (file["id"],))
            db.execute("DELETE FROM shared_items WHERE item_type='file' AND item_id=?", (file["id"],))
        children = db.execute("SELECT * FROM folders WHERE parent_id=?", (current_id,)).fetchall()
        for child in children:
            folder_queue.append(child["id"])
        db.execute("DELETE FROM shared_items WHERE item_type='folder' AND item_id=?", (current_id,))
    if include_root:
        base_path = folder_full_path(folder_row)
        if base_path.exists():
            for sub in sorted(base_path.glob("**/*"), key=lambda p: len(str(p)), reverse=True):
                try:
                    if sub.is_file():
                        sub.unlink()
                    else:
                        sub.rmdir()
                except Exception:
                    pass
            try:
                base_path.rmdir()
            except Exception:
                pass
        db.execute("DELETE FROM folders WHERE id=?", (folder_row["id"],))
    else:
        for child in db.execute("SELECT id FROM folders WHERE parent_id=?", (folder_row["id"],)).fetchall():
            child_folder = fetch_folder(child["id"])
            if child_folder:
                purge_folder_contents(child_folder, include_root=True)
    db.commit()

def cleanup_zip_packages():
    db = get_db()
    cutoff = (datetime.utcnow() - timedelta(hours=12)).isoformat()
    expired = db.execute("SELECT * FROM zip_packages WHERE created_at <= ?", (cutoff,)).fetchall()
    for package in expired:
        path = Path(package["filepath"])
        if path.exists():
            try:
                path.unlink()
            except Exception:
                pass
        db.execute("DELETE FROM zip_packages WHERE id=?", (package["id"],))
    db.commit()

def collect_files_for_zip(items, user):
    db = get_db()
    files_to_zip = []
    for entry in items:
        item_type = entry["type"]
        item_id = int(entry["id"])
        if item_type == "file":
            file_row = fetch_file(item_id)
            if not file_row or not has_user_access_to_file(user, file_row):
                raise PermissionError("Access denied to file selection.")
            path = file_full_path(file_row)
            if path.exists():
                files_to_zip.append((path, file_row["filename"]))
        elif item_type == "folder":
            folder = fetch_folder(item_id)
            if not folder or (folder["owner_id"] != user["id"] and user["role"] not in ("admin", "super_admin") and folder["visibility"] != "global"):
                raise PermissionError("Access denied to folder selection.")
            base_path = folder_full_path(folder)
            if base_path.exists():
                for file_row in db.execute("SELECT * FROM files WHERE folder_id=?", (folder["id"],)).fetchall():
                    fpath = file_full_path(file_row)
                    if not fpath.exists():
                        continue
                    arc_name = Path(folder["name"]) / file_row["filename"]
                    files_to_zip.append((fpath, arc_name.as_posix()))
                children = db.execute("SELECT id FROM folders WHERE parent_id=?", (folder["id"],)).fetchall()
                for child in children:
                    child_items = collect_files_for_zip([{"type": "folder", "id": child["id"]}], user)
                    for cpath, cname in child_items:
                        arc = Path(folder["name"]) / cname
                        files_to_zip.append((cpath, arc.as_posix()))
        else:
            raise ValueError("Invalid selection type")
    return files_to_zip

def get_share_for_token(token):
    return get_db().execute("SELECT * FROM shared_items WHERE token=? AND share_type='guest'", (token,)).fetchone()

# ------------------------------------------------------------------------------
# Authentication & User Context
# ------------------------------------------------------------------------------

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = g.get("user")
            if not user or user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator

@app.before_request
def load_logged_in_user():
    user_id = session.get("user_id")
    if not user_id:
        g.user = None
        return
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user and user["is_active"]:
        g.user = user
    else:
        g.user = None
        session.clear()
    cleanup_zip_packages()

# ------------------------------------------------------------------------------
# Routes - Authentication
# ------------------------------------------------------------------------------

@app.route("/", methods=["GET"])
def index():
    if g.user:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid credentials", "error")
            return render_template("login.html", body_class="auth-page")
        if not user["is_active"]:
            flash("Account is disabled. Contact administrator.", "error")
            return render_template("login.html", body_class="auth-page")
        session["user_id"] = user["id"]
        db.execute("""
            INSERT INTO logins (user_id, ip, user_agent, created_at)
            VALUES (?, ?, ?, ?)
        """, (user["id"], request.remote_addr, request.user_agent.string[:512],
              datetime.utcnow().isoformat()))
        db.commit()
        return redirect(url_for("dashboard"))
    return render_template("login.html", body_class="auth-page")

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))

# ------------------------------------------------------------------------------
# Routes - Dashboard
# ------------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    user = g.user

    params = []
    visibility_filter = ""
    if user["role"] != "super_admin":
        visibility_filter = "WHERE owner_id = ?"
        params.append(user["id"])

    total_files = db.execute(f"SELECT COUNT(*) FROM files {visibility_filter}", params).fetchone()[0]
    storage_used = user["used_bytes"] if user["role"] != "super_admin" else \
        db.execute("SELECT IFNULL(SUM(size),0) FROM files").fetchone()[0]
    quota_bytes = user["quota_mb"] * 1024 * 1024 * 1024 if user["quota_mb"] else None
    usage_percent = min(100, round((storage_used / quota_bytes) * 100, 2)) if quota_bytes else 0

    private_storage = db.execute("""
        SELECT IFNULL(SUM(size),0) FROM files
        WHERE visibility='private' AND owner_id=?
    """, (user["id"],)).fetchone()[0]
    shared_storage = db.execute("""
        SELECT IFNULL(SUM(size),0) FROM files
        WHERE visibility='global'
    """).fetchone()[0]
    global_storage = shared_storage
    global_usage_percent = min(100, round((global_storage / (200 * 1024 * 1024 * 1024)) * 100, 2))

    share_counts = db.execute("""
        SELECT
            SUM(CASE WHEN share_type='guest' THEN 1 ELSE 0 END) AS guest_shares,
            SUM(CASE WHEN share_type='mention' THEN 1 ELSE 0 END) AS mention_shares
        FROM shared_items
        WHERE owner_id = ?
    """, (user["id"],)).fetchone()
    guest_shares = share_counts["guest_shares"] or 0
    mention_shares = share_counts["mention_shares"] or 0

    recent_uploads = db.execute("""
        SELECT f.*, u.username AS owner_name
        FROM files f
        JOIN users u ON u.id = f.owner_id
        {}
        ORDER BY f.created_at DESC
        LIMIT 10
    """.format("WHERE f.owner_id=?" if user["role"] != "super_admin" else ""),
                                 (user["id"],) if user["role"] != "super_admin" else ()).fetchall()

    top_downloads = db.execute("""
        SELECT f.*, IFNULL(dl.cnt,0) AS download_count, u.username AS owner_name
        FROM files f
        LEFT JOIN (
            SELECT file_id, COUNT(*) AS cnt FROM downloads GROUP BY file_id
        ) dl ON dl.file_id = f.id
        JOIN users u ON u.id = f.owner_id
        {}
        GROUP BY f.id
        ORDER BY download_count DESC, f.created_at DESC
        LIMIT 10
    """.format("WHERE f.owner_id=?" if user["role"] != "super_admin" else ""),
                               (user["id"],) if user["role"] != "super_admin" else ()).fetchall()

    seven_days_ago = (datetime.utcnow() - timedelta(days=7)).isoformat()

    stats = {
        "total_files": total_files,
        "storage_used": storage_used,
        "quota": quota_bytes,
        "usage_percent": usage_percent,
        "active_shares": guest_shares + mention_shares,
        "guest_shares": guest_shares,
        "mention_shares": mention_shares,
        "private_storage": private_storage,
        "shared_storage": shared_storage,
        "global_storage": global_storage,
        "global_usage_percent": global_usage_percent,
        "recents": {
            "shared_with_me": db.execute("""
                SELECT COUNT(*) FROM shared_items
                WHERE share_type='mention' AND shared_with_user=?
            """, (user["id"],)).fetchone()[0],
            "shared_by_me": db.execute("""
                SELECT COUNT(*) FROM shared_items
                WHERE owner_id=?
            """, (user["id"],)).fetchone()[0],
            "guest_downloads": db.execute("""
                SELECT COUNT(*) FROM downloads
                WHERE guest_token IS NOT NULL
                AND created_at >= ?
            """, (seven_days_ago,)).fetchone()[0],
            "messages_sent": db.execute("""
                SELECT COUNT(*) FROM messages
                WHERE sender_id=? OR (recipient_id=?)
            """, (user["id"], user["id"])).fetchone()[0],
        }
    }
    return render_template("dashboard.html",
                           active_page="dashboard",
                           stats=stats,
                           recent_uploads=recent_uploads,
                           top_downloads=top_downloads)

# ------------------------------------------------------------------------------
# Routes - File Management
# ------------------------------------------------------------------------------

@app.route("/files/<scope>")
@login_required
def files(scope):
    user = g.user
    db = get_db()

    if scope not in ("personal", "shared"):
        return redirect(url_for("files", scope="personal"))

    show_owner = scope == "shared"

    if scope == "personal":
        root = get_root_folder(user["id"], "private")
        heading = "My Files"
        subheading = "Your private workspace. Organise everything effortlessly."
    else:
        root = get_global_root()
        heading = "Shared Folder"
        subheading = "Collaborative space for your organisation."
    if not root:
        abort(404)

    folders = db.execute("""
        SELECT fol.*,
               u.username AS owner_name,
               (SELECT COUNT(*) FROM folders WHERE parent_id=fol.id) AS folder_count,
               (SELECT COUNT(*) FROM files WHERE folder_id=fol.id) AS file_count
        FROM folders fol
        LEFT JOIN users u ON u.id = fol.owner_id
        WHERE fol.parent_id = ?
        ORDER BY fol.created_at DESC
    """, (root["id"],)).fetchall()

    files_rows = db.execute("""
        SELECT f.*, IFNULL(dl.cnt,0) AS download_count, u.username AS owner_name
        FROM files f
        LEFT JOIN (
            SELECT file_id, COUNT(*) AS cnt FROM downloads GROUP BY file_id
        ) dl ON dl.file_id = f.id
        JOIN users u ON u.id = f.owner_id
        WHERE f.folder_id = ?
        ORDER BY f.created_at DESC
    """, (root["id"],)).fetchall()

    can_upload = has_user_write_access_to_folder(user, root)
    can_create = can_upload

    shareable_users = db.execute("""
        SELECT id, username, role FROM users
        WHERE id != ? AND is_active=1
        ORDER BY username
    """, (user["id"],)).fetchall()

    folders_payload = enrich_folder_rows(folders, user)
    files_payload = enrich_file_rows(files_rows, user, show_owner=show_owner)

    return render_template("files.html",
                           active_page="my-files" if scope == "personal" else "shared-folder",
                           scope=scope,
                           heading=heading,
                           subheading=subheading,
                           target_folder=root,
                           folders=folders_payload,
                           files=files_payload,
                           can_upload=can_upload,
                           can_create_folder=can_create,
                           shareable_users=shareable_users,
                           show_owner=show_owner)

@app.route("/folders/<int:folder_id>")
@login_required
def view_folder(folder_id):
    user = g.user
    folder = fetch_folder(folder_id)
    if not folder:
        abort(404)

    if folder["visibility"] == "private" and folder["owner_id"] != user["id"] and user["role"] != "super_admin":
        share = get_db().execute("""
            SELECT 1 FROM shared_items
            WHERE item_type='folder' AND item_id=? AND share_type='mention' AND shared_with_user=?
        """, (folder_id, user["id"])).fetchone()
        if not share:
            abort(403)

    db = get_db()
    child_folders = db.execute("""
        SELECT fol.*,
               u.username AS owner_name,
               (SELECT COUNT(*) FROM folders WHERE parent_id=fol.id) AS folder_count,
               (SELECT COUNT(*) FROM files WHERE folder_id=fol.id) AS file_count
        FROM folders fol
        LEFT JOIN users u ON u.id = fol.owner_id
        WHERE fol.parent_id = ?
        ORDER BY fol.created_at DESC
    """, (folder_id,)).fetchall()

    files_rows = db.execute("""
        SELECT f.*, IFNULL(dl.cnt,0) AS download_count, u.username AS owner_name
        FROM files f
        LEFT JOIN (
            SELECT file_id, COUNT(*) AS cnt FROM downloads GROUP BY file_id
        ) dl ON dl.file_id = f.id
        JOIN users u ON u.id = f.owner_id
        WHERE f.folder_id = ?
        ORDER BY f.created_at DESC
    """, (folder_id,)).fetchall()

    can_upload = has_user_write_access_to_folder(user, folder)

    shareable_users = db.execute("""
        SELECT id, username FROM users
        WHERE id != ? AND is_active=1
        ORDER BY username
    """, (user["id"],)).fetchall()

    show_owner = folder["visibility"] == "global"
    folders_payload = enrich_folder_rows(child_folders, user)
    files_payload = enrich_file_rows(files_rows, user, show_owner=show_owner)
    breadcrumbs = build_breadcrumbs(folder)

    description = "Private subfolder visible only to you."
    if folder["visibility"] == "global":
        description = "Shared workspace. Everyone can view; only owners, Admins, or Super Admins can manage."
    elif folder["visibility"] == "shared":
        description = "Legacy shared folder. Consider migrating items into the Shared Folder."

    return render_template("folder.html",
                           active_page="shared-folder" if folder["visibility"] == "global" else "my-files",
                           folder=folder,
                           folders=folders_payload,
                           files=files_payload,
                           can_upload=can_upload,
                           shareable_users=shareable_users,
                           folder_description=description,
                           breadcrumbs=breadcrumbs,
                           show_owner=show_owner)

@app.route("/api/metrics")
@login_required
def folder_metrics():
    folder_id = request.args.get("folder_id", type=int)
    if not folder_id:
        abort(400)
    folder = fetch_folder(folder_id)
    if not folder:
        abort(404)
    user = g.user
    if folder["visibility"] == "private" and user["role"] != "super_admin" and folder["owner_id"] != user["id"]:
        abort(403)

    db = get_db()
    files = db.execute("SELECT COUNT(*) FROM files WHERE folder_id=?", (folder_id,)).fetchone()[0]
    folders = db.execute("SELECT COUNT(*) FROM folders WHERE parent_id=?", (folder_id,)).fetchone()[0]
    size = db.execute("SELECT IFNULL(SUM(size),0) FROM files WHERE folder_id=?", (folder_id,)).fetchone()[0]
    return jsonify({
        "files": files,
        "folders": folders,
        "size": size,
    })

@app.route("/api/upload", methods=["POST"])
@login_required
def upload_files():
    user = g.user
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "Empty filename"}), 400

    folder_id = request.form.get("target_folder_id")
    db = get_db()
    target_folder = None
    if folder_id:
        target_folder = db.execute("SELECT * FROM folders WHERE id=?", (folder_id,)).fetchone()
    if not target_folder:
        target_folder = get_root_folder(user["id"], "private")
    if not has_user_write_access_to_folder(user, target_folder):
        return jsonify({"error": "Permission denied"}), 403

    relative_path = request.form.get("relative_path", "")
    working_folder = target_folder
    file_name = file.filename
    if relative_path:
        normalized_parts = [part for part in Path(relative_path).parts if part]
        if normalized_parts:
            if len(normalized_parts) > 1:
                working_folder = ensure_folder_hierarchy(target_folder, relative_path, user["id"])
            file_name = normalized_parts[-1]

    filename = normalize_filename(file_name)
    if not filename:
        return jsonify({"error": "Invalid filename"}), 400
    folder_path = folder_full_path(working_folder)
    folder_path.mkdir(parents=True, exist_ok=True)
    dest_path = folder_path / filename

    counter = 1
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    while dest_path.exists():
        dest_path = folder_path / f"{stem} ({counter}){suffix}"
        counter += 1

    quota_bytes = user["quota_mb"] * 1024 * 1024 * 1024 if user["quota_mb"] else None
    if user["role"] not in ("admin", "super_admin"):
        projected = user["used_bytes"] + (file.content_length or 0)
        if quota_bytes and projected > quota_bytes:
            return jsonify({"error": "Quota exceeded"}), 403

    file_size = 0
    with dest_path.open("wb") as f_out:
        while True:
            chunk = file.stream.read(UPLOAD_CHUNK_SIZE)
            if not chunk:
                break
            f_out.write(chunk)
            file_size += len(chunk)

    visibility = working_folder["visibility"]

    now = datetime.utcnow().isoformat()
    rel_path = str(dest_path.relative_to(STORAGE_DIR))
    db.execute("""
        INSERT INTO files (owner_id, folder_id, filename, filepath, size, visibility, mime_type, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (user["id"], working_folder["id"], dest_path.name, rel_path, file_size, visibility,
          mimetypes.guess_type(dest_path.name)[0], now, now))
    if user["role"] not in ("admin", "super_admin"):
        db.execute("UPDATE users SET used_bytes = used_bytes + ?, updated_at=? WHERE id=?",
                   (file_size, now, user["id"]))
    db.commit()

    file_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
    executor.submit(calculate_checksum, dest_path, file_id)
    schedule_usage_refresh(user["id"])
    log_audit(user["id"], "upload", f"Uploaded '{dest_path.name}' to {visibility} space")
    return jsonify({"message": "Uploaded", "file_id": file_id})

@app.route("/api/create-folder", methods=["POST"])
@login_required
def create_folder():
    user = g.user
    parent_id = request.form.get("parent_id")
    name = normalize_folder_name(request.form.get("name"))
    if not name:
        return jsonify({"error": "Folder name required"}), 400

    db = get_db()
    parent = db.execute("SELECT * FROM folders WHERE id=?", (parent_id,)).fetchone()
    if not parent:
        return jsonify({"error": "Parent folder not found"}), 404
    if not has_user_write_access_to_folder(user, parent):
        return jsonify({"error": "Permission denied"}), 403

    parent_path = folder_full_path(parent)
    parent_path.mkdir(parents=True, exist_ok=True)
    new_path = parent_path / name
    counter = 1
    while new_path.exists():
        new_path = parent_path / f"{name} ({counter})"
        counter += 1
    new_path.mkdir(parents=True, exist_ok=True)
    rel_path = str(new_path.relative_to(STORAGE_DIR))

    now = datetime.utcnow().isoformat()
    db.execute("""
        INSERT INTO folders (owner_id, name, parent_id, visibility, path, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (user["id"], new_path.name, parent["id"], parent["visibility"], rel_path, now))
    db.commit()
    log_audit(user["id"], "create_folder", f"Created folder '{new_path.name}'")
    return jsonify({"message": "Folder created"})

@app.route("/api/files/<int:file_id>", methods=["DELETE"])
@login_required
def delete_file(file_id):
    user = g.user
    db = get_db()
    file = fetch_file(file_id)
    if not file:
        return jsonify({"error": "File not found"}), 404
    if user["role"] != "super_admin" and file["owner_id"] != user["id"] and user["role"] != "admin":
        return jsonify({"error": "Cannot delete this file"}), 403
    path = file_full_path(file)
    if path.exists():
        try:
            path.unlink()
        except Exception:
            pass
    db.execute("DELETE FROM files WHERE id=?", (file_id,))
    db.execute("DELETE FROM shared_items WHERE item_type='file' AND item_id=?", (file_id,))
    db.execute("UPDATE users SET used_bytes = MAX(used_bytes - ?, 0), updated_at=? WHERE id=?",
               (file["size"], datetime.utcnow().isoformat(), file["owner_id"]))
    db.commit()
    schedule_usage_refresh(file["owner_id"])
    log_audit(user["id"], "delete_file", f"Deleted '{file['filename']}'")
    return jsonify({"message": "Deleted"})

@app.route("/api/folders/<int:folder_id>", methods=["DELETE"])
@login_required
def delete_folder(folder_id):
    user = g.user
    db = get_db()
    folder = fetch_folder(folder_id)
    if not folder:
        return jsonify({"error": "Folder not found"}), 404
    if folder["is_root"]:
        return jsonify({"error": "Cannot delete root folders"}), 403
    if folder["visibility"] == "global" and user["role"] not in ("super_admin", "admin") and folder["owner_id"] != user["id"]:
        return jsonify({"error": "Only owner or admin can delete this folder"}), 403
    if user["role"] not in ("super_admin", "admin") and folder["owner_id"] != user["id"]:
        return jsonify({"error": "Permission denied"}), 403

    purge_folder_contents(folder, include_root=True)
    db.commit()
    schedule_usage_refresh(folder["owner_id"] or user["id"])
    log_audit(user["id"], "delete_folder", f"Removed folder '{folder['name']}'")
    return jsonify({"message": "Folder deleted"})

@app.route("/api/files/<int:file_id>/rename", methods=["PATCH"])
@login_required
def rename_file(file_id):
    user = g.user
    data = request.get_json(force=True)
    new_name = normalize_filename(data.get("name"))
    if not new_name:
        return jsonify({"error": "Invalid filename"}), 400
    db = get_db()
    file = fetch_file(file_id)
    if not file:
        return jsonify({"error": "File not found"}), 404
    if user["role"] not in ("super_admin", "admin") and file["owner_id"] != user["id"]:
        return jsonify({"error": "Cannot rename this file"}), 403

    old_path = file_full_path(file)
    if not old_path.exists():
        return jsonify({"error": "File missing on disk"}), 404

    if "." not in new_name:
        old_ext = old_path.suffix
        if old_ext:
            new_name = f"{new_name}{old_ext}"

    destination = old_path.with_name(new_name)
    counter = 1
    while destination.exists():
        stem = Path(new_name).stem
        suffix = Path(new_name).suffix
        destination = old_path.with_name(f"{stem} ({counter}){suffix}")
        counter += 1

    destination_parent = destination.parent
    destination_parent.mkdir(parents=True, exist_ok=True)
    old_path.rename(destination)

    rel_path = str(destination.relative_to(STORAGE_DIR))
    now = datetime.utcnow().isoformat()
    db.execute("""
        UPDATE files
        SET filename=?, filepath=?, updated_at=?
        WHERE id=?
    """, (destination.name, rel_path, now, file_id))
    db.commit()

    log_audit(user["id"], "rename_file", f"Renamed file to '{destination.name}'")
    return jsonify({"message": "Renamed"})

@app.route("/api/folders/<int:folder_id>/rename", methods=["PATCH"])
@login_required
def rename_folder(folder_id):
    user = g.user
    data = request.get_json(force=True)
    new_name = normalize_folder_name(data.get("name"))
    if not new_name:
        return jsonify({"error": "Invalid folder name"}), 400
    db = get_db()
    folder = fetch_folder(folder_id)
    if not folder:
        return jsonify({"error": "Folder not found"}), 404
    if folder["is_root"]:
        return jsonify({"error": "Cannot rename root folders"}), 403
    if user["role"] not in ("super_admin", "admin") and folder["owner_id"] != user["id"]:
        return jsonify({"error": "Cannot rename this folder"}), 403

    old_path = folder_full_path(folder)
    if not old_path.exists():
        return jsonify({"error": "Folder missing on disk"}), 404

    new_path = old_path.parent / new_name
    counter = 1
    while new_path.exists():
        new_path = old_path.parent / f"{new_name} ({counter})"
        counter += 1

    old_rel = str(old_path.relative_to(STORAGE_DIR))
    new_rel = str(new_path.relative_to(STORAGE_DIR))
    old_path.rename(new_path)

    db.execute("""
        UPDATE folders
        SET name=?, path=?
        WHERE id=?
    """, (new_path.name, new_rel, folder_id))

    db.execute("""
        UPDATE folders
        SET path = REPLACE(path, ?, ?)
        WHERE path LIKE ? || '/%'
    """, (old_rel + "/", new_rel + "/", old_rel))

    db.execute("""
        UPDATE files
        SET filepath = REPLACE(filepath, ?, ?)
        WHERE filepath LIKE ? || '/%'
    """, (old_rel + "/", new_rel + "/", old_rel))

    db.commit()
    log_audit(user["id"], "rename_folder", f"Renamed folder to '{new_path.name}'")
    return jsonify({"message": "Renamed"})

# ------------------------------------------------------------------------------
# Routes - Downloads & Streaming
# ------------------------------------------------------------------------------

@app.route("/download/<int:file_id>")
@login_required
def download_file(file_id):
    file = fetch_file(file_id)
    if not file:
        abort(404)
    if not has_user_access_to_file(g.user, file):
        abort(403)
    path = file_full_path(file)
    if not path.exists():
        abort(404)
    db = get_db()
    db.execute("""
        INSERT INTO downloads (file_id, user_id, guest_token, ip, user_agent, created_at)
        VALUES (?, ?, NULL, ?, ?, ?)
    """, (file_id, g.user["id"], request.remote_addr, request.user_agent.string[:512],
          datetime.utcnow().isoformat()))
    db.commit()
    return send_file(path, as_attachment=True, download_name=file["filename"])

@app.route("/stream/<int:file_id>")
@login_required
def stream_file_content(file_id):
    file = fetch_file(file_id)
    if not file or not has_user_access_to_file(g.user, file):
        abort(403)
    path = file_full_path(file)
    if not path.exists():
        abort(404)

    mimetype = file["mime_type"] or "application/octet-stream"
    file_size = path.stat().st_size
    range_header = request.headers.get("Range", None)
    if range_header:
        bytes_range = range_header.replace("bytes=", "").split("-")
        try:
            start = int(bytes_range[0])
            end = int(bytes_range[1]) if bytes_range[1] else file_size - 1
        except ValueError:
            start = 0
            end = file_size - 1
        if start >= file_size:
            start = 0
        chunk_length = end - start + 1
        with open(path, "rb") as f:
            f.seek(start)
            data = f.read(chunk_length)
        rv = Response(data, 206, mimetype=mimetype,
                      headers={
                          "Content-Range": f"bytes {start}-{end}/{file_size}",
                          "Accept-Ranges": "bytes"
                      })
        return rv
    return send_file(path, mimetype=mimetype)

@app.route("/preview/<int:file_id>")
@login_required
def preview_file(file_id):
    file = fetch_file(file_id)
    if not file or not has_user_access_to_file(g.user, file):
        abort(403)
    path = file_full_path(file)
    if not path.exists():
        abort(404)
    preview_text = None
    if file["mime_type"] and file["mime_type"].startswith("text/"):
        try:
            preview_text = path.read_text("utf-8")[:5000]
        except Exception:
            preview_text = "Unable to display text."
    return render_template("preview.html", file=file, preview_text=preview_text, active_page=None)

# ------------------------------------------------------------------------------
# Routes - Sharing
# ------------------------------------------------------------------------------

@app.route("/api/shares", methods=["POST"])
@login_required
def create_share():
    data = request.get_json(force=True)
    item_type = data.get("item_type")
    item_id = data.get("item_id")
    share_type = data.get("share_type")
    can_edit = 1 if data.get("can_edit") else 0
    access_mode = data.get("access_mode", "download")
    user = g.user

    if item_type not in ("file", "folder") or share_type not in ("mention", "guest"):
        return jsonify({"error": "Invalid share parameters"}), 400

    db = get_db()
    if item_type == "file":
        item = fetch_file(item_id)
    else:
        item = fetch_folder(item_id)
    if not item:
        return jsonify({"error": "Item not found"}), 404

    if user["role"] not in ("super_admin", "admin") and item.get("owner_id") != user["id"]:
        return jsonify({"error": "Cannot share this item"}), 403

    if share_type == "guest" and access_mode == "stream":
        if item_type != "file":
            return jsonify({"error": "Stream mode is only available for video files"}), 400
        if not item["mime_type"] or not item["mime_type"].startswith("video/"):
            return jsonify({"error": "Only video files can be streamed"}), 400

    now = datetime.utcnow().isoformat()

    if share_type == "mention":
        recipients = data.get("recipients", [])
        if not recipients:
            return jsonify({"error": "Recipients required"}), 400
        for rid in recipients:
            db.execute("""
                INSERT INTO shared_items (item_type, item_id, owner_id, shared_with_user, share_type, can_edit, access_mode, created_at)
                VALUES (?, ?, ?, ?, 'mention', ?, 'download', ?)
            """, (item_type, item_id, user["id"], int(rid), can_edit, now))
        db.commit()
        log_audit(user["id"], "share", f"Shared {item_type} {item_id} with users {recipients}")
        return jsonify({"message": "Share created"})
    else:
        token = generate_guest_token()
        expiry_hours = data.get("expiry_hours")
        expires_at = None
        if expiry_hours:
            expires_at = datetime.utcnow() + timedelta(hours=int(expiry_hours))

        password_hash = None
        password = data.get("password", "")
        if data.get("guest_password"):
            if not password:
                password = generate_random_password()
            password_hash = generate_password_hash(password)

        db.execute("""
            INSERT INTO shared_items (item_type, item_id, owner_id, share_type, token, can_edit, access_mode, password_hash, created_at, expires_at)
            VALUES (?, ?, ?, 'guest', ?, ?, ?, ?, ?, ?)
        """, (item_type, item_id, user["id"], token, can_edit, access_mode, password_hash, now,
              expires_at.isoformat() if expires_at else None))
        db.commit()
        link = url_for("guest_share", token=token, _external=True)
        qr_code = generate_qr_code(link)
        log_audit(user["id"], "guest_share", f"Generated guest link for {item_type} {item_id} ({access_mode})")
        return jsonify({
            "message": "Guest link created",
            "token": token,
            "token_link": link,
            "password": password if password_hash else None,
            "qr_code": qr_code
        })

@app.route("/api/shares/<int:share_id>", methods=["DELETE"])
@login_required
def revoke_share(share_id):
    user = g.user
    db = get_db()
    share = db.execute("SELECT * FROM shared_items WHERE id=?", (share_id,)).fetchone()
    if not share:
        return jsonify({"error": "Share not found"}), 404
    if share["owner_id"] != user["id"] and user["role"] != "super_admin":
        return jsonify({"error": "Cannot revoke this share"}), 403
    db.execute("DELETE FROM shared_items WHERE id=?", (share_id,))
    db.commit()
    log_audit(user["id"], "revoke_share", f"Revoked share {share_id}")
    return jsonify({"message": "Share revoked"})

@app.route("/shares")
@login_required
def shares_center():
    db = get_db()
    user = g.user
    shares_created = db.execute("""
        SELECT s.*, f.filename AS file_name, fol.name AS folder_name, f.visibility AS f_visibility, fol.visibility AS fol_visibility
        FROM shared_items s
        LEFT JOIN files f ON s.item_type='file' AND f.id = s.item_id
        LEFT JOIN folders fol ON s.item_type='folder' AND fol.id = s.item_id
        WHERE s.owner_id = ?
        ORDER BY s.created_at DESC
    """, (user["id"],)).fetchall()

    shares_created_payload = []
    for share in shares_created:
        item_name = share["file_name"] or share["folder_name"] or "Item"
        visibility = share["f_visibility"] or share["fol_visibility"] or "private"
        recipients = []
        if share["share_type"] == "mention":
            recipients_rows = db.execute("""
                SELECT u.username FROM shared_items si
                JOIN users u ON u.id = si.shared_with_user
                WHERE si.item_type=? AND si.item_id=? AND si.share_type='mention'
                  AND si.owner_id=? AND si.created_at=?
            """, (share["item_type"], share["item_id"], share["owner_id"], share["created_at"])).fetchall()
            recipients = [row["username"] for row in recipients_rows]
        link = url_for("guest_share", token=share["token"], _external=True) if share["token"] else None
        qr_code = None
        if link:
            qr_code = generate_qr_code(link)

        shares_created_payload.append({
            "id": share["id"],
            "item_name": item_name,
            "item_type": share["item_type"],
            "visibility": visibility,
            "share_type": share["share_type"],
            "recipients": recipients,
            "token": share["token"],
            "link": link or "",
            "expires_at": share["expires_at"],
            "access_mode": share["access_mode"],
            "password_protected": bool(share["password_hash"]),
            "qr_code": qr_code,
        })

    shares_received = db.execute("""
        SELECT s.*, u.username AS owner_name,
               f.filename AS file_name, fol.name AS folder_name
        FROM shared_items s
        JOIN users u ON u.id = s.owner_id
        LEFT JOIN files f ON s.item_type='file' AND s.item_id = f.id
        LEFT JOIN folders fol ON s.item_type='folder' AND s.item_id = fol.id
        WHERE s.share_type='mention' AND s.shared_with_user=?
        ORDER BY s.created_at DESC
    """, (user["id"],)).fetchall()

    shares_received_payload = [{
        "item_type": share["item_type"],
        "item_id": share["item_id"],
        "item_name": share["file_name"] or share["folder_name"],
        "owner_name": share["owner_name"],
        "created_at": share["created_at"],
    } for share in shares_received]

    return render_template("shares.html",
                           shares_created=shares_created_payload,
                           shares_received=shares_received_payload,
                           active_page="shares")

@app.route("/share/<token>")
def guest_share(token):
    db = get_db()
    share = get_share_for_token(token)
    if not share:
        abort(404)
    if share["expires_at"]:
        if datetime.utcnow() > datetime.fromisoformat(share["expires_at"]):
            abort(410)
    owner = get_user_by_id(share["owner_id"])
    stream_only = share["access_mode"] == "stream"
    password_required = bool(share["password_hash"])

    if share["item_type"] == "file":
        file = fetch_file(share["item_id"])
        if not file:
            abort(404)
        if stream_only:
            if not file["mime_type"] or not file["mime_type"].startswith("video/"):
                abort(404)
            return render_template("guest_share.html",
                                   heading=file["filename"],
                                   owner_name=owner["username"] if owner else "Unknown",
                                   token=token,
                                   stream_only=True,
                                   video_item=file,
                                   password_required=password_required,
                                   created_at=share["created_at"])
        return render_template("guest_share.html",
                               heading=file["filename"],
                               owner_name=owner["username"] if owner else "Unknown",
                               items=[file],
                               token=token,
                               stream_only=False,
                               password_required=password_required,
                               created_at=share["created_at"])
    else:
        files = db.execute("""
            SELECT f.* FROM files f
            WHERE f.folder_id = ?
        """, (share["item_id"],)).fetchall()
        return render_template("guest_share.html",
                               heading="Shared folder items",
                               owner_name=owner["username"] if owner else "Unknown",
                               items=files,
                               token=token,
                               stream_only=False,
                               password_required=password_required,
                               created_at=share["created_at"])

@app.route("/verify-guest-password/<token>", methods=["POST"])
def verify_guest_password(token):
    data = request.get_json(force=True)
    password = data.get("password", "")
    db = get_db()
    share = get_share_for_token(token)
    if not share:
        return jsonify({"success": False}), 404
    if not share["password_hash"]:
        return jsonify({"success": True})
    if check_password_hash(share["password_hash"], password):
        session[f"guest_share_{token}"] = True
        return jsonify({"success": True})
    return jsonify({"success": False})

@app.route("/share/<token>/download/<int:file_id>")
def guest_download(token, file_id):
    db = get_db()
    share = get_share_for_token(token)
    if not share:
        abort(404)
    if share["access_mode"] == "stream":
        abort(403)
    if share["expires_at"] and datetime.utcnow() > datetime.fromisoformat(share["expires_at"]):
        abort(410)

    if share["password_hash"] and not session.get(f"guest_share_{token}"):
        abort(403)

    file = fetch_file(file_id)
    if not file:
        abort(404)
    permitted = False
    if share["item_type"] == "file" and share["item_id"] == file_id:
        permitted = True
    elif share["item_type"] == "folder" and file["folder_id"] == share["item_id"]:
        permitted = True
    if not permitted:
        abort(403)
    path = file_full_path(file)
    if not path.exists():
        abort(404)
    db.execute("""
        INSERT INTO downloads (file_id, user_id, guest_token, ip, user_agent, created_at)
        VALUES (?, NULL, ?, ?, ?, ?)
    """, (file_id, token, request.remote_addr, request.user_agent.string[:512],
          datetime.utcnow().isoformat()))
    db.commit()
    return send_file(path, as_attachment=True, download_name=file["filename"])

@app.route("/share/<token>/stream/<int:file_id>")
def guest_stream(token, file_id):
    share = get_share_for_token(token)
    if not share or share["access_mode"] != "stream":
        abort(404)
    if share["expires_at"] and datetime.utcnow() > datetime.fromisoformat(share["expires_at"]):
        abort(410)

    if share["password_hash"] and not session.get(f"guest_share_{token}"):
        abort(403)

    if share["item_type"] != "file" or share["item_id"] != file_id:
        abort(403)
    file = fetch_file(file_id)
    if not file or not file["mime_type"] or not file["mime_type"].startswith("video/"):
        abort(404)
    path = file_full_path(file)
    if not path.exists():
        abort(404)
    mimetype = file["mime_type"]
    file_size = path.stat().st_size
    range_header = request.headers.get("Range", None)
    if range_header:
        bytes_range = range_header.replace("bytes=", "").split("-")
        try:
            start = int(bytes_range[0])
            end = int(bytes_range[1]) if bytes_range[1] else file_size - 1
        except ValueError:
            start = 0
            end = file_size - 1
        if start >= file_size:
            start = 0
        chunk_length = end - start + 1
        with open(path, "rb") as f:
            f.seek(start)
            data = f.read(chunk_length)
        rv = Response(data, 206, mimetype=mimetype,
                      headers={
                          "Content-Range": f"bytes {start}-{end}/{file_size}",
                          "Accept-Ranges": "bytes"
                      })
        return rv
    return send_file(path, mimetype=mimetype)

# ------------------------------------------------------------------------------
# Routes - Messaging
# ------------------------------------------------------------------------------

@app.route("/messages")
@login_required
def messages_view():
    db = get_db()
    teammates = db.execute("""
        SELECT id, username FROM users
        WHERE id != ? AND is_active=1
        ORDER BY username
    """, (g.user["id"],)).fetchall()
    return render_template("messages.html", teammates=teammates, active_page="messages")

@app.route("/api/messages", methods=["GET"])
@login_required
def fetch_messages():
    user = g.user
    recipient = request.args.get("recipient")
    db = get_db()
    if recipient in (None, "", "all"):
        rows = db.execute("""
            SELECT m.*, s.username AS sender_name, r.username AS recipient_name
            FROM messages m
            JOIN users s ON s.id = m.sender_id
            LEFT JOIN users r ON r.id = m.recipient_id
            WHERE m.recipient_id IS NULL
               OR m.recipient_id = ?
               OR m.sender_id = ?
            ORDER BY m.created_at ASC
            LIMIT 500
        """, (user["id"], user["id"])).fetchall()
    else:
        rec_id = int(recipient)
        rows = db.execute("""
            SELECT m.*, s.username AS sender_name, r.username AS recipient_name
            FROM messages m
            JOIN users s ON s.id = m.sender_id
            LEFT JOIN users r ON r.id = m.recipient_id
            WHERE (m.sender_id=? AND m.recipient_id=?)
               OR (m.sender_id=? AND m.recipient_id=?)
            ORDER BY m.created_at ASC
            LIMIT 500
        """, (user["id"], rec_id, rec_id, user["id"])).fetchall()

    message_ids = [row["id"] for row in rows]
    attachments_map = {mid: [] for mid in message_ids}
    if message_ids:
        placeholders = ",".join("?" for _ in message_ids)
        attachments = db.execute(f"""
            SELECT * FROM message_attachments
            WHERE message_id IN ({placeholders})
            ORDER BY created_at ASC
        """, tuple(message_ids)).fetchall()
        for att in attachments:
            attachments_map[att["message_id"]].append(att)

    messages = [{
        "id": row["id"],
        "body": row["body"],
        "sender": row["sender_name"],
        "recipient": row["recipient_name"],
        "time": humandate(row["created_at"]),
        "self": row["sender_id"] == user["id"],
        "attachments": [{
            "id": att["id"],
            "filename": att["filename"],
            "mime_type": att["mime_type"] or "",
            "size": att["size"],
            "url": url_for("message_attachment", attachment_id=att["id"]),
            "is_media": (att["mime_type"] or "").startswith(("image/", "video/", "audio/"))
        } for att in attachments_map[row["id"]]]
    } for row in rows]
    return jsonify({"messages": messages})

@app.route("/api/messages", methods=["POST"])
@login_required
def send_message():
    user = g.user
    attachments = []
    recipient_raw = request.form.get("recipient") if request.content_type and request.content_type.startswith("multipart/form-data") else None
    body = request.form.get("body", "").strip() if request.content_type and request.content_type.startswith("multipart/form-data") else ""
    files = request.files.getlist("attachments") if request.content_type and request.content_type.startswith("multipart/form-data") else []

    if not body and not files:
        return jsonify({"error": "Message cannot be empty"}), 400

    recipient_id = None
    if recipient_raw not in (None, "", "all"):
        recipient_id = int(recipient_raw)
        exists = get_db().execute("SELECT 1 FROM users WHERE id=? AND is_active=1", (recipient_id,)).fetchone()
        if not exists:
            return jsonify({"error": "Recipient not found"}), 404

    now = datetime.utcnow().isoformat()
    db = get_db()
    db.execute("""
        INSERT INTO messages (sender_id, recipient_id, body, created_at)
        VALUES (?, ?, ?, ?)
    """, (user["id"], recipient_id, body, now))
    db.commit()
    message_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]

    for file in files:
        filename = normalize_filename(file.filename)
        if not filename:
            continue
        mimetype = mimetypes.guess_type(filename)[0] or file.mimetype or "application/octet-stream"
        unique_name = f"{message_id}_{secrets.token_hex(8)}_{filename}"
        dest = CHAT_MEDIA_DIR / unique_name
        size = 0
        try:
            with dest.open("wb") as f_out:
                while True:
                    chunk = file.stream.read(UPLOAD_CHUNK_SIZE)
                    if not chunk:
                        break
                    f_out.write(chunk)
                    size += len(chunk)
            db.execute("""
                INSERT INTO message_attachments (message_id, filename, filepath, mime_type, size, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (message_id, filename, str(dest.relative_to(ASSETS_DIR)), mimetype, size, now))
        except Exception as e:
            if dest.exists():
                try:
                    dest.unlink()
                except:
                    pass
            continue

    db.commit()
    log_audit(user["id"], "send_message", f"Message sent to {'all' if recipient_id is None else recipient_id}")
    return jsonify({"message": "Sent"})

@app.route("/messages/attachments/<int:attachment_id>")
@login_required
def message_attachment(attachment_id):
    db = get_db()
    attachment = db.execute("SELECT * FROM message_attachments WHERE id=?", (attachment_id,)).fetchone()
    if not attachment:
        abort(404)
    message = db.execute("SELECT * FROM messages WHERE id=?", (attachment["message_id"],)).fetchone()
    if not message:
        abort(404)
    user = g.user
    if message["sender_id"] != user["id"] and message["recipient_id"] not in (None, user["id"]) and user["role"] != "super_admin":
        abort(403)
    path = ASSETS_DIR / attachment["filepath"]
    if not path.exists():
        abort(404)
    return send_file(path, download_name=attachment["filename"], mimetype=attachment["mime_type"] or "application/octet-stream")

# ------------------------------------------------------------------------------
# Routes - Settings
# ------------------------------------------------------------------------------

@app.route("/settings")
@login_required
def settings_view():
    user = g.user
    quota_bytes = user["quota_mb"] * 1024 * 1024 * 1024 if user["quota_mb"] else None
    usage = {
        "used": user["used_bytes"],
        "quota": quota_bytes,
        "percent": min(100, round((user["used_bytes"] / quota_bytes) * 100, 2)) if quota_bytes else 0
    }
    return render_template("settings.html", usage=usage, active_page="settings")

@app.route("/settings/username", methods=["POST"])
@login_required
def update_username():
    username = request.form.get("username", "").strip()
    if not username:
        flash("Username cannot be empty", "error")
        return redirect(url_for("settings_view"))
    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE username=? AND id != ?", (username, g.user["id"])).fetchone()
    if existing:
        flash("Username already in use", "error")
        return redirect(url_for("settings_view"))
    db.execute("UPDATE users SET username=?, updated_at=? WHERE id=?",
               (username, datetime.utcnow().isoformat(), g.user["id"]))
    db.commit()
    flash("Username updated", "success")
    log_audit(g.user["id"], "update_username", f"Changed username to {username}")
    return redirect(url_for("settings_view"))

@app.route("/settings/password", methods=["POST"])
@login_required
def update_password():
    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")
    user = g.user
    if not check_password_hash(user["password_hash"], current):
        flash("Current password incorrect", "error")
        return redirect(url_for("settings_view"))
    if new != confirm:
        flash("Passwords do not match", "error")
        return redirect(url_for("settings_view"))
    if len(new) < 8:
        flash("Password must be at least 8 characters", "error")
        return redirect(url_for("settings_view"))
    db = get_db()
    db.execute("UPDATE users SET password_hash=?, updated_at=? WHERE id=?",
               (generate_password_hash(new), datetime.utcnow().isoformat(), user["id"]))
    db.commit()
    flash("Password updated", "success")
    log_audit(user["id"], "update_password", "Updated password")
    return redirect(url_for("settings_view"))

@app.route("/settings/avatar", methods=["POST"])
@login_required
def update_avatar():
    if "avatar" not in request.files:
        flash("No file selected", "error")
        return redirect(url_for("settings_view"))
    avatar = request.files["avatar"]
    if avatar.filename == "":
        flash("No file selected", "error")
        return redirect(url_for("settings_view"))
    filename = normalize_filename(avatar.filename)
    if not filename:
        flash("Unsupported image name", "error")
        return redirect(url_for("settings_view"))
    suffix = Path(filename).suffix.lower()
    if suffix not in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
        flash("Unsupported image format", "error")
        return redirect(url_for("settings_view"))
    dest = PROFILE_DIR / f"user_{g.user['id']}{suffix}"
    avatar.save(dest)
    db = get_db()
    db.execute("UPDATE users SET profile_pic=?, updated_at=? WHERE id=?",
               (dest.name, datetime.utcnow().isoformat(), g.user["id"]))
    db.commit()
    flash("Profile picture updated", "success")
    log_audit(g.user["id"], "update_avatar", "Updated avatar")
    return redirect(url_for("settings_view"))

@app.route("/settings/clean", methods=["POST"])
@login_required
def clean_private_space():
    user = g.user
    password = request.form.get("password", "")

    if not check_password_hash(user["password_hash"], password):
        flash("Password is incorrect", "error")
        return redirect(url_for("settings_view"))

    root = get_root_folder(user["id"], "private")
    if not root:
        flash("Private space not initialised", "error")
        return redirect(url_for("settings_view"))

    purge_folder_contents(root, include_root=False)
    schedule_usage_refresh(user["id"])
    flash("Private space cleaned successfully", "success")
    log_audit(user["id"], "clean_private", "Cleared private workspace contents")
    return redirect(url_for("settings_view"))

@app.route("/profile/photo/<int:user_id>")
def profile_photo(user_id):
    db = get_db()
    user = db.execute("SELECT profile_pic FROM users WHERE id=?", (user_id,)).fetchone()
    if not user or not user["profile_pic"]:
        svg = """
        <svg xmlns="http://www.w3.org/2000/svg" width="120" height="120" viewBox="0 0 24 24" fill="#25a2f3" stroke="#4f46e5" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-3-3.87"/><path d="M4 21v-2a4 4 0 0 1 3-3.87"/><circle cx="12" cy="7" r="4"/></svg>
        """.strip()
        return Response(svg, mimetype="image/svg+xml")
    path = PROFILE_DIR / user["profile_pic"]
    if not path.exists():
        abort(404)
    return send_file(path)

# ------------------------------------------------------------------------------
# Routes - Admin
# ------------------------------------------------------------------------------

@app.route("/admin")
@login_required
@role_required("admin", "super_admin")
def admin_panel():
    db = get_db()
    users = db.execute("""
        SELECT u.*, MAX(l.created_at) AS last_login
        FROM users u
        LEFT JOIN logins l ON l.user_id = u.id
        GROUP BY u.id
        ORDER BY u.role DESC, u.username
    """).fetchall()
    devices = db.execute("""
        SELECT l.*, u.username
        FROM logins l
        JOIN users u ON u.id = l.user_id
        ORDER BY l.created_at DESC
        LIMIT 80
    """).fetchall()
    return render_template("admin.html",
                           users=users,
                           devices=devices,
                           active_page="admin")

@app.route("/admin/activity")
@login_required
@role_required("admin", "super_admin")
def admin_activity():
    db = get_db()
    audit_trail = db.execute("""
        SELECT a.*, u.username
        FROM audit_log a
        LEFT JOIN users u ON u.id = a.user_id
        ORDER BY a.created_at DESC
        LIMIT 400
    """).fetchall()
    return render_template("admin_activity.html", audit_trail=audit_trail, active_page="admin")

@app.route("/admin/users", methods=["POST"])
@login_required
@role_required("super_admin")
def admin_add_user():
    data = request.get_json(force=True)
    username = data.get("username", "").strip()
    password = data.get("password", "")
    role = data.get("role", "user")
    quota = int(data.get("quota", 20))
    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400
    if role not in ("admin", "user"):
        return jsonify({"error": "Invalid role"}), 400
    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
    if existing:
        return jsonify({"error": "Username already exists"}), 400
    now = datetime.utcnow().isoformat()
    db.execute("""
        INSERT INTO users (username, password_hash, role, quota_mb, used_bytes, created_at, updated_at)
        VALUES (?, ?, ?, ?, 0, ?, ?)
    """, (username, generate_password_hash(password), role, quota, now, now))
    db.commit()
    new_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
    create_user_folders(new_id)
    log_audit(g.user["id"], "create_user", f"Provisioned user '{username}' as {role}")
    return jsonify({"message": "User created"})

@app.route("/admin/users/<int:user_id>", methods=["POST"])
@login_required
@role_required("admin", "super_admin")
def admin_update_user(user_id):
    data = request.get_json(force=True)
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not target:
        return jsonify({"error": "User not found"}), 404
    if target["is_super_admin"]:
        return jsonify({"error": "Cannot modify super admin"}), 403
    now = datetime.utcnow().isoformat()

    if data.get("role") and g.user["role"] != "super_admin":
        return jsonify({"error": "Only super admin can change roles"}), 403

    if data.get("role"):
        new_role = data["role"]
        if new_role not in ("user", "admin"):
            return jsonify({"error": "Invalid role"}), 400
        db.execute("UPDATE users SET role=?, updated_at=? WHERE id=?", (new_role, now, user_id))
        log_audit(g.user["id"], "update_role", f"Changed {target['username']} role to {new_role}")
    if data.get("quota") is not None:
        quota = max(1, int(data["quota"]))
        db.execute("UPDATE users SET quota_mb=?, updated_at=? WHERE id=?", (quota, now, user_id))
        log_audit(g.user["id"], "update_quota", f"Set {target['username']} quota to {quota}GB")
    if data.get("toggle"):
        new_state = 0 if target["is_active"] else 1
        db.execute("UPDATE users SET is_active=?, updated_at=? WHERE id=?", (new_state, now, user_id))
        log_audit(g.user["id"], "toggle_user", f"Toggled {target['username']} to {'active' if new_state else 'inactive'}")
    if data.get("clear_storage"):
        root = get_root_folder(user_id, "private")
        if root:
            purge_folder_contents(root, include_root=False)
        schedule_usage_refresh(user_id)
        log_audit(g.user["id"], "clear_storage", f"Cleared private storage for {target['username']}")
    if data.get("delete"):
        if g.user["role"] != "super_admin":
            return jsonify({"error": "Only super admin can delete users"}), 403
        db.execute("DELETE FROM users WHERE id=?", (user_id,))
        db.execute("DELETE FROM shared_items WHERE owner_id=? OR shared_with_user=?", (user_id, user_id))
        db.commit()
        log_audit(g.user["id"], "delete_user", f"Deleted user {target['username']}")
        return jsonify({"message": "User deleted"})
    db.commit()
    return jsonify({"message": "Updated"})

@app.route("/admin/devices/export")
@login_required
@role_required("admin", "super_admin")
def export_devices():
    db = get_db()
    rows = db.execute("""
        SELECT l.created_at, u.username, l.ip, l.user_agent
        FROM logins l
        JOIN users u ON u.id = l.user_id
        ORDER BY l.created_at DESC
    """).fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Timestamp", "Username", "IP", "User Agent"])
    for row in rows:
        writer.writerow([row["created_at"], row["username"], row["ip"], row["user_agent"]])
    output.seek(0)
    response = make_response(output.read())
    response.headers["Content-Disposition"] = "attachment; filename=connected-devices.csv"
    response.headers["Content-Type"] = "text/csv"
    return response

@app.route("/admin/backup", methods=["POST"])
@login_required
@role_required("super_admin")
def backup_database():
    try:
        backup_file = BACKUP_DIR / f"backup_{int(time.time())}.db"
        shutil.copy2(DB_PATH, backup_file)
        return send_file(backup_file, as_attachment=True, download_name=f"nimbusvault_backup_{int(time.time())}.db")
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/admin/import", methods=["POST"])
@login_required
@role_required("super_admin")
def import_database():
    try:
        if "db_file" not in request.files:
            return jsonify({"error": "No file provided"}), 400
        file = request.files["db_file"]
        if file.filename == "":
            return jsonify({"error": "No file selected"}), 400

        temp_file = BACKUP_DIR / f"temp_{int(time.time())}.db"
        file.save(temp_file)

        test_conn = sqlite3.connect(temp_file)
        test_conn.execute("SELECT 1 FROM users LIMIT 1")
        test_conn.close()

        shutil.copy2(temp_file, DB_PATH)
        temp_file.unlink()

        return jsonify({"message": "Database imported successfully"})
    except Exception as e:
        if temp_file.exists():
            try:
                temp_file.unlink()
            except:
                pass
        return jsonify({"error": str(e)}), 500

# ------------------------------------------------------------------------------
# Routes - Bulk ZIP Downloads
# ------------------------------------------------------------------------------

@app.route("/api/bulk-download", methods=["POST"])
@login_required
def bulk_download():
    data = request.get_json(force=True)
    items = data.get("items", [])
    if not items:
        return jsonify({"error": "No items selected"}), 400
    files = []
    try:
        files = collect_files_for_zip(items, g.user)
    except PermissionError as err:
        return jsonify({"error": str(err)}), 403
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    if not files:
        return jsonify({"error": "Nothing to include in ZIP"}), 400

    token = secrets.token_hex(16)
    zip_path = ZIP_DIR / f"{token}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        for path, arcname in files:
            zf.write(path, arcname if isinstance(arcname, str) else arcname)
    now = datetime.utcnow().isoformat()
    db = get_db()
    db.execute("""
        INSERT INTO zip_packages (user_id, token, filepath, created_at)
        VALUES (?, ?, ?, ?)
    """, (g.user["id"], token, str(zip_path), now))
    db.commit()
    log_audit(g.user["id"], "bulk_zip", f"Created ZIP package with {len(files)} items")
    return jsonify({"message": "Ready", "download_url": url_for('download_zip_package', token=token)})

@app.route("/download/zip/<token>")
@login_required
def download_zip_package(token):
    db = get_db()
    package = db.execute("SELECT * FROM zip_packages WHERE token=?", (token,)).fetchone()
    if not package or package["user_id"] != g.user["id"]:
        abort(404)
    path = Path(package["filepath"])
    if not path.exists():
        abort(404)
    return send_file(path, as_attachment=True, download_name=f"nimbusvault_{token}.zip")

# ------------------------------------------------------------------------------
# Application Bootstrap
# ------------------------------------------------------------------------------

def main():
    init_db()
    ensure_super_admin()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5001)), debug=False)

if __name__ == "__main__":
    main()
