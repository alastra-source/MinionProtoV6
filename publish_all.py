#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
publish_all.py — полная авто-публикация MinionProtoV6 на GitHub.
Файл самодостаточен: содержит README, Wiki, LICENSE, requirements и .gitignore.
"""

import base64
import getpass
import os
import shutil
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path
from urllib.parse import quote

# UTF-8 в консоли Windows
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    import requests
except ImportError:
    print("Устанавливаю requests...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", "requests"])
    import requests

# ----------------------------------------------------------------------
# НАСТРОЙКИ
# ----------------------------------------------------------------------
OWNER = "alastra-source"
REPO = "MinionProtoV6"
DESC = (
    "MinionProto v6 — менеджер аддонов для Elder Scrolls Online (ESO) на основе Minion. "
    "Установка, обновление, зависимости Libs, бэкапы, диагностика."
)
TOPICS = [
    "eso", "elder-scrolls-online", "addon-manager", "minion",
    "python", "pyside6", "esoui",
]
API = "https://api.github.com"
SRC = Path(__file__).resolve().parent

# ----------------------------------------------------------------------
# README / Wiki / служебные файлы
# ----------------------------------------------------------------------
README = """# MinionProto v6 — Менеджер аддонов на основе Minion

**MinionProto v6** — графический менеджер аддонов для **The Elder Scrolls Online (ESO)**, вдохновлённый Minion.
Позволяет устанавливать, обновлять и удалять аддоны из каталога ESOUI, автоматически ставить зависимости (`DependsOn`), проверять совместимость с `APIVersion`, делать бэкапы/откаты и диагностировать манифесты и `Log.txt`.

## Возможности

- Каталог ESOUI с кэшем и офлайн-режимом
- Установка / обновление / удаление аддонов и `.zip`
- Автоустановка зависимостей (`DependsOn`, `AddOnVersion`)
- Обнаружение встроенных библиотек (embedded Libs)
- Бэкапы (до 5 на аддон) и откат
- Удаление неиспользуемых `Libs`
- Диагностика: `Log.txt`, автоопределение API, BOM, строки > 301 байт
- Бэкап `SavedVariables`
- Избранное, тёмная/светлая темы, фильтры и сортировка

## Установка

    git clone https://github.com/alastra-source/MinionProtoV6.git
    cd MinionProtoV6
    pip install -r requirements.txt
    python main.py

## Документация

Подробное руководство — в [Wiki](../../wiki).

## Лицензия

MIT
"""

REQUIREMENTS = "PySide6>=6.5.0\nrequests>=2.31.0\n"
GITIGNORE = "__pycache__/\n*.py[cod]\n*.log\n.venv/\nvenv/\n.idea/\n.vscode/\n.DS_Store\nThumbs.db\n.token\n"
LICENSE = """MIT License

Copyright (c) 2026 alastra-source

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

WIKI = {
    "Home.md": """# MinionProto v6 Wiki

Добро пожаловать в документацию **MinionProto v6** — менеджера аддонов для The Elder Scrolls Online на основе Minion.

## Разделы

- [Установка](Installation)
- [Использование](Usage)
- [Архитектура](Architecture)
- [FAQ](FAQ)
""",
    "Installation.md": """# Установка

## Требования

- Python 3.10+
- `PySide6`, `requests`

## Шаги

    git clone https://github.com/alastra-source/MinionProtoV6.git
    cd MinionProtoV6
    pip install -r requirements.txt
    python main.py

## Первый запуск

Укажите папку `AddOns` игры (`Documents/Elder Scrolls Online/live/AddOns` и т.п.).
`APIVersion` определится из `Log.txt` автоматически.
""",
    "Usage.md": """# Использование

## Вкладки

- **Установленные** — список аддонов, установка `.zip`, «Обновить всё», проверка зависимостей, удаление неиспользуемых `Libs`.
- **Каталог** — поиск, фильтры по категории/статусу, сортировка.
- **Обновления** — аддоны со статусом `update_available` / `outdated`.
- **Избранное** — отмеченные аддоны.
- **Диагностика и лог** — разбор `Log.txt`, исправление манифестов, бэкап `SavedVariables`, очистка кэша.
- **Настройки** — путь `AddOns`, `APIVersion`, тема, автоустановка зависимостей, бэкапы.

## Правая панель

Описание, метаданные, зависимости и кнопки действий.
""",
    "Architecture.md": """# Архитектура

- `main.py` — GUI (PySide6), вкладки, таблицы, правая панель.
- `workers.py` — фоновые потоки `QThread` (каталог, детали, задачи).
- `repository.py` — клиент ESOUI API v4, кэш, загрузка.
- `installer.py` — безопасная распаковка zip, staging, бэкапы, откат.
- `addon_scanner.py` — сканирование `AddOns`, отпечатки папок.
- `dependency_resolver.py` — проверка зависимостей, orphan Libs.
- `manifest_parser.py` — парсер `.txt`/`.addon`, BOM, длина строк.
- `eso_integration.py` — профили ESO, `Log.txt`, бэкап `SavedVariables`.
- `models.py`, `settings_store.py`, `theme.py`, `version_utils.py`, `paths.py`.
""",
    "FAQ.md": """# FAQ

**Где настройки и кэш?**
`%APPDATA%\\MinionProto` (Windows) или `~/.config/MinionProto` (Linux/macOS).

**Где бэкапы?**
В `.MinionBackups` рядом с `AddOns`.

**Почему «Устарел (API)»?**
`APIVersion` аддона не совпадает с текущей версией игры. Проверьте настройку API или `Log.txt`.

**Встроенные библиотеки?**
Манифест внутри папки другого аддона считается `embedded` и скрыт без галочки «Показывать встроенные».
""",
}

# ----------------------------------------------------------------------
# GitHub API
# ----------------------------------------------------------------------
def hdrs(token):
    return {
        "Accept": "application/vnd.github.v3+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def check_token(token):
    r = requests.get(f"{API}/user", headers=hdrs(token), timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Неверный токен ({r.status_code}): {r.text}")
    return r.json().get("login", "")


def ensure_repo(token):
    url = f"{API}/repos/{OWNER}/{REPO}"
    r = requests.get(url, headers=hdrs(token), timeout=30)
    if r.status_code == 200:
        print(f"[+] Репозиторий {OWNER}/{REPO} уже существует — обновляем.")
        requests.patch(
            url, headers=hdrs(token),
            json={"description": DESC, "has_wiki": True, "has_issues": True},
            timeout=30,
        )
    elif r.status_code == 404:
        print(f"[+] Создаём репозиторий {OWNER}/{REPO}...")
        r2 = requests.post(
            f"{API}/user/repos", headers=hdrs(token),
            json={
                "name": REPO, "description": DESC, "private": False,
                "has_wiki": True, "has_issues": True, "auto_init": False,
            },
            timeout=30,
        )
        if r2.status_code not in (201, 422):
            raise RuntimeError(f"Не удалось создать репозиторий ({r2.status_code}): {r2.text}")
    else:
        raise RuntimeError(f"Ошибка проверки репозитория ({r.status_code}): {r.text}")

    requests.put(
        f"{API}/repos/{OWNER}/{REPO}/topics",
        headers={**hdrs(token), "Accept": "application/vnd.github.mercy-preview+json"},
        json={"names": TOPICS}, timeout=30,
    )


def upload_file(token, rel_path, content_bytes, message="Update project files"):
    url = f"{API}/repos/{OWNER}/{REPO}/contents/{quote(rel_path)}"
    r = requests.get(url, headers=hdrs(token), timeout=30)
    sha = r.json().get("sha") if r.status_code == 200 else None
    payload = {
        "message": message,
        "content": base64.b64encode(content_bytes).decode("ascii"),
    }
    if sha:
        payload["sha"] = sha
    r2 = requests.put(url, headers=hdrs(token), json=payload, timeout=120)
    if r2.status_code not in (200, 201):
        raise RuntimeError(f"Ошибка загрузки {rel_path} ({r2.status_code}): {r2.text}")
    print(f"    ↑ {rel_path}")


def collect_files():
    skip_dirs = {"__pycache__", ".git", ".idea", ".vscode", "venv", ".venv"}
    skip_files = {".DS_Store", "Thumbs.db", ".token"}
    out = []
    for p in SRC.rglob("*"):
        if p.is_dir():
            continue
        if any(part in skip_dirs for part in p.parts):
            continue
        if p.name in skip_files:
            continue
        out.append((p.relative_to(SRC).as_posix(), p))
    return out


def push_repo_files(token):
    print("[+] Загружаем файлы из папки minion на GitHub...")
    files = collect_files()

    # Сначала README — инициализирует репозиторий
    upload_file(token, "README.md", README.encode("utf-8"), "Add README.md")

    for rel, path in files:
        if rel == "README.md":
            continue
        try:
            data = path.read_bytes()
        except OSError as e:
            print(f"    ! пропуск {rel}: {e}")
            continue
        upload_file(token, rel, data, f"Update {rel}")

    for name, text in (
        ("requirements.txt", REQUIREMENTS),
        (".gitignore", GITIGNORE),
        ("LICENSE", LICENSE),
    ):
        upload_file(token, name, text.encode("utf-8"), f"Add {name}")

    print(f"[+] Загружено файлов: {len(files) + 3}")


# ----------------------------------------------------------------------
# Wiki
# ----------------------------------------------------------------------
def wiki_repo_exists(token):
    url = f"https://x-access-token:{token}@github.com/{OWNER}/{REPO}.wiki.git"
    r = subprocess.run(["git", "ls-remote", url], capture_output=True, text=True)
    return r.returncode == 0


def push_wiki(token):
    if not shutil.which("git"):
        print("[!] git не найден — Wiki не загружена (основной репозиторий готов).")
        return

    if not wiki_repo_exists(token):
        wiki_page = f"https://github.com/{OWNER}/{REPO}/wiki"
        print("\n[!] Wiki-репозиторий на GitHub ещё не создан.")
        print("    GitHub создаёт его только после сохранения первой страницы через веб.")
        print("    1. Сейчас откроется страница Wiki в браузере.")
        print("    2. Нажмите «Create the first page» и сохраните (текст любой).")
        print("    3. Запустите скрипт снова — все страницы загрузятся автоматически.\n")
        try:
            webbrowser.open(wiki_page)
        except Exception:
            pass
        return

    tmp = Path(tempfile.mkdtemp(prefix="minion_wiki_"))
    wiki_url = f"https://x-access-token:{token}@github.com/{OWNER}/{REPO}.wiki.git"
    try:
        print("[+] Wiki-репозиторий найден. Загружаем страницы...")
        r = subprocess.run(["git", "clone", wiki_url, str(tmp)], capture_output=True, text=True)
        if r.returncode != 0:
            print("    Не удалось клонировать Wiki:", r.stderr.strip())
            return

        subprocess.run(["git", "config", "user.name", OWNER], cwd=str(tmp), check=True)
        subprocess.run(["git", "config", "user.email", f"{OWNER}@users.noreply.github.com"],
                       cwd=str(tmp), check=True)

        for name, content in WIKI.items():
            (tmp / name).write_text(content, encoding="utf-8")

        subprocess.run(["git", "add", "-A"], cwd=str(tmp), check=True)
        st = subprocess.run(["git", "status", "--porcelain"],
                            cwd=str(tmp), capture_output=True, text=True).stdout.strip()
        if st:
            subprocess.run(["git", "commit", "-m", "Update Wiki"], cwd=str(tmp), check=True)

        branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                                cwd=str(tmp), capture_output=True, text=True).stdout.strip() or "master"
        r2 = subprocess.run(["git", "push", "-u", "origin", branch],
                            cwd=str(tmp), capture_output=True, text=True)
        if r2.returncode != 0:
            subprocess.run(["git", "push", "-u", "origin", branch, "--force"],
                           cwd=str(tmp), check=True)
        print("[+] Wiki успешно опубликована.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ----------------------------------------------------------------------
# main
# ----------------------------------------------------------------------
def main():
    print("=" * 68)
    print(" Публикация MinionProtoV6 на GitHub")
    print("=" * 68)
    print(f"Папка проекта: {SRC}")

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token and (SRC / ".token").exists():
        token = (SRC / ".token").read_text(encoding="utf-8").strip()
    if not token:
        token = getpass.getpass("Введите GitHub Token (scope: repo): ").strip()
    if not token:
        sys.exit("Токен не введён.")

    login = check_token(token)
    print(f"[+] Аккаунт: {login}")

    ensure_repo(token)
    push_repo_files(token)
    push_wiki(token)

    print("\n" + "=" * 68)
    print(" ГОТОВО")
    print(f" Репозиторий: https://github.com/{OWNER}/{REPO}")
    print(f" Wiki       : https://github.com/{OWNER}/{REPO}/wiki")
    print("=" * 68)


if __name__ == "__main__":
    main()