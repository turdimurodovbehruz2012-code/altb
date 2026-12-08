"""ALTB backend + Cloudflare tunnel keep-alive.

Har 60 soniyada holatni tekshiradi, kerak bo'lsa waitress va cloudflared'ni
qayta ishga tushiradi. Tunnel URL o'zgarsa, repo'dagi site-config.json'ni
yangilab GitHub'ga push qiladi.

Tunnel "Unauthorized: Tunnel not found" holatiga tushib qolsa (Cloudflare
quick tunnel'ni bekor qilganda), cloudflared jarayoni tirik bo'lsa ham
ulanish tiklanmaydi. Shuning uchun ketma-ket muvaffaqiyatsiz tekshiruvdan
keyin cloudflared majburan qayta ishga tushiriladi.

Ishga tushirish: Desktop'dagi "ALTB Server.bat" yoki:
    pythonw.exe C:\\Users\\behruz\\altb-server\\keepalive.py
"""

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

ROOT = r"C:\Users\behruz\Desktop\jprq-full-project"
SERVER = r"C:\Users\behruz\altb-server"
WAITRESS = os.path.join(ROOT, r"backend-auth\.venv\Scripts\waitress-serve.exe")
CLOUDFLARED = os.path.join(SERVER, "cloudflared.exe")
TUNNEL_LOG = os.path.join(SERVER, "tunnel.log")
START_LOG = os.path.join(SERVER, "start.log")
HEALTH = "http://127.0.0.1:8000/api/health/"
CREATE_NO_WINDOW = 0x08000000
MAX_TUNNEL_FAILURES = 2


def log(msg):
    line = "%s  %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        with open(START_LOG, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def healthy(url, timeout=8):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ALTB-Keepalive"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def process_running(image):
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq %s" % image, "/NH"],
            capture_output=True, text=True, timeout=20,
            creationflags=CREATE_NO_WINDOW,
        ).stdout
        return image.lower() in out.lower()
    except Exception:
        return False


def kill_cloudflared():
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "cloudflared.exe"],
            capture_output=True, text=True, timeout=20,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception as exc:
        log("cloudflared kill failed: %s" % exc)


def spawn(cmd, cwd):
    subprocess.Popen(
        cmd, cwd=cwd, creationflags=CREATE_NO_WINDOW,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def tunnel_url():
    try:
        with open(TUNNEL_LOG, "rb") as f:
            raw = f.read()
    except Exception:
        return None
    # cloudflared/--logfile UTF-8 yozadi, eski Tee-Object loglari UTF-16 bo'lishi mumkin.
    for enc in ("utf-8", "utf-16", "utf-16-le", "latin-1"):
        try:
            text = raw.decode(enc)
        except Exception:
            continue
        found = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", text)
        if found:
            return found[-1]
    return None


def update_config(url):
    cfg_path = os.path.join(ROOT, "site-config.json")
    new_base = url + "/api"
    old_base = ""
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            old_base = json.load(f).get("api_base", "")
    except Exception:
        pass

    if old_base == new_base:
        return

    cfg = {
        "api_base": new_base,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "Backend manzili. Tunnel URL o'zgarsa, keepalive.py shu faylni avtomatik yangilaydi.",
    }
    try:
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
            f.write("\n")
    except Exception as exc:
        log("config write failed: %s" % exc)
        return

    log("site-config updated: %s -> %s" % (old_base, new_base))
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        subprocess.run(["git", "-C", ROOT, "add", "site-config.json"],
                       env=env, timeout=60, creationflags=CREATE_NO_WINDOW)
        subprocess.run(["git", "-C", ROOT, "-c", "user.name=ALTB Server",
                        "-c", "user.email=altb@localhost", "commit", "-m",
                        "Update backend tunnel URL"],
                       env=env, timeout=60, creationflags=CREATE_NO_WINDOW)
        res = subprocess.run(["git", "-C", ROOT, "push", "origin", "main"],
                             env=env, timeout=120, capture_output=True, text=True,
                             creationflags=CREATE_NO_WINDOW)
        log("git push: %s" % (res.stderr or res.stdout or "").strip()[:400])
    except Exception as exc:
        log("git push failed: %s" % exc)


def main():
    # Bitta nusxa ishlashini ta'minlash
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 8765))
        lock.listen(1)
    except OSError:
        return

    log("keepalive started")
    tunnel_failures = 0
    while True:
        try:
            if not healthy(HEALTH):
                log("backend not running, starting waitress")
                spawn([WAITRESS, "--listen=127.0.0.1:8000", "jprqbackend.wsgi:application"],
                      os.path.join(ROOT, "backend-auth"))
                for _ in range(40):
                    time.sleep(1)
                    if healthy(HEALTH):
                        break

            if not process_running("cloudflared.exe"):
                log("cloudflared not running, starting quick tunnel")
                spawn([CLOUDFLARED, "tunnel", "--url", "http://127.0.0.1:8000",
                       "--no-autoupdate", "--logfile", TUNNEL_LOG], SERVER)
                time.sleep(10)

            url = tunnel_url()
            if url and healthy(url + "/api/health/", 10):
                tunnel_failures = 0
                update_config(url)
            elif url:
                tunnel_failures += 1
                log("tunnel health check failed (%d/%d): %s"
                    % (tunnel_failures, MAX_TUNNEL_FAILURES, url))
                if tunnel_failures >= MAX_TUNNEL_FAILURES:
                    log("restarting cloudflared after repeated tunnel failures")
                    kill_cloudflared()
                    time.sleep(3)
                    spawn([CLOUDFLARED, "tunnel", "--url", "http://127.0.0.1:8000",
                           "--no-autoupdate", "--logfile", TUNNEL_LOG], SERVER)
                    tunnel_failures = 0
                    time.sleep(12)
            else:
                tunnel_failures += 1
                log("tunnel URL not found yet (%d/%d)" % (tunnel_failures, MAX_TUNNEL_FAILURES))
                if tunnel_failures >= MAX_TUNNEL_FAILURES:
                    log("restarting cloudflared: no tunnel URL")
                    kill_cloudflared()
                    time.sleep(3)
                    spawn([CLOUDFLARED, "tunnel", "--url", "http://127.0.0.1:8000",
                           "--no-autoupdate", "--logfile", TUNNEL_LOG], SERVER)
                    tunnel_failures = 0
                    time.sleep(12)
        except Exception as exc:
            log("loop error: %s" % exc)

        time.sleep(60)


if __name__ == "__main__":
    main()
