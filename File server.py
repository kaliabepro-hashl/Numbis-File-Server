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

BASE_TEMPLATE = r"""
{% set user = g.user %}
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>{{ title|default("NimbusVault") }}</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        :root {
            --bg: #f6f7fb;
            --bg-alt: #ffffff;
            --surface: #ffffff;
            --surface-muted: #f1f3f9;
            --surface-soft: rgba(142, 151, 230, 0.12);
            --border: #e0e4ef;
            --accent: #4f46e5;
            --accent-soft: rgba(79, 70, 229, 0.16);
            --accent-strong: #312e81;
            --accent-gradient: linear-gradient(135deg, #6366f1 0%, #22d3ee 100%);
            --danger: #ef4444;
            --warning: #f59e0b;
            --success: #10b981;
            --text: #1f2937;
            --text-soft: #4b5563;
            --muted: #6b7280;
            --shadow-lg: 0 28px 60px rgba(15, 23, 42, 0.12);
            --shadow-md: 0 18px 40px rgba(31, 41, 55, 0.18);
            --radius-xl: 28px;
            --radius-lg: 22px;
            --radius: 16px;
            --radius-sm: 12px;
            --focus-ring: 0 0 0 3px rgba(99, 102, 241, 0.3);
        }

        *, *::before, *::after {
            box-sizing: border-box;
        }

        body {
            margin: 0;
            min-height: 100vh;
            background: var(--bg);
            color: var(--text);
            font-family: 'Inter', 'Segoe UI', 'Roboto', sans-serif;
            line-height: 1.6;
        }

        a {
            color: inherit;
            text-decoration: none;
        }

        .app-header {
            position: sticky;
            top: 0;
            z-index: 1200;
            backdrop-filter: blur(12px);
            background: rgba(255, 255, 255, 0.88);
            border-bottom: 1px solid rgba(226, 232, 240, 0.8);
        }

        .header-inner {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: clamp(0.9rem, 1.2vw, 1.3rem) clamp(1.5rem, 3vw, 3rem);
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
            border-radius: 16px;
            background: var(--accent-gradient);
            display: grid;
            place-items: center;
            font-weight: 700;
            color: white;
            letter-spacing: 0.12em;
            font-size: 0.85rem;
            box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.4);
        }

        .brand h1 {
            margin: 0;
            font-size: 1.3rem;
            letter-spacing: 0.04em;
            color: var(--accent-strong);
            text-transform: uppercase;
        }

        .main-nav {
            display: flex;
            align-items: center;
            gap: 0.35rem;
            background: var(--surface);
            border-radius: 999px;
            border: 1px solid var(--border);
            padding: 0.3rem;
            box-shadow: 0 8px 22px rgba(79, 70, 229, 0.08);
        }

        .main-nav a {
            padding: 0.5rem 1.35rem;
            border-radius: 999px;
            font-weight: 600;
            font-size: 0.95rem;
            color: var(--muted);
            transition: all 0.18s ease;
        }

        .main-nav a.active {
            background: var(--accent-gradient);
            color: white;
            box-shadow: 0 12px 26px rgba(79, 70, 229, 0.2);
        }

        .main-nav a:hover {
            color: var(--text);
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
            padding: 0.4rem 1rem;
            border-radius: 999px;
            background: var(--surface-muted);
            border: 1px solid var(--border);
        }

        .user-card img {
            width: 44px;
            height: 44px;
            border-radius: 14px;
            object-fit: cover;
            border: 2px solid rgba(99, 102, 241, 0.2);
        }

        .user-details {
            display: flex;
            flex-direction: column;
            gap: 0.1rem;
            font-size: 0.82rem;
        }

        .app-main {
            width: min(1280px, 94vw);
            margin: clamp(1.8rem, 4vw, 3rem) auto;
            display: grid;
            gap: clamp(1.6rem, 3vw, 2.4rem);
        }

        .surface {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: var(--radius-xl);
            box-shadow: var(--shadow-md);
            padding: clamp(1.4rem, 2vw, 2rem);
        }

        .hero {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 1.6rem;
        }

        .hero h1 {
            margin: 0;
            font-size: clamp(1.6rem, 2.4vw, 2.2rem);
            line-height: 1.3;
        }

        .muted {
            color: var(--muted);
        }

        .btn {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 0.45rem;
            padding: 0.6rem 1.4rem;
            border-radius: var(--radius-sm);
            font-weight: 600;
            border: 1px solid transparent;
            cursor: pointer;
            transition: all 0.18s ease;
            font-size: 0.95rem;
        }

        .btn:focus-visible {
            outline: none;
            box-shadow: var(--focus-ring);
        }

        .btn-primary {
            background: var(--accent-gradient);
            color: white;
        }
        .btn-primary:hover {
            transform: translateY(-1px);
            box-shadow: 0 18px 32px rgba(79, 70, 229, 0.24);
        }

        .btn-outline {
            background: white;
            border-color: var(--border);
            color: var(--text);
        }
        .btn-outline:hover {
            border-color: var(--accent);
            color: var(--accent-strong);
        }

        .btn-ghost {
            background: var(--surface-muted);
            color: var(--text);
        }

        .btn-danger {
            background: rgba(239, 68, 68, 0.1);
            color: var(--danger);
            border-color: rgba(239, 68, 68, 0.2);
        }

        .grid {
            display: grid;
            gap: clamp(1.2rem, 2vw, 1.8rem);
        }

        .grid-cols-2 {
            grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
        }

        .grid-cols-3 {
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
        }

        .grid-cols-4 {
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
        }

        .metric-card {
            background: var(--surface-muted);
            border-radius: var(--radius-lg);
            padding: 1.3rem;
            border: 1px solid var(--border);
            display: grid;
            gap: 0.6rem;
        }

        .metric-card span.value {
            font-size: clamp(1.6rem, 2vw, 2.1rem);
            font-weight: 700;
            color: var(--accent-strong);
        }

        .badge {
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            padding: 0.35rem 0.8rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            letter-spacing: 0.05em;
            background: var(--accent-soft);
            color: var(--accent-strong);
            text-transform: uppercase;
        }

        .badge-warning { background: rgba(245, 158, 11, 0.14); color: #b45309; }
        .badge-success { background: rgba(16, 185, 129, 0.16); color: #047857; }
        .badge-danger { background: rgba(239, 68, 68, 0.14); color: #b91c1c; }

        .browser-header {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
        }

        .browser-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 0.7rem;
        }

        .filter-input {
            width: clamp(240px, 28vw, 320px);
            display: flex;
            align-items: center;
            gap: 0.6rem;
            background: white;
            border-radius: 999px;
            border: 1px solid var(--border);
            padding: 0.5rem 1rem;
            font-size: 0.92rem;
            color: var(--text);
            box-shadow: inset 0 1px 1px rgba(15, 23, 42, 0.04);
        }

        .filter-input input {
            background: transparent;
            border: none;
            flex: 1;
            font-size: inherit;
            color: inherit;
        }

        .filter-input input:focus {
            outline: none;
        }

        .browser-grid {
            display: grid;
            gap: clamp(1rem, 2vw, 1.4rem);
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
        }

        .item-card {
            background: white;
            border-radius: var(--radius);
            border: 1px solid var(--border);
            box-shadow: 0 12px 26px rgba(148, 163, 184, 0.18);
            padding: 1.1rem;
            display: grid;
            grid-template-rows: auto 1fr auto;
            gap: 0.8rem;
            position: relative;
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }

        .item-card:hover {
            transform: translateY(-4px);
            box-shadow: 0 18px 40px rgba(99, 102, 241, 0.18);
        }

        .item-card.selected {
            border-color: var(--accent);
            box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.2);
        }

        .item-thumb {
            width: 50px;
            height: 50px;
            border-radius: 14px;
            background: rgba(99, 102, 241, 0.14);
            display: grid;
            place-items: center;
            font-size: 1.2rem;
        }

        .item-body {
            display: grid;
            gap: 0.45rem;
        }

        .item-name {
            font-weight: 600;
            font-size: 1rem;
            color: var(--accent-strong);
            word-break: break-word;
        }

        .item-meta {
            color: var(--muted);
            font-size: 0.85rem;
        }

        .item-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
        }

        .icon-btn {
            padding: 0.45rem 1rem;
            border-radius: 999px;
            font-size: 0.85rem;
            background: var(--surface-muted);
            border: 1px solid var(--border);
            color: var(--text);
            cursor: pointer;
            transition: all 0.18s ease;
        }

        .icon-btn:hover {
            border-color: var(--accent);
            color: var(--accent-strong);
        }

        .icon-btn.danger {
            background: rgba(239, 68, 68, 0.12);
            border-color: rgba(239, 68, 68, 0.28);
            color: #b91c1c;
        }

        .empty-state {
            text-align: center;
            padding: 3rem 1.4rem;
            border-radius: var(--radius-lg);
            background: var(--surface-muted);
            color: var(--muted);
            border: 1px dashed var(--border);
        }

        table {
            width: 100%;
            border-collapse: collapse;
            border-radius: var(--radius);
            overflow: hidden;
            background: white;
        }

        table thead {
            background: rgba(99, 102, 241, 0.08);
            color: var(--accent-strong);
        }

        table th, table td {
            padding: 0.85rem 1.1rem;
            text-align: left;
            font-size: 0.92rem;
            border-bottom: 1px solid var(--border);
        }

        table tbody tr:hover {
            background: rgba(99, 102, 241, 0.05);
        }

        .toast-stack {
            position: fixed;
            right: clamp(1rem, 3vw, 1.8rem);
            bottom: clamp(1rem, 3vw, 1.8rem);
            display: flex;
            flex-direction: column;
            gap: 0.75rem;
            z-index: 2200;
        }

        .toast {
            min-width: 260px;
            padding: 0.9rem 1.2rem;
            border-radius: var(--radius-lg);
            background: #111827;
            border: 1px solid rgba(99,102,241,0.4);
            color: #f9fafb;
            display: flex;
            align-items: center;
            gap: 0.85rem;
            animation: slideUp 0.25s ease forwards;
        }

        .toast.success { border-color: rgba(16, 185, 129, 0.5); }
        .toast.error { border-color: rgba(239, 68, 68, 0.5); }
        .toast.warning { border-color: rgba(245, 158, 11, 0.5); }

        .toast button {
            background: none;
            border: none;
            color: inherit;
            font-size: 1.2rem;
            cursor: pointer;
        }

        @keyframes slideUp {
            from { transform: translateY(12px); opacity: 0; }
            to { transform: translateY(0); opacity: 1; }
        }

        .modal-backdrop {
            position: fixed;
            inset: 0;
            background: rgba(15, 23, 42, 0.35);
            display: none;
            align-items: center;
            justify-content: center;
            z-index: 2100;
            padding: 1.4rem;
        }

        .modal-backdrop.active {
            display: flex;
        }

        .modal-card {
            width: min(460px, 94vw);
            background: white;
            border-radius: 26px;
            border: 1px solid rgba(226, 232, 240, 0.9);
            box-shadow: var(--shadow-lg);
            padding: clamp(1.3rem, 2vw, 1.8rem);
            display: grid;
            gap: 1rem;
            max-height: 85vh;
            overflow-y: auto;
        }

        .modal-card header {
            display: flex;
            align-items: center;
            justify-content: space-between;
        }

        .modal-card form {
            display: grid;
            gap: 0.8rem;
        }

        label {
            font-size: 0.88rem;
            font-weight: 600;
            color: var(--text-soft);
        }

        input[type="text"],
        input[type="password"],
        input[type="number"],
        input[type="file"],
        textarea,
        select {
            width: 100%;
            border-radius: var(--radius-sm);
            border: 1px solid var(--border);
            background: white;
            color: var(--text);
            padding: 0.65rem 0.8rem;
            font-size: 0.95rem;
        }

        textarea {
            resize: vertical;
            min-height: 120px;
        }

        .modal-actions {
            display: flex;
            justify-content: flex-end;
            gap: 0.7rem;
            margin-top: 0.4rem;
        }

        .upload-overlay {
            position: fixed;
            inset: 0;
            background: rgba(79, 70, 229, 0.1);
            display: none;
            align-items: center;
            justify-content: center;
            font-size: 1.4rem;
            font-weight: 600;
            color: var(--accent-strong);
            z-index: 1800;
        }

        .upload-overlay.active {
            display: flex;
        }

        .upload-report {
            display: grid;
            gap: 0.75rem;
        }

        .upload-chip {
            background: var(--surface-muted);
            border-radius: var(--radius-sm);
            padding: 0.65rem 0.85rem;
            border: 1px solid var(--border);
            display: grid;
            gap: 0.35rem;
            font-size: 0.86rem;
        }

        .progress-track {
            width: 100%;
            height: 8px;
            border-radius: 6px;
            background: rgba(148, 163, 184, 0.28);
            overflow: hidden;
        }

        .progress-track span {
            display: block;
            height: 100%;
            background: var(--accent-gradient);
            width: 0%;
            transition: width 0.18s ease;
        }

        .tag {
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            background: rgba(99, 102, 241, 0.12);
            color: var(--accent-strong);
            font-size: 0.78rem;
        }

        .scroll-panel {
            max-height: 260px;
            overflow-y: auto;
            padding-right: 4px;
        }

        .scroll-panel::-webkit-scrollbar {
            width: 6px;
        }
        .scroll-panel::-webkit-scrollbar-thumb {
            background: rgba(99, 102, 241, 0.35);
            border-radius: 999px;
        }

        .message-layout {
            display: grid;
            gap: 1.2rem;
            grid-template-columns: minmax(220px, 260px) 1fr;
        }

        .conversation-list {
            background: white;
            border-radius: var(--radius);
            border: 1px solid var(--border);
            box-shadow: 0 14px 30px rgba(148, 163, 184, 0.18);
            overflow: hidden;
        }

        .conversation-list ul {
            margin: 0;
            padding: 0;
            list-style: none;
            max-height: 520px;
            overflow-y: auto;
        }

        .conversation-list li {
            padding: 0.9rem 1.1rem;
            border-bottom: 1px solid var(--border);
            cursor: pointer;
            color: var(--muted);
        }

        .conversation-list li.active {
            background: rgba(99, 102, 241, 0.12);
            color: var(--accent-strong);
            font-weight: 600;
        }

        .chat-surface {
            background: white;
            border-radius: var(--radius);
            border: 1px solid var(--border);
            display: grid;
            grid-template-rows: 1fr auto;
            overflow: hidden;
            box-shadow: 0 18px 38px rgba(148, 163, 184, 0.22);
        }

        .chat-messages {
            padding: 1.2rem 1.4rem;
            display: grid;
            gap: 0.9rem;
            overflow-y: auto;
            max-height: 540px;
            background: var(--surface-muted);
        }

        .message-bubble {
            padding: 0.9rem 1rem;
            border-radius: 18px;
            background: white;
            box-shadow: 0 8px 20px rgba(148, 163, 184, 0.18);
            max-width: 76%;
            position: relative;
        }

        .message-bubble.self {
            margin-left: auto;
            background: var(--accent-gradient);
            color: white;
            box-shadow: 0 12px 26px rgba(79, 70, 229, 0.24);
        }

        .message-footer {
            font-size: 0.75rem;
            margin-top: 0.45rem;
            color: rgba(31, 41, 55, 0.6);
        }

        .message-bubble.self .message-footer {
            color: rgba(255, 255, 255, 0.75);
        }

        .message-attachments {
            display: grid;
            gap: 0.6rem;
            margin-top: 0.6rem;
        }

        .attachment-card {
            border-radius: var(--radius-sm);
            border: 1px solid rgba(226, 232, 240, 0.9);
            background: rgba(255,255,255,0.9);
            overflow: hidden;
        }

        .attachment-preview img,
        .attachment-preview video {
            max-width: 100%;
            border-radius: var(--radius-sm);
        }

        .chat-compose {
            padding: 1rem 1.2rem;
            border-top: 1px solid var(--border);
            background: white;
            max-height: 300px;
            overflow-y: auto;
        }

        .chat-compose form {
            display: grid;
            gap: 0.9rem;
        }

        .chat-compose textarea {
            border-radius: var(--radius);
            border: 1px solid var(--border);
            padding: 0.8rem 0.9rem;
            min-height: 90px;
            font-size: 0.95rem;
        }

        .chat-compose textarea:focus {
            outline: none;
            box-shadow: var(--focus-ring);
            border-color: var(--accent);
        }

        .compose-actions {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 0.7rem;
            flex-wrap: wrap;
        }

        .upload-badge {
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            padding: 0.35rem 0.8rem;
            border-radius: 999px;
            background: rgba(59, 130, 246, 0.12);
            color: rgba(37, 99, 235, 0.9);
            font-size: 0.85rem;
        }

        .pill {
            padding: 0.3rem 0.75rem;
            border-radius: 999px;
            background: var(--surface-muted);
            color: var(--muted);
            font-size: 0.8rem;
            border: 1px solid var(--border);
        }

        .usage-bar {
            position: relative;
            height: 12px;
            border-radius: 999px;
            overflow: hidden;
            background: rgba(99, 102, 241, 0.12);
        }

        .usage-bar span {
            position: absolute;
            inset: 0;
            width: 0%;
            border-radius: inherit;
            background: var(--accent-gradient);
            transition: width 0.3s ease;
        }

        .selection-toolbar {
            position: fixed;
            left: 50%;
            transform: translateX(-50%);
            bottom: 1.4rem;
            background: white;
            border-radius: 999px;
            border: 1px solid var(--border);
            box-shadow: 0 18px 38px rgba(148, 163, 184, 0.24);
            padding: 0.55rem 1.1rem;
            display: none;
            align-items: center;
            gap: 0.8rem;
            z-index: 1900;
        }

        .selection-toolbar.active {
            display: inline-flex;
        }

        .selection-toolbar strong {
            font-size: 0.9rem;
        }

        .card-checkbox {
            position: absolute;
            top: 0.9rem;
            right: 0.9rem;
        }

        .card-checkbox input {
            width: 18px;
            height: 18px;
            accent-color: var(--accent);
        }

        .hidden {
            display: none !important;
        }

        .qr-code-display {
            border-radius: var(--radius);
            padding: 1rem;
            background: var(--surface-muted);
            text-align: center;
        }

        .qr-code-display img {
            max-width: 200px;
            border-radius: var(--radius-sm);
            border: 2px solid white;
        }

        @media (max-width: 1080px) {
            .header-inner {
                flex-direction: column;
                align-items: stretch;
            }
            .main-nav {
                justify-content: space-between;
                overflow-x: auto;
                padding: 0.4rem;
            }
            .hero {
                flex-direction: column;
            }
            .message-layout {
                grid-template-columns: 1fr;
            }
        }

        @media (max-width: 720px) {
            .browser-actions {
                width: 100%;
            }
            .browser-actions .btn,
            .browser-actions .icon-btn,
            .filter-input {
                flex: 1;
            }
            .user-tray {
                flex-direction: column;
                align-items: stretch;
            }
            .selection-toolbar {
                width: calc(100% - 2.4rem);
                left: 1.2rem;
                transform: none;
            }
        }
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
                <div class="user-card">
                    <img src="{{ url_for('profile_photo', user_id=user['id']) }}" alt="Avatar" onerror="this.src='data:image/svg+xml;utf8,<svg xmlns=&quot;http://www.w3.org/2000/svg&quot; width=&quot;80&quot; height=&quot;80&quot; viewBox=&quot;0 0 24 24&quot; fill=&quot;%2325a2f3&quot; stroke=&quot;%234f46e5&quot; stroke-width=&quot;1.5&quot; stroke-linecap=&quot;round&quot; stroke-linejoin=&quot;round&quot;><path d=&quot;M20 21v-2a4 4 0 0 0-3-3.87&quot;/><path d=&quot;M4 21v-2a4 4 0 0 1 3-3.87&quot;/><circle cx=&quot;12&quot; cy=&quot;7&quot; r=&quot;4&quot;/></svg>';"/>
                    <div class="user-details">
                        <strong>{{ user['username'] }}</strong>
                        <span class="muted">{{ user['role'].replace('_',' ').title() }}</span>
                    </div>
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
                <div class="surface" style="border:1px solid rgba(99,102,241,0.18);">
                    <div class="grid">
                        {% for category, message in messages %}
                            <div class="upload-chip" style="border-color: rgba(99,102,241,0.2);">
                                <strong>{{ category|title }}</strong>
                                <span>{{ message }}</span>
                            </div>
                        {% endfor %}
                    </div>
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
"""

LOGIN_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Sign in · NimbusVault" %}
{% block content %}
<section class="surface" style="max-width: 460px; margin: 4.5rem auto; text-align:center;">
    <div class="grid" style="gap:1.4rem;">
        <div>
            <div class="brand-mark" style="margin:0 auto 1rem;">NV</div>
            <h1 style="margin-bottom:0.4rem;">Welcome back</h1>
            <p class="muted">Sign in to your unified workspace.</p>
        </div>
        <form action="{{ url_for('login') }}" method="post" autocomplete="off" class="grid" style="gap:0.9rem; text-align:left;">
            <div>
                <label for="username">Username</label>
                <input id="username" name="username" required placeholder="e.g. alex.morgan" autofocus>
            </div>
            <div>
                <label for="password">Password</label>
                <input id="password" type="password" name="password" required placeholder="••••••••">
            </div>
            <button class="btn btn-primary" type="submit">Sign in</button>
        </form>
    </div>
</section>
{% endblock %}
"""

DASHBOARD_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Dashboard · NimbusVault" %}
{% block content %}
<section class="surface">
    <div class="hero">
        <div>
            <h1>Workspace Overview</h1>
            <p class="muted">Monitor activity, storage, and collaboration health in real time.</p>
        </div>
        <div class="browser-actions">
            <a class="btn btn-primary" href="{{ url_for('files', scope='personal') }}">Open My Files</a>
            <a class="btn btn-outline" href="{{ url_for('files', scope='shared') }}">Browse Shared Folder</a>
        </div>
    </div>
</section>

<section class="grid grid-cols-4">
    <div class="metric-card">
        <span class="muted">Total Files</span>
        <span class="value">{{ stats.total_files }}</span>
        <span class="muted">Accessible within your scope</span>
    </div>
    <div class="metric-card">
        <span class="muted">Personal Storage</span>
        <span class="value">{{ stats.storage_used|humansize }}</span>
        <span class="muted">of {{ stats.quota|humansize if stats.quota else 'Unlimited' }}</span>
        {% if stats.quota %}
        <div class="usage-bar" aria-hidden="true">
            <span style="width: {{ stats.usage_percent }}%;"></span>
        </div>
        <span class="muted" style="font-size:0.78rem;">{{ stats.usage_percent }}% utilised</span>
        {% endif %}
    </div>
    <div class="metric-card">
        <span class="muted">Shared Folder Footprint</span>
        <span class="value">{{ stats.shared_storage|humansize }}</span>
        <span class="muted">Organisation-wide usage</span>
    </div>
    <div class="metric-card">
        <span class="muted">Active Shares</span>
        <span class="value">{{ stats.active_shares }}</span>
        <span class="muted">{{ stats.guest_shares }} guest • {{ stats.mention_shares }} internal</span>
    </div>
</section>

<section class="grid grid-cols-2">
    <div class="surface">
        <div class="browser-header" style="margin-bottom:1rem;">
            <div>
                <h2 style="margin-bottom:0.3rem;">Recent Files</h2>
                <p class="muted">Latest files in your accessible folders.</p>
            </div>
        </div>
        {% if recent_uploads %}
        <div class="scroll-panel">
            <div class="grid">
                {% for file in recent_uploads %}
                <div class="item-card" style="grid-template-rows:auto;">
                    <div class="item-body">
                        <div class="item-name">{{ file['filename'] }}</div>
                        <div class="item-meta">
                            <span>{{ file['size']|humansize }}</span> ·
                            <span>{{ file['created_at']|humandate }}</span>
                            {% if g.user['role'] == 'super_admin' %}
                            · <span>Owner · {{ file['owner_name'] }}</span>
                            {% endif %}
                        </div>
                    </div>
                    <div class="item-actions">
                        <a class="icon-btn" href="{{ url_for('download_file', file_id=file['id']) }}">Download</a>
                        <a class="icon-btn" href="{{ url_for('preview_file', file_id=file['id']) }}" target="_blank">Preview</a>
                    </div>
                </div>
                {% endfor %}
            </div>
        </div>
        {% else %}
        <div class="empty-state">Files will appear here as soon as new files arrive.</div>
        {% endif %}
    </div>
    <div class="surface">
        <div class="browser-header" style="margin-bottom:1rem;">
            <div>
                <h2 style="margin-bottom:0.3rem;">Top Downloads</h2>
                <p class="muted">Most accessed assets.</p>
            </div>
        </div>
        {% if top_downloads %}
        <div class="scroll-panel">
            <div class="grid">
                {% for item in top_downloads %}
                <div class="item-card" style="grid-template-rows:auto;">
                    <div class="item-body">
                        <div class="item-name">{{ item['filename'] }}</div>
                        <div class="item-meta">
                            {{ item['download_count'] }} downloads · {{ item['size']|humansize }}
                        </div>
                    </div>
                    <div class="item-actions">
                        <a class="icon-btn" href="{{ url_for('download_file', file_id=item['id']) }}">Download</a>
                        <a class="icon-btn" href="{{ url_for('preview_file', file_id=item['id']) }}" target="_blank">Preview</a>
                    </div>
                </div>
                {% endfor %}
            </div>
        </div>
        {% else %}
        <div class="empty-state">Popularity insights will appear as activity builds.</div>
        {% endif %}
    </div>
</section>

<section class="grid grid-cols-2">
    <div class="surface">
        <h2 style="margin-bottom:0.75rem;">Storage Pulse</h2>
        <div class="grid grid-cols-2" style="gap:1rem;">
            <div class="metric-card" style="background:white;">
                <span class="muted">Private Space</span>
                <span class="value">{{ stats.private_storage|humansize }}</span>
                <span class="muted">Exclusive to you</span>
            </div>
            <div class="metric-card" style="background:white;">
                <span class="muted">Shared Folder</span>
                <span class="value">{{ stats.shared_storage|humansize }}</span>
                <span class="muted">Collaborative footprint</span>
            </div>
        </div>
        <div style="margin-top:1.1rem;">
            <span class="muted">Workspace utilisation</span>
            <div class="usage-bar" style="margin-top:0.6rem;">
                <span style="width: {{ stats.global_usage_percent }}%;"></span>
            </div>
            <span class="muted" style="font-size:0.8rem;">{{ stats.global_storage|humansize }} across the organisation</span>
        </div>
    </div>

    <div class="surface">
        <h2 style="margin-bottom:0.75rem;">Collaboration Signals</h2>
        <div class="grid" style="gap:0.9rem;">
            <div class="metric-card">
                <strong>Shared with you</strong>
                <span class="muted">{{ stats.recents.shared_with_me }} internal mentions</span>
            </div>
            <div class="metric-card">
                <strong>Shares initiated</strong>
                <span class="muted">{{ stats.recents.shared_by_me }} active shares</span>
            </div>
            <div class="metric-card">
                <strong>Guest downloads</strong>
                <span class="muted">{{ stats.recents.guest_downloads }} in the past 7 days</span>
            </div>
            <div class="metric-card">
                <strong>Messages exchanged</strong>
                <span class="muted">{{ stats.recents.messages_sent }} conversations logged</span>
            </div>
        </div>
    </div>
</section>
{% endblock %}
"""

FILES_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = heading ~ " · NimbusVault" %}
{% block content %}
<section class="surface" id="file-browser"
         data-folder-id="{{ target_folder['id'] }}"
         data-allow-upload="{{ '1' if can_upload else '0' }}"
         data-allow-create="{{ '1' if can_create_folder else '0' }}"
         data-scope="{{ scope }}"
         data-show-owner="{{ '1' if show_owner else '0' }}">
    <div class="browser-header">
        <div>
            <h1 style="margin-bottom:0.3rem;">{{ heading }}</h1>
            <p class="muted">{{ subheading }}</p>
        </div>
        <div class="browser-actions">
            <label class="filter-input">
                🔍
                <input id="search-input" type="search" placeholder="Search folders & files">
            </label>
            {% if can_upload %}
            <button class="btn btn-primary" id="btn-upload"><span>Upload files</span></button>
            <button class="btn btn-outline" id="btn-upload-folder">Upload folder</button>
            {% endif %}
            {% if can_create_folder %}
            <button class="btn btn-ghost" id="btn-folder">New folder</button>
            {% endif %}
            <input type="file" id="file-input" multiple hidden>
            <input type="file" id="folder-input" webkitdirectory directory multiple hidden>
        </div>
    </div>

    <div class="surface" style="margin-top:1.4rem;background:var(--surface-muted);" data-metrics>
        <div class="grid grid-cols-4" style="gap:1rem;">
            <div class="metric-card" style="box-shadow:none;">
                <span class="muted">Folders</span>
                <span class="value" id="metric-folders">—</span>
                <span class="muted" style="font-size:0.78rem;">Direct children</span>
            </div>
            <div class="metric-card" style="box-shadow:none;">
                <span class="muted">Files</span>
                <span class="value" id="metric-files">—</span>
                <span class="muted" style="font-size:0.78rem;">In this location</span>
            </div>
            <div class="metric-card" style="box-shadow:none;">
                <span class="muted">Storage</span>
                <span class="value" id="metric-storage">—</span>
                <span class="muted" style="font-size:0.78rem;">Aggregated size</span>
            </div>
            <div class="metric-card" style="box-shadow:none;">
                <span class="muted">Select All</span>
                <input type="checkbox" id="select-all-checkbox" style="width:24px;height:24px;accent-color:var(--accent);">
                <span class="muted" style="font-size:0.78rem;">Select all items</span>
            </div>
        </div>
    </div>

    <div class="surface" style="margin-top:1.4rem;">
        <div class="upload-report" id="upload-report"></div>
        {% if folders or files %}
            {% if folders %}
            <h2 style="margin-bottom:0.8rem;">Folders</h2>
            <div class="browser-grid" id="folder-grid">
                {% for folder in folders %}
                <div class="item-card" data-entity="folder" data-id="{{ folder.id }}" data-name="{{ folder.name|lower }}">
                    <div class="card-checkbox">
                        <input type="checkbox" class="item-select" data-type="folder" value="{{ folder.id }}">
                    </div>
                    <div class="item-thumb">📁</div>
                    <div class="item-body">
                        <div class="item-name">{{ folder.name }}</div>
                        <div class="item-meta">
                            {{ folder.folder_count }} folders · {{ folder.file_count }} files
                            {% if show_owner %}
                            · Owner · {{ folder.owner_name or "—" }}
                            {% endif %}
                            <br>Updated · {{ folder.updated_at|humandate }}
                        </div>
                    </div>
                    <div class="item-actions">
                        <a class="icon-btn" href="{{ url_for('view_folder', folder_id=folder.id) }}">Open</a>
                        {% if folder.can_share %}
                        <button class="icon-btn" data-action="share" data-type="folder" data-id="{{ folder.id }}">Share</button>
                        {% endif %}
                        {% if folder.can_rename %}
                        <button class="icon-btn" data-action="rename" data-type="folder" data-id="{{ folder.id }}" data-name="{{ folder.name }}">Rename</button>
                        {% endif %}
                        {% if folder.can_delete %}
                        <button class="icon-btn danger" data-action="delete-folder" data-id="{{ folder.id }}">Delete</button>
                        {% endif %}
                    </div>
                </div>
                {% endfor %}
            </div>
            {% endif %}

            {% if files %}
            <h2 style="margin:1.6rem 0 0.8rem;">Files</h2>
            <div class="browser-grid" id="file-grid">
                {% for file in files %}
                <div class="item-card" data-entity="file" data-id="{{ file.id }}" data-name="{{ file.filename|lower }}">
                    <div class="card-checkbox">
                        <input type="checkbox" class="item-select" data-type="file" value="{{ file.id }}">
                    </div>
                    <div class="item-thumb">📄</div>
                    <div class="item-body">
                        <div class="item-name">{{ file.filename }}</div>
                        <div class="item-meta">
                            {{ file.size|humansize }} · Uploaded {{ file.created_at|humandate }}
                            {% if show_owner %}
                            · Owner · {{ file.owner_name }}
                            {% endif %}
                            <br>Downloads · {{ file.download_count }}
                        </div>
                    </div>
                    <div class="item-actions">
                        <a class="icon-btn" href="{{ url_for('download_file', file_id=file.id) }}">Download</a>
                        <a class="icon-btn" href="{{ url_for('preview_file', file_id=file.id) }}" target="_blank">Preview</a>
                        {% if file.can_share %}
                        <button class="icon-btn" data-action="share" data-type="file" data-id="{{ file.id }}">Share</button>
                        {% endif %}
                        {% if file.can_rename %}
                        <button class="icon-btn" data-action="rename" data-type="file" data-id="{{ file.id }}" data-name="{{ file.filename }}">Rename</button>
                        {% endif %}
                        {% if file.can_delete %}
                        <button class="icon-btn danger" data-action="delete-file" data-id="{{ file.id }}">Delete</button>
                        {% endif %}
                    </div>
                </div>
                {% endfor %}
            </div>
            {% endif %}
        {% else %}
            <div class="empty-state">No files or folders here yet.</div>
        {% endif %}
    </div>
</section>

<div class="modal-backdrop" id="create-folder-modal">
    <div class="modal-card">
        <header>
            <h3>Create folder</h3>
            <button class="icon-btn" style="padding:0.25rem 0.5rem;" data-close-modal="create-folder-modal">×</button>
        </header>
        <form id="create-folder-form">
            <input type="hidden" name="parent_id" value="{{ target_folder['id'] }}">
            <div>
                <label for="folder-name">Folder name</label>
                <input id="folder-name" name="name" required placeholder="e.g. Project Horizon">
            </div>
            <div class="modal-actions">
                <button type="button" class="btn btn-ghost" data-close-modal="create-folder-modal">Cancel</button>
                <button type="submit" class="btn btn-primary">Create</button>
            </div>
        </form>
    </div>
</div>

<div class="modal-backdrop" id="rename-modal">
    <div class="modal-card">
        <header>
            <h3>Rename</h3>
            <button class="icon-btn" style="padding:0.25rem 0.5rem;" data-close-modal="rename-modal">×</button>
        </header>
        <form id="rename-form">
            <input type="hidden" name="item_type">
            <input type="hidden" name="item_id">
            <div>
                <label for="rename-input">Name</label>
                <input id="rename-input" name="name" required>
            </div>
            <div class="modal-actions">
                <button type="button" class="btn btn-ghost" data-close-modal="rename-modal">Cancel</button>
                <button type="submit" class="btn btn-primary">Save</button>
            </div>
        </form>
    </div>
</div>

<div class="modal-backdrop" id="share-modal">
    <div class="modal-card">
        <header>
            <h3>Share item</h3>
            <button class="icon-btn" style="padding:0.25rem 0.5rem;" data-close-modal="share-modal">×</button>
        </header>
        <form id="share-form">
            <input type="hidden" name="item_type">
            <input type="hidden" name="item_id">
            <div>
                <label for="share-type">Share mode</label>
                <select id="share-type" name="share_type" required>
                    <option value="mention">Mention teammates</option>
                    <option value="guest">Guest link</option>
                </select>
            </div>
            <div id="share-mention">
                <label for="share-recipients">Recipients</label>
                <select id="share-recipients" name="recipients" multiple size="6">
                    {% for u in shareable_users %}
                    <option value="{{ u['id'] }}">{{ u['username'] }}{% if u['role'] != 'user' %} · {{ u['role'].replace('_',' ').title() }}{% endif %}</option>
                    {% endfor %}
                </select>
                <small class="muted">Hold Ctrl/⌘ to select multiple teammates.</small>
            </div>
            <div id="share-guest" style="display:none;">
                <div style="display:flex; gap:0.8rem; flex-wrap:wrap;">
                    <div style="flex:1;">
                        <label for="share-expiry">Expiry (hours)</label>
                        <input type="number" id="share-expiry" name="expiry_hours" min="1" max="720" value="168">
                        <small class="muted">Leave blank for no expiry (defaults to 7 days).</small>
                    </div>
                    <div style="flex:1;">
                        <label for="share-access-mode">Access type</label>
                        <select id="share-access-mode" name="access_mode">
                            <option value="download">Download & preview</option>
                            <option value="stream">Stream only (video files)</option>
                        </select>
                        <small class="muted">Stream prevents downloads and opens directly.</small>
                    </div>
                </div>
                <div style="margin-top:0.8rem;">
                    <label><input type="checkbox" name="guest_password" value="1"> Require password for access</label>
                    <input type="text" id="guest-password" name="password" placeholder="Leave empty to auto-generate" style="margin-top:0.5rem;">
                    <small class="muted">Password will be shown after creation. Leave blank for auto-generated password.</small>
                </div>
            </div>
            <div>
                <label><input type="checkbox" name="can_edit" value="1"> Allow edit/upload access where supported</label>
            </div>
            <div class="modal-actions">
                <button type="button" class="btn btn-ghost" data-close-modal="share-modal">Cancel</button>
                <button type="submit" class="btn btn-primary">Share</button>
            </div>
        </form>
    </div>
</div>
{% endblock %}
{% block scripts %}
<script>
(function() {
    const browser = document.getElementById("file-browser");
    if (!browser) return;

    const allowUpload = browser.dataset.allowUpload === "1";
    const allowCreate = browser.dataset.allowCreate === "1";
    const folderId = browser.dataset.folderId;
    const report = document.getElementById("upload-report");
    const dropOverlay = document.getElementById("drop-overlay");
    const uploadInput = document.getElementById("file-input");
    const folderInput = document.getElementById("folder-input");
    const btnUpload = document.getElementById("btn-upload");
    const btnUploadFolder = document.getElementById("btn-upload-folder");
    const btnFolder = document.getElementById("btn-folder");
    const shareForm = document.getElementById("share-form");
    const renameForm = document.getElementById("rename-form");
    const shareTypeSelect = document.getElementById("share-type");
    const shareMention = document.getElementById("share-mention");
    const shareGuest = document.getElementById("share-guest");
    const searchInput = document.getElementById("search-input");
    const selectionToolbar = document.getElementById("selection-toolbar");
    const selectionCount = document.getElementById("selection-count");
    const downloadSelectionBtn = document.getElementById("download-selection");
    const clearSelectionBtn = document.getElementById("clear-selection");
    const selectAllCheckbox = document.getElementById("select-all-checkbox");

    let dropCounter = 0;
    let selectedItems = new Map();

    function updateSelectionToolbar() {
        const count = selectedItems.size;
        if (count > 0) {
            selectionToolbar.classList.add("active");
            selectionCount.textContent = `${count} selected`;
        } else {
            selectionToolbar.classList.remove("active");
        }
    }

    function clearSelection() {
        document.querySelectorAll(".item-select:checked").forEach(cb => {
            cb.checked = false;
            const card = cb.closest(".item-card");
            if (card) card.classList.remove("selected");
        });
        selectedItems.clear();
        selectAllCheckbox.checked = false;
        updateSelectionToolbar();
    }

    selectAllCheckbox?.addEventListener("change", (event) => {
        const isChecked = event.target.checked;
        document.querySelectorAll(".item-select").forEach(cb => {
            if (isChecked !== cb.checked) {
                cb.checked = isChecked;
                const card = cb.closest(".item-card");
                if (isChecked) {
                    card?.classList.add("selected");
                    selectedItems.set(`${cb.dataset.type}:${cb.value}`, { type: cb.dataset.type, id: cb.value });
                } else {
                    card?.classList.remove("selected");
                    selectedItems.delete(`${cb.dataset.type}:${cb.value}`);
                }
            }
        });
        updateSelectionToolbar();
    });

    clearSelectionBtn?.addEventListener("click", () => {
        clearSelection();
    });

    downloadSelectionBtn?.addEventListener("click", async () => {
        if (!selectedItems.size) {
            Toast.show("Select at least one item", "warning");
            return;
        }
        const items = Array.from(selectedItems.values());
        try {
            const response = await fetchJSON("{{ url_for('bulk_download') }}", {
                method: "POST",
                body: JSON.stringify({ items })
            });
            Toast.show("Preparing ZIP package…", "info");
            setTimeout(() => {
                window.location.href = response.download_url;
                clearSelection();
            }, 400);
        } catch (error) {
            Toast.show(error.message || "Unable to create ZIP", "error");
        }
    });

    document.addEventListener("change", (event) => {
        if (event.target.classList.contains("item-select")) {
            const checkbox = event.target;
            const card = checkbox.closest(".item-card");
            const id = checkbox.value;
            const type = checkbox.dataset.type;
            if (checkbox.checked) {
                card?.classList.add("selected");
                selectedItems.set(`${type}:${id}`, { type, id });
            } else {
                card?.classList.remove("selected");
                selectedItems.delete(`${type}:${id}`);
                selectAllCheckbox.checked = false;
            }
            updateSelectionToolbar();
        }
    });

    function filterItems(value) {
        const query = value.trim().toLowerCase();
        document.querySelectorAll("#folder-grid .item-card, #file-grid .item-card").forEach(card => {
            const name = card.dataset.name || "";
            if (!query || name.includes(query)) {
                card.classList.remove("hidden");
            } else {
                card.classList.add("hidden");
            }
        });
    }

    searchInput?.addEventListener("input", (event) => {
        filterItems(event.target.value);
    });

    if (allowUpload && btnUpload) {
        btnUpload.addEventListener("click", () => uploadInput.click());
        btnUploadFolder?.addEventListener("click", () => folderInput.click());
        uploadInput.addEventListener("change", (e) => {
            if (e.target.files.length) handleUpload(e.target.files);
            uploadInput.value = "";
        });
        folderInput?.addEventListener("change", (e) => {
            if (e.target.files.length) handleUpload(e.target.files, true);
            folderInput.value = "";
        });

        document.addEventListener("dragenter", (event) => {
            event.preventDefault();
            dropCounter++;
            dropOverlay.classList.add("active");
        });

        document.addEventListener("dragleave", (event) => {
            event.preventDefault();
            dropCounter = Math.max(dropCounter - 1, 0);
            if (dropCounter === 0) dropOverlay.classList.remove("active");
        });

        document.addEventListener("dragover", (event) => {
            event.preventDefault();
        });

        document.addEventListener("drop", (event) => {
            event.preventDefault();
            dropCounter = 0;
            dropOverlay.classList.remove("active");
            if (!event.dataTransfer.files.length) return;
            handleUpload(event.dataTransfer.files, true);
        });
    }

    if (allowCreate && btnFolder) {
        btnFolder.addEventListener("click", () => {
            Modal.show("create-folder-modal");
            setTimeout(() => document.getElementById("folder-name")?.focus(), 180);
        });
    }

    shareTypeSelect?.addEventListener("change", () => {
        if (shareTypeSelect.value === "guest") {
            shareMention.style.display = "none";
            shareGuest.style.display = "block";
        } else {
            shareMention.style.display = "block";
            shareGuest.style.display = "none";
        }
    });

    document.addEventListener("click", (event) => {
        const action = event.target.getAttribute("data-action");
        if (!action) return;

        const itemId = event.target.getAttribute("data-id");
        const itemType = event.target.getAttribute("data-type");
        if (!itemId) return;

        if (action === "share") {
            shareForm.reset();
            shareForm.elements["item_type"].value = itemType;
            shareForm.elements["item_id"].value = itemId;
            shareTypeSelect.value = "mention";
            shareMention.style.display = "block";
            shareGuest.style.display = "none";
            Modal.show("share-modal");
        } else if (action === "rename") {
            renameForm.reset();
            renameForm.elements["item_type"].value = itemType;
            renameForm.elements["item_id"].value = itemId;
            const name = event.target.getAttribute("data-name");
            renameForm.elements["name"].value = name || "";
            Modal.show("rename-modal");
        } else if (action === "delete-file") {
            if (!confirm("Delete this file? This cannot be undone.")) return;
            fetchJSON(`{{ url_for('delete_file', file_id=0)[:-1] }}${itemId}`, { method: "DELETE" })
                .then(() => {
                    Toast.show("File removed", "success");
                    setTimeout(() => window.location.reload(), 600);
                })
                .catch(err => Toast.show(err.message || "Unable to delete", "error"));
        } else if (action === "delete-folder") {
            if (!confirm("Delete this folder and all nested files?")) return;
            fetchJSON(`{{ url_for('delete_folder', folder_id=0)[:-1] }}${itemId}`, { method: "DELETE" })
                .then(() => {
                    Toast.show("Folder deleted", "success");
                    setTimeout(() => window.location.reload(), 600);
                })
                .catch(err => Toast.show(err.message || "Unable to delete folder", "error"));
        }
    });

    shareForm?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const data = new FormData(shareForm);
        const payload = {
            item_type: data.get("item_type"),
            item_id: data.get("item_id"),
            share_type: data.get("share_type"),
            can_edit: data.get("can_edit") ? true : false,
            access_mode: data.get("access_mode") || "download",
        };
        if (payload.share_type === "mention") {
            payload.recipients = data.getAll("recipients");
            if (!payload.recipients.length) {
                Toast.show("Select at least one teammate", "warning");
                return;
            }
        } else {
            const expiry = data.get("expiry_hours");
            if (expiry) payload.expiry_hours = parseInt(expiry, 10);
            payload.guest_password = data.get("guest_password") ? true : false;
            const password = data.get("password");
            if (password) payload.password = password;
        }
        try {
            const response = await fetchJSON("{{ url_for('create_share') }}", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            Toast.show("Share created", "success");
            if (response.token_link) {
                copyToClipboard(response.token_link);
                Toast.show("Guest link copied", "info");
            }
            if (response.password) {
                copyToClipboard(response.password);
                Toast.show("Password copied: " + response.password, "info");
            }
            Modal.hide("share-modal");
        } catch (error) {
            Toast.show(error.message || "Unable to share", "error");
        }
    });

    renameForm?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const data = new FormData(renameForm);
        const name = data.get("name", "").trim();
        if (!name) {
            Toast.show("Name cannot be empty", "warning");
            return;
        }
        const itemId = data.get("item_id");
        const itemType = data.get("item_type");
        const endpoint = itemType === "file"
            ? `{{ url_for('rename_file', file_id=0)[:-1] }}${itemId}`
            : `{{ url_for('rename_folder', folder_id=0)[:-1] }}${itemId}`;
        try {
            await fetchJSON(endpoint, {
                method: "PATCH",
                body: JSON.stringify({ name })
            });
            Toast.show("Renamed successfully", "success");
            Modal.hide("rename-modal");
            setTimeout(() => window.location.reload(), 600);
        } catch (error) {
            Toast.show(error.message || "Rename failed", "error");
        }
    });

    const createFolderForm = document.getElementById("create-folder-form");
    createFolderForm?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const formData = new FormData(createFolderForm);
        try {
            await fetch("{{ url_for('create_folder') }}", {
                method: "POST",
                body: formData,
                headers: { "X-Requested-With": "XMLHttpRequest" }
            }).then(res => {
                if (!res.ok) throw new Error("Unable to create folder");
            });
            Toast.show("Folder created", "success");
            Modal.hide("create-folder-modal");
            setTimeout(() => window.location.reload(), 600);
        } catch (error) {
            Toast.show(error.message || "Unable to create folder", "error");
        }
    });

    async function handleUpload(fileList, isFolderUpload = false) {
        const files = Array.from(fileList);
        for (const file of files) {
            const relativePath = isFolderUpload ? (file.webkitRelativePath || file.relativePath || "") : "";
            await uploadSingle(file, relativePath);
        }
        setTimeout(() => window.location.reload(), 900);
    }

    function uploadSingle(file, relativePath = "") {
        return new Promise((resolve) => {
            const formData = new FormData();
            formData.append("file", file);
            formData.append("target_folder_id", folderId);
            formData.append("relative_path", relativePath || "");

            const chip = document.createElement("div");
            chip.className = "upload-chip";
            chip.innerHTML = `
                <div style="display:flex;justify-content:space-between;align-items:center;gap:0.6rem;">
                    <strong>${file.name}</strong>
                    <span class="muted">${formatBytes(file.size)}</span>
                </div>
                <div class="progress-track"><span></span></div>
                <div class="muted" style="font-size:0.78rem;">Queued…</div>
            `;
            report?.prepend(chip);
            const bar = chip.querySelector(".progress-track span");
            const status = chip.querySelector(".muted:last-child");

            const xhr = new XMLHttpRequest();
            xhr.open("POST", "{{ url_for('upload_files') }}");
            xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
            xhr.upload.addEventListener("progress", (event) => {
                if (event.lengthComputable) {
                    const percent = (event.loaded / event.total) * 100;
                    bar.style.width = percent + "%";
                    status.textContent = `Uploading… ${percent.toFixed(0)}%`;
                }
            });
            xhr.onreadystatechange = function() {
                if (xhr.readyState === XMLHttpRequest.DONE) {
                    if (xhr.status >= 200 && xhr.status < 300) {
                        bar.style.width = "100%";
                        status.textContent = "Processing…";
                        Toast.show(`Uploaded ${file.name}`, "success");
                        resolve();
                    } else {
                        let msg = "Upload failed";
                        try {
                            const res = JSON.parse(xhr.responseText);
                            msg = res.error || res.message || msg;
                        } catch (err) {}
                        status.textContent = msg;
                        bar.style.background = "rgba(248, 113, 113, 0.6)";
                        Toast.show(msg, "error");
                        resolve();
                    }
                }
            };
            xhr.send(formData);
        });
    }

    async function refreshMetrics() {
        try {
            const data = await fetchJSON(`{{ url_for('folder_metrics') }}?folder_id=${folderId}`);
            document.getElementById("metric-folders").textContent = data.folders;
            document.getElementById("metric-files").textContent = data.files;
            document.getElementById("metric-storage").textContent = formatBytes(data.size);
        } catch (err) {
            /* silent */
        }
    }

    refreshMetrics();
    setInterval(refreshMetrics, 12000);
})();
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
    <div class="browser-header">
        <div>
            <h1 style="margin-bottom:0.3rem;">Share Center</h1>
            <p class="muted">Audit and manage every shared item across your workspace.</p>
        </div>
        <div class="browser-actions">
            <a class="btn btn-outline" href="{{ url_for('files', scope='personal') }}">Go to My Files</a>
        </div>
    </div>
</section>

<section class="grid grid-cols-2">
    <div class="surface">
        <div class="browser-header" style="margin-bottom:1rem;">
            <div>
                <h2 style="margin-bottom:0.3rem;">Shared by me</h2>
                <p class="muted">{{ shares_created|length }} active items</p>
            </div>
        </div>
        {% if shares_created %}
        <div class="grid">
            {% for share in shares_created %}
            <div class="item-card" style="grid-template-rows:auto;">
                <div class="item-body">
                    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.6rem;">
                        <div>
                            <div class="item-name">{{ share.item_name }}</div>
                            <div class="item-meta">
                                {{ share.item_type.title() }} · {{ share.visibility.title() }}
                            </div>
                        </div>
                        <span class="badge">{{ share.share_type|title }}</span>
                    </div>
                    {% if share.share_type == 'mention' %}
                    <div class="item-meta">
                        {% for name in share.recipients %}
                        <span class="pill">👥 {{ name }}</span>
                        {% endfor %}
                    </div>
                    {% else %}
                    <div class="item-meta" style="display:flex;flex-wrap:wrap;gap:0.6rem;align-items:center;flex-direction:column;">
                        <div style="display:flex;flex-wrap:wrap;gap:0.6rem;align-items:center;width:100%;">
                            <span class="tag">{{ 'Stream only' if share.access_mode == 'stream' else 'Download' }}</span>
                            {% if share.password_protected %}
                            <span class="tag" style="background:rgba(239,68,68,0.12);color:#b91c1c;">🔒 Password Protected</span>
                            {% endif %}
                            <code style="background:var(--surface-muted);padding:0.3rem 0.6rem;border-radius:var(--radius-sm);flex:1;word-break:break-all;">{{ share.token }}</code>
                            <button class="icon-btn" data-copy="{{ share.link }}">Copy link</button>
                            {% if share.access_mode == 'download' %}
                            <a class="icon-btn" href="{{ share.link }}" target="_blank">Open</a>
                            {% else %}
                            <a class="icon-btn" href="{{ share.link }}" target="_blank">Stream</a>
                            {% endif %}
                        </div>
                        {% if share.qr_code %}
                        <div class="qr-code-display">
                            <img src="{{ share.qr_code }}" alt="QR Code" title="QR Code for share link">
                        </div>
                        {% endif %}
                    </div>
                    {% if share.expires_at %}
                    <span class="muted" style="font-size:0.78rem;">Expires {{ share.expires_at|humandate }}</span>
                    {% endif %}
                    {% endif %}
                </div>
                <div class="item-actions">
                    <button class="icon-btn danger" data-revoke="{{ share.id }}">Revoke</button>
                </div>
            </div>
            {% endfor %}
        </div>
        {% else %}
        <div class="empty-state">You haven't shared anything yet.</div>
        {% endif %}
    </div>

    <div class="surface">
        <div class="browser-header" style="margin-bottom:1rem;">
            <div>
                <h2 style="margin-bottom:0.3rem;">Shared with me</h2>
                <p class="muted">{{ shares_received|length }} items accessible</p>
            </div>
        </div>
        {% if shares_received %}
        <div class="grid" style="gap:0.9rem;">
            {% for share in shares_received %}
            <div class="item-card" style="grid-template-rows:auto;">
                <div class="item-name">{{ share.item_name }}</div>
                <div class="item-meta">
                    Owner · {{ share.owner_name }} · {{ share.item_type.title() }} · Shared {{ share.created_at|humandate }}
                </div>
                <div class="item-actions">
                    {% if share.item_type == 'file' %}
                    <a class="icon-btn" href="{{ url_for('download_file', file_id=share.item_id) }}">Download</a>
                    <a class="icon-btn" href="{{ url_for('preview_file', file_id=share.item_id) }}" target="_blank">Preview</a>
                    {% else %}
                    <a class="icon-btn" href="{{ url_for('view_folder', folder_id=share.item_id) }}">Open folder</a>
                    {% endif %}
                </div>
            </div>
            {% endfor %}
        </div>
        {% else %}
        <div class="empty-state">Anything shared with you will appear here automatically.</div>
        {% endif %}
    </div>
</section>

{% endblock %}
{% block scripts %}
<script>
document.addEventListener("click", (event) => {
    const id = event.target.getAttribute("data-revoke");
    if (!id) return;
    if (!confirm("Revoke this share? Recipients lose access immediately.")) return;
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
<section class="surface">
    <div class="browser-header" style="margin-bottom:1.2rem;">
        <div>
            <h1 style="margin-bottom:0.3rem;">Messages</h1>
            <p class="muted">Collaborate instantly across your workspace. Share files and media seamlessly.</p>
        </div>
    </div>
    <div class="message-layout">
        <div class="conversation-list">
            <ul id="conversation-users">
                <li data-user="all" class="active">🌐 Everyone</li>
                {% for user in teammates %}
                <li data-user="{{ user['id'] }}">👤 {{ user['username'] }}</li>
                {% endfor %}
            </ul>
        </div>
        <div class="chat-surface">
            <div class="chat-messages" id="chat-messages">
                <div class="empty-state" id="empty-chat" style="margin:0;">Start the conversation with your first message.</div>
            </div>
            <div class="chat-compose">
                <form id="chat-form">
                    <textarea id="chat-text" placeholder="Type a message…"></textarea>
                    <div class="compose-actions">
                        <div style="display:flex; align-items:center; gap:0.8rem; flex-wrap:wrap;">
                            <label class="icon-btn" style="cursor:pointer;">
                                📎 Attach
                                <input type="file" id="chat-attachments" name="attachments" multiple hidden>
                            </label>
                            <div id="attachment-preview" class="upload-badge hidden"></div>
                        </div>
                        <div style="display:flex; gap:0.6rem;">
                            <input type="hidden" id="chat-recipient" value="all">
                            <button class="btn btn-primary" type="submit" style="align-self:flex-end;">Send</button>
                        </div>
                    </div>
                </form>
            </div>
        </div>
    </div>
</section>
{% endblock %}
{% block scripts %}
<script>
(function() {
    const conversationList = document.getElementById("conversation-users");
    const chatMessages = document.getElementById("chat-messages");
    const chatForm = document.getElementById("chat-form");
    const chatText = document.getElementById("chat-text");
    const recipientInput = document.getElementById("chat-recipient");
    const attachmentInput = document.getElementById("chat-attachments");
    const attachmentPreview = document.getElementById("attachment-preview");
    let currentRecipient = "all";
    let pollInterval = null;

    function renderAttachmentPreview(files) {
        if (!files.length) {
            attachmentPreview.classList.add("hidden");
            attachmentPreview.innerHTML = "";
            return;
        }
        attachmentPreview.classList.remove("hidden");
        attachmentPreview.textContent = `${files.length} attachment${files.length > 1 ? 's' : ''} ready`;
    }

    attachmentInput.addEventListener("change", (event) => {
        renderAttachmentPreview(event.target.files);
    });

    conversationList.addEventListener("click", (event) => {
        const li = event.target.closest("li");
        if (!li) return;
        conversationList.querySelectorAll("li").forEach(item => item.classList.remove("active"));
        li.classList.add("active");
        currentRecipient = li.dataset.user;
        recipientInput.value = currentRecipient;
        fetchMessages();
    });

    chatForm.addEventListener("submit", (event) => {
        event.preventDefault();
        const message = chatText.value.trim();
        const files = attachmentInput.files;
        if (!message && files.length === 0) {
            Toast.show("Add a message or attachment", "warning");
            return;
        }
        const formData = new FormData();
        formData.append("body", message);
        formData.append("recipient", currentRecipient === "all" ? "" : currentRecipient);
        Array.from(files).forEach(file => {
            formData.append("attachments", file);
        });
        fetch("{{ url_for('send_message') }}", {
            method: "POST",
            body: formData,
            headers: { "X-Requested-With": "XMLHttpRequest" }
        }).then(res => {
            if (!res.ok) throw res;
            return res.json();
        }).then(() => {
            chatText.value = "";
            attachmentInput.value = "";
            renderAttachmentPreview([]);
            fetchMessages(true);
            Toast.show("Message sent", "success");
        }).catch(async err => {
            let msg = "Unable to send message";
            try {
                const data = await err.json();
                msg = data.error || data.message || msg;
            } catch (_) {}
            Toast.show(msg, "error");
        });
    });

    function renderAttachments(list, isSelf) {
        if (!list.length) return "";
        return `
            <div class="message-attachments">
                ${list.map(item => {
                    if (item.is_media && item.mime_type.startsWith("image/")) {
                        return `<div class="attachment-card"><div class="attachment-preview"><img src="${item.url}" alt="${item.filename}" style="max-width:100%;"></div></div>`;
                    }
                    if (item.is_media && item.mime_type.startsWith("video/")) {
                        return `<div class="attachment-card"><div class="attachment-preview"><video controls src="${item.url}" style="width:100%;border:none;max-width:100%;"></video></div></div>`;
                    }
                    if (item.is_media && item.mime_type.startsWith("audio/")) {
                        return `<div class="attachment-card" style="padding:0.6rem;"><audio controls style="width:100%;"><source src="${item.url}" type="${item.mime_type}"></audio></div>`;
                    }
                    return `<div class="attachment-card" style="padding:0.7rem;"><a href="${item.url}" target="_blank" style="display:flex;justify-content:space-between;align-items:center;gap:0.8rem;"><span>${item.filename}</span><span class="pill">${formatBytes(item.size)}</span></a></div>`;
                }).join("")}
            </div>
        `;
    }

    function renderMessages(items) {
        chatMessages.innerHTML = "";
        if (!items.length) {
            const empty = document.createElement("div");
            empty.className = "empty-state";
            empty.textContent = "No messages yet. Start the conversation!";
            chatMessages.appendChild(empty);
            return;
        }
        items.forEach((msg) => {
            const bubble = document.createElement("div");
            bubble.className = "message-bubble" + (msg.self ? " self" : "");
            bubble.innerHTML = `
                <div>${msg.body || '(No text)'}</div>
                ${renderAttachments(msg.attachments || [], msg.self)}
                <div class="message-footer">${msg.sender} · ${msg.time}</div>
            `;
            chatMessages.appendChild(bubble);
        });
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    function fetchMessages(forceScroll = false) {
        fetchJSON("{{ url_for('fetch_messages') }}" + `?recipient=${currentRecipient}`)
            .then(data => {
                renderMessages(data.messages);
                if (forceScroll) chatMessages.scrollTop = chatMessages.scrollHeight;
            })
            .catch(() => {});
    }

    fetchMessages();
    pollInterval = setInterval(fetchMessages, 6000);
})();
</script>
{% endblock %}
"""

SETTINGS_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Settings · NimbusVault" %}
{% block content %}
<section class="surface">
    <div class="browser-header" style="margin-bottom:1.2rem;">
        <div>
            <h1 style="margin-bottom:0.3rem;">Settings</h1>
            <p class="muted">Personalise your profile, security preferences, and workspace hygiene.</p>
        </div>
    </div>
    <div class="grid grid-cols-2">
        <div class="surface" style="background:var(--surface-muted); box-shadow:none;">
            <h3>Profile</h3>
            <div style="display:flex; gap:1rem; flex-wrap:wrap; align-items:center;">
                <img class="profile-avatar" src="{{ url_for('profile_photo', user_id=g.user['id']) }}" alt="Profile picture" style="width:120px;height:120px;border-radius:20px;border:3px solid rgba(99,102,241,0.2);" onerror="this.src='data:image/svg+xml;utf8,<svg xmlns=&quot;http://www.w3.org/2000/svg&quot; width=&quot;128&quot; height=&quot;128&quot; viewBox=&quot;0 0 24 24&quot; fill=&quot;%2325a2f3&quot; stroke=&quot;%234f46e5&quot; stroke-width=&quot;1.5&quot; stroke-linecap=&quot;round&quot; stroke-linejoin=&quot;round&quot;><path d=&quot;M20 21v-2a4 4 0 0 0-3-3.87&quot;/><path d=&quot;M4 21v-2a4 4 0 0 1 3-3.87&quot;/><circle cx=&quot;12&quot; cy=&quot;7&quot; r=&quot;4&quot;/></svg>';"/>
                <form action="{{ url_for('update_avatar') }}" method="post" enctype="multipart/form-data" class="grid" style="gap:0.6rem;">
                    <div>
                        <label for="avatar">Change avatar</label>
                        <input type="file" name="avatar" id="avatar" accept="image/*" required>
                    </div>
                    <button class="btn btn-primary" type="submit">Upload avatar</button>
                </form>
            </div>
        </div>

        <div class="surface" style="background:var(--surface-muted); box-shadow:none;">
            <h3>Update username</h3>
            <form action="{{ url_for('update_username') }}" method="post" class="grid" style="gap:0.75rem;">
                <div>
                    <label for="username">New username</label>
                    <input id="username" name="username" required value="{{ g.user['username'] }}">
                </div>
                <button class="btn btn-primary" type="submit">Save changes</button>
            </form>
        </div>

        <div class="surface" style="background:var(--surface-muted); box-shadow:none;">
            <h3>Change password</h3>
            <form action="{{ url_for('update_password') }}" method="post" class="grid" style="gap:0.75rem;">
                <div>
                    <label for="current_password">Current password</label>
                    <input type="password" name="current_password" id="current_password" required>
                </div>
                <div>
                    <label for="new_password">New password</label>
                    <input type="password" name="new_password" id="new_password" minlength="8" required>
                </div>
                <div>
                    <label for="confirm_password">Confirm new password</label>
                    <input type="password" name="confirm_password" id="confirm_password" required>
                </div>
                <button class="btn btn-primary" type="submit">Update password</button>
            </form>
        </div>

        <div class="surface" style="background:var(--surface-muted); box-shadow:none;">
            <h3>Storage overview</h3>
            <p>You are using <strong>{{ usage.used|humansize }}</strong> of <strong>{{ usage.quota|humansize if usage.quota else 'Unlimited' }}</strong>.</p>
            <div class="usage-bar" style="margin-top:0.8rem;">
                <span style="width: {{ usage.percent }}%;"></span>
            </div>
            <p class="muted" style="font-size:0.82rem;margin-top:0.6rem;">Need more storage? Contact an administrator.</p>
            <form action="{{ url_for('clean_private_space') }}" method="post" style="margin-top:1rem;" id="clean-space-form">
                <label for="clean-password" style="display:block;margin-bottom:0.5rem;">Enter your password to confirm</label>
                <input type="password" id="clean-password" name="password" required placeholder="Your password">
                <button type="submit" class="btn btn-danger" style="margin-top:0.5rem;">Clean private space</button>
                <p class="muted" style="font-size:0.78rem;">This will permanently delete all files in your private workspace.</p>
            </form>
        </div>
    </div>
</section>
<script>
document.getElementById("clean-space-form")?.addEventListener("submit", (e) => {
    if (!confirm("This will permanently delete all files in your private space. This cannot be undone. Continue?")) {
        e.preventDefault();
    }
});
</script>
{% endblock %}
"""

ADMIN_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Admin Panel · NimbusVault" %}
{% block content %}
<section class="surface">
    <div class="browser-header" style="margin-bottom:1.2rem;">
        <div>
            <h1 style="margin-bottom:0.3rem;">Admin Control Centre</h1>
            <p class="muted">Manage users, quotas, device logs and overall governance.</p>
        </div>
        <div class="browser-actions">
            <a class="btn btn-outline" href="{{ url_for('admin_activity') }}">View activity log</a>
            <a class="btn btn-outline" href="{{ url_for('export_devices') }}">Export devices</a>
            {% if g.user['role'] == 'super_admin' %}
            <button class="btn btn-outline" id="backup-db-btn">Backup Database</button>
            <button class="btn btn-outline" id="import-db-btn">Import Database</button>
            <button class="btn btn-primary" id="add-user-btn">Add user</button>
            {% endif %}
        </div>
    </div>

    <div class="surface" style="margin-top:1.4rem;">
        <h2>User directory</h2>
        <div class="responsive-table" style="overflow-x:auto;">
            <table id="users-table">
                <thead>
                    <tr>
                        <th>User</th>
                        <th>Role</th>
                        <th>Status</th>
                        <th>Quota (GB)</th>
                        <th>Used</th>
                        <th>Joined</th>
                        <th>Last seen</th>
                        <th>Controls</th>
                    </tr>
                </thead>
                <tbody>
                    {% for user in users %}
                    <tr data-user-id="{{ user['id'] }}">
                        <td>{{ user['username'] }}</td>
                        <td><span class="badge">{{ user['role'].replace('_',' ') }}</span></td>
                        <td><span class="pill" style="background: {{ 'rgba(16,185,129,0.12)' if user['is_active'] else 'rgba(239,68,68,0.16)' }};">
                            {{ 'Active' if user['is_active'] else 'Blocked' }}
                        </span></td>
                        <td>{{ user['quota_mb'] }}</td>
                        <td>{{ user['used_bytes']|humansize }}</td>
                        <td>{{ user['created_at']|humandate }}</td>
                        <td>{{ user['last_login']|humandate if user['last_login'] else '—' }}</td>
                        <td>
                            <div class="item-actions">
                                {% if g.user['role'] == 'super_admin' and user['id'] != g.user['id'] and not user['is_super_admin'] %}
                                    <button class="icon-btn" data-action="role" data-user="{{ user['id'] }}">Role</button>
                                    <button class="icon-btn" data-action="quota" data-user="{{ user['id'] }}">Quota</button>
                                    <button class="icon-btn" data-action="toggle" data-user="{{ user['id'] }}">{{ 'Disable' if user['is_active'] else 'Enable' }}</button>
                                    <button class="icon-btn" data-action="clear-storage" data-user="{{ user['id'] }}">Clear storage</button>
                                    <button class="icon-btn danger" data-action="delete" data-user="{{ user['id'] }}">Delete</button>
                                {% elif g.user['role'] == 'admin' and not user['is_super_admin'] %}
                                    <button class="icon-btn" data-action="quota" data-user="{{ user['id'] }}">Quota</button>
                                    <button class="icon-btn" data-action="toggle" data-user="{{ user['id'] }}">{{ 'Disable' if user['is_active'] else 'Enable' }}</button>
                                    <button class="icon-btn" data-action="clear-storage" data-user="{{ user['id'] }}">Clear storage</button>
                                {% endif %}
                            </div>
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>

    <div class="surface" style="margin-top:1.4rem;">
        <div class="browser-header">
            <h2>Connected devices</h2>
        </div>
        {% if devices %}
        <div class="responsive-table" style="overflow-x:auto;">
            <table>
                <thead>
                    <tr>
                        <th>User</th>
                        <th>IP</th>
                        <th>User agent</th>
                        <th>Logged</th>
                    </tr>
                </thead>
                <tbody>
                    {% for device in devices %}
                    <tr>
                        <td>{{ device['username'] }}</td>
                        <td>{{ device['ip'] }}</td>
                        <td style="max-width:320px;">{{ device['user_agent'] }}</td>
                        <td>{{ device['created_at']|humandate }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
        {% else %}
        <div class="empty-state">No device activity captured yet.</div>
        {% endif %}
    </div>
</section>

<div class="modal-backdrop" id="import-db-modal">
    <div class="modal-card">
        <header>
            <h3>Import Database</h3>
            <button class="icon-btn" style="padding:0.25rem 0.5rem;" data-close-modal="import-db-modal">×</button>
        </header>
        <form id="import-db-form" enctype="multipart/form-data">
            <div>
                <label for="db-file">Select backup file</label>
                <input type="file" id="db-file" name="db_file" accept=".db" required>
            </div>
            <div class="modal-actions">
                <button type="button" class="btn btn-ghost" data-close-modal="import-db-modal">Cancel</button>
                <button class="btn btn-primary" type="submit">Import</button>
            </div>
        </form>
    </div>
</div>

{% if g.user['role'] == 'super_admin' %}
<div class="modal-backdrop" id="add-user-modal">
    <div class="modal-card">
        <header>
            <h3>Add user</h3>
            <button class="icon-btn" style="padding:0.25rem 0.5rem;" data-close-modal="add-user-modal">×</button>
        </header>
        <form id="add-user-form">
            <div>
                <label for="new-username">Username</label>
                <input id="new-username" name="username" required>
            </div>
            <div>
                <label for="new-password">Password</label>
                <input id="new-password" name="password" required minlength="8">
            </div>
            <div>
                <label for="new-role">Role</label>
                <select id="new-role" name="role">
                    <option value="user">User</option>
                    <option value="admin">Admin</option>
                </select>
            </div>
            <div>
                <label for="new-quota">Quota (GB)</label>
                <input id="new-quota" name="quota" type="number" min="1" value="20">
            </div>
            <div class="modal-actions">
                <button type="button" class="btn btn-ghost" data-close-modal="add-user-modal">Cancel</button>
                <button class="btn btn-primary" type="submit">Create</button>
            </div>
        </form>
    </div>
</div>
{% endif %}
{% endblock %}
{% block scripts %}
<script>
(function() {
    const addUserBtn = document.getElementById("add-user-btn");
    const addUserForm = document.getElementById("add-user-form");
    const backupBtn = document.getElementById("backup-db-btn");
    const importBtn = document.getElementById("import-db-btn");
    const importForm = document.getElementById("import-db-form");

    backupBtn?.addEventListener("click", async () => {
        try {
            const response = await fetch("{{ url_for('backup_database') }}", {
                method: "POST",
                headers: { "X-Requested-With": "XMLHttpRequest" }
            });
            if (!response.ok) throw new Error("Backup failed");
            const blob = await response.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `nimbusvault_backup_${new Date().getTime()}.db`;
            document.body.appendChild(a);
            a.click();
            window.URL.revokeObjectURL(url);
            document.body.removeChild(a);
            Toast.show("Database backed up", "success");
        } catch (err) {
            Toast.show(err.message || "Backup failed", "error");
        }
    });

    importBtn?.addEventListener("click", () => Modal.show("import-db-modal"));

    importForm?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const formData = new FormData(importForm);
        try {
            const response = await fetch("{{ url_for('import_database') }}", {
                method: "POST",
                body: formData,
                headers: { "X-Requested-With": "XMLHttpRequest" }
            });
            if (!response.ok) throw new Error("Import failed");
            Toast.show("Database imported successfully", "success");
            Modal.hide("import-db-modal");
            setTimeout(() => window.location.reload(), 1000);
        } catch (err) {
            Toast.show(err.message || "Import failed", "error");
        }
    });

    addUserBtn?.addEventListener("click", () => Modal.show("add-user-modal"));

    addUserForm?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const data = Object.fromEntries(new FormData(addUserForm).entries());
        data.quota = parseInt(data.quota, 10);
        try {
            await fetchJSON("{{ url_for('admin_add_user') }}", {
                method: "POST",
                body: JSON.stringify(data)
            });
            Toast.show("User created", "success");
            Modal.hide("add-user-modal");
            setTimeout(() => window.location.reload(), 600);
        } catch (err) {
            Toast.show(err.message || "Unable to create user", "error");
        }
    });

    document.addEventListener("click", (event) => {
        const btn = event.target.closest("[data-action]");
        if (!btn) return;
        const userId = btn.getAttribute("data-user");
        const action = btn.getAttribute("data-action");
        let payload = {};
        if (action === "role") {
            const role = prompt("Enter role (user/admin):");
            if (!role) return;
            payload.role = role.trim();
        } else if (action === "quota") {
            const quota = prompt("Enter quota in GB:");
            if (!quota) return;
            payload.quota = parseInt(quota, 10);
        } else if (action === "toggle") {
            payload.toggle = true;
        } else if (action === "clear-storage") {
            if (!confirm("Clear all private space data for this user? This cannot be undone.")) return;
            payload.clear_storage = true;
        } else if (action === "delete") {
            if (!confirm("Delete user? Data remains on disk unless manually purged.")) return;
            payload.delete = true;
        }
        fetchJSON(`{{ url_for('admin_update_user', user_id=0)[:-1] }}${userId}`, {
            method: "POST",
            body: JSON.stringify(payload)
        }).then(() => {
            Toast.show("Updated", "success");
            setTimeout(() => window.location.reload(), 600);
        }).catch(err => Toast.show(err.message || "Action failed", "error"));
    });
})();
</script>
{% endblock %}
"""

ADMIN_ACTIVITY_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Activity Log · NimbusVault" %}
{% block content %}
<section class="surface">
    <div class="browser-header">
        <div>
            <h1 style="margin-bottom:0.3rem;">Detailed Activity Log</h1>
            <p class="muted">Review every action across the workspace with filters and search.</p>
        </div>
        <div class="browser-actions">
            <label class="filter-input">
                🔍
                <input id="activity-search" type="search" placeholder="Search activity">
            </label>
        </div>
    </div>
</section>

<section class="surface">
    <div class="responsive-table" style="overflow-x:auto;">
        <table id="activity-table">
            <thead>
                <tr>
                    <th>User</th>
                    <th>Action</th>
                    <th>Details</th>
                    <th>Timestamp</th>
                </tr>
            </thead>
            <tbody>
                {% for audit in audit_trail %}
                <tr>
                    <td>{{ audit['username'] or 'System' }}</td>
                    <td>{{ audit['action'] }}</td>
                    <td>{{ audit['details'] }}</td>
                    <td>{{ audit['created_at']|humandate }}</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>
</section>
{% endblock %}
{% block scripts %}
<script>
(function() {
    const searchInput = document.getElementById("activity-search");
    const rows = Array.from(document.querySelectorAll("#activity-table tbody tr"));

    function filterRows(value) {
        const query = value.trim().toLowerCase();
        rows.forEach(row => {
            const text = row.textContent.toLowerCase();
            row.style.display = query && !text.includes(query) ? "none" : "";
        });
    }

    searchInput?.addEventListener("input", (event) => {
        filterRows(event.target.value);
    });
})();
</script>
{% endblock %}
"""

PREVIEW_TEMPLATE = r"""
{% extends 'base.html' %}
{% set title = "Preview · " ~ file['filename'] %}
{% block content %}
<section class="surface">
    <div class="browser-header" style="margin-bottom:1rem;">
        <div>
            <h1 style="margin-bottom:0.3rem;">{{ file['filename'] }}</h1>
            <p class="muted">{{ file['size']|humansize }} · {{ file['mime_type'] or 'Unknown type' }}</p>
        </div>
        <div class="browser-actions">
            <a class="btn btn-primary" href="{{ url_for('download_file', file_id=file['id']) }}">Download</a>
            <button class="btn btn-outline" data-copy="{{ url_for('download_file', file_id=file['id'], _external=True) }}">Copy download link</button>
        </div>
    </div>
    <div class="surface" style="background:var(--surface-muted); margin-top:1.2rem; min-height:320px;">
        {% if file['mime_type'] and file['mime_type'].startswith('image/') %}
            <img src="{{ url_for('stream_file_content', file_id=file['id']) }}" alt="{{ file['filename'] }}" style="max-width:100%;border-radius:18px;">
        {% elif file['mime_type'] and file['mime_type'].startswith('video/') %}
            <video controls style="width:100%;border-radius:18px;">
                <source src="{{ url_for('stream_file_content', file_id=file['id']) }}" type="{{ file['mime_type'] }}">
                Your browser does not support HTML5 video.
            </video>
        {% elif file['mime_type'] and file['mime_type'].startswith('audio/') %}
            <audio controls style="width:100%;">
                <source src="{{ url_for('stream_file_content', file_id=file['id']) }}" type="{{ file['mime_type'] }}">
                Your browser does not support HTML5 audio.
            </audio>
        {% elif file['mime_type'] == 'application/pdf' %}
            <iframe src="{{ url_for('stream_file_content', file_id=file['id']) }}" style="width:100%;height:520px;border:none;border-radius:18px;"></iframe>
        {% elif file['mime_type'] and file['mime_type'].startswith('text/') %}
            <pre style="background:white;padding:1rem;border-radius:18px;max-height:520px;overflow:auto;">{{ preview_text }}</pre>
        {% else %}
            <div class="empty-state" style="margin:0;">Preview unavailable. Download to inspect offline.</div>
        {% endif %}
    </div>
</section>
{% endblock %}
"""

GUEST_SHARE_TEMPLATE = r"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Guest Share · NimbusVault</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        :root {
            --bg: #eef2ff;
            --surface: #ffffff;
            --border: #dbe1ff;
            --accent: #4f46e5;
            --text: #1f2937;
            --muted: #4b5563;
            --radius: 24px;
        }
        body {
            font-family: 'Inter', 'Segoe UI', sans-serif;
            background: linear-gradient(135deg, rgba(238,242,255,1), rgba(191,219,254,1));
            margin: 0;
            min-height: 100vh;
            color: var(--text);
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 2rem;
        }
        .share-container {
            width: min(720px, 96vw);
            background: var(--surface);
            border-radius: var(--radius);
            box-shadow: 0 32px 80px rgba(79,70,229,0.18);
            border: 1px solid var(--border);
            padding: clamp(1.8rem, 4vw, 2.6rem);
        }
        h1 {
            margin-top: 0;
            margin-bottom: 0.4rem;
            color: var(--accent);
            font-size: clamp(1.6rem, 2.8vw, 2.1rem);
        }
        .muted {
            color: var(--muted);
            margin-top: 0;
        }
        .item-list {
            margin-top: 1.6rem;
            display: grid;
            gap: 1rem;
        }
        .item-card {
            display: grid;
            gap: 0.8rem;
            background: rgba(79,70,229,0.08);
            border-radius: 18px;
            padding: 1rem 1.2rem;
            border: 1px solid rgba(79,70,229,0.18);
        }
        .item-card strong {
            font-size: 1.05rem;
        }
        .item-meta {
            font-size: 0.85rem;
            color: var(--muted);
        }
        .btn {
            padding: 0.6rem 1.2rem;
            border-radius: 14px;
            border: none;
            background: linear-gradient(135deg, #6366f1, #22d3ee);
            color: #ffffff;
            cursor: pointer;
            font-weight: 600;
            box-shadow: 0 16px 32px rgba(79, 70, 229, 0.24);
            text-align: center;
        }
        .btn:hover {
            transform: translateY(-1px);
        }
        .player {
            margin-top: 1.6rem;
            border-radius: 18px;
            overflow: hidden;
            background: rgba(79,70,229,0.08);
            padding: 1rem;
            border: 1px solid rgba(79,70,229,0.18);
        }
        video {
            width: 100%;
            border-radius: 14px;
        }
        .password-form {
            margin-top: 1.6rem;
            padding: 1.2rem;
            background: rgba(79,70,229,0.08);
            border-radius: 18px;
            border: 1px solid rgba(79,70,229,0.18);
        }
        .password-form input {
            width: 100%;
            padding: 0.65rem;
            border: 1px solid var(--border);
            border-radius: 12px;
            margin-bottom: 0.8rem;
        }
        footer {
            margin-top: 2rem;
            font-size: 0.78rem;
            color: var(--muted);
            text-align: center;
            letter-spacing: 0.08em;
        }
    </style>
</head>
<body>
    <div class="share-container">
        <h1>{{ heading }}</h1>
        <p class="muted">Shared by {{ owner_name }} · {{ created_at|humandate }}</p>
        
        {% if password_required %}
        <div class="password-form" id="password-form">
            <p style="margin-top:0;">This share is password protected. Enter password to access.</p>
            <input type="password" id="share-password" placeholder="Enter password" required>
            <button class="btn" onclick="submitPassword()">Access</button>
        </div>
        <div id="content" style="display:none;">
        {% else %}
        <div id="content">
        {% endif %}
            {% if stream_only %}
                {% if video_item %}
                <div class="player">
                    <video controls autoplay>
                        <source src="{{ url_for('guest_stream', token=token, file_id=video_item['id']) }}" type="{{ video_item['mime_type'] }}">
                        Your browser does not support HTML5 video.
                    </video>
                </div>
                {% else %}
                <p class="muted">The requested stream is unavailable.</p>
                {% endif %}
            {% else %}
                {% if items %}
                <div class="item-list">
                    {% for item in items %}
                    <div class="item-card">
                        <div>
                            <strong>{{ item['filename'] }}</strong>
                            <div class="item-meta">{{ item['size']|humansize }}</div>
                        </div>
                        <a class="btn" href="{{ url_for('guest_download', token=token, file_id=item['id']) }}">Download</a>
                    </div>
                    {% endfor %}
                </div>
                {% else %}
                <p class="muted">No downloadable items found.</p>
                {% endif %}
            {% endif %}
        </div>
        <footer>NimbusVault · Secure guest access</footer>
    </div>
    {% if password_required %}
    <script>
        function submitPassword() {
            const password = document.getElementById("share-password").value;
            if (!password) {
                alert("Please enter password");
                return;
            }
            fetch("{{ url_for('verify_guest_password', token=token) }}", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ password: password })
            })
            .then(res => res.json())
            .then(data => {
                if (data.success) {
                    document.getElementById("password-form").style.display = "none";
                    document.getElementById("content").style.display = "block";
                } else {
                    alert("Invalid password");
                }
            })
            .catch(() => alert("Error verifying password"));
        }
    </script>
    {% endif %}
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
    name = raw_name.replace("\\", "/").split("/")[-1]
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
    name = raw_name.strip().replace("\\", " ").replace("/", " ")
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