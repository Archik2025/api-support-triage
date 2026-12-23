"""Starts the tool for the Claude plugin. The first start installs the four packages it needs, in the plugin's own data folder.

It runs on any Python 3.7 or later, finds a Python 3.11 or later for the tool itself, and uses only the standard library.
If the tool cannot start yet, a stand-in answers instead, so that the person hears why.
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEEDS = os.path.join(ROOT, "plugin", "requirements.txt")
PATIENCE = 20  # Seconds. Claude gives up on a tool that stays silent for about 30.
NO_PYTHON = "This tool needs Python 3.11 or later, and this computer has none. Install it from https://www.python.org/downloads/ and start a new Claude session."


def find_python():
    names = ["python3.%d" % n for n in (13, 12, 11, 14)] + ["python3"]
    places = [sys.executable] + [shutil.which(n) for n in names]
    places += [os.path.join(d, n) for d in ("/opt/homebrew/bin", "/usr/local/bin", os.path.expanduser("~/.local/bin")) for n in names]
    places += sorted(glob.glob("/Library/Frameworks/Python.framework/Versions/3.*/bin/python3"), reverse=True)
    for p in places:
        if p and os.path.exists(p):
            try:
                out = subprocess.run([p, "-c", "import sys, pip; print('%d.%d' % sys.version_info[:2])"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10).stdout.decode().strip()
            except (OSError, subprocess.SubprocessError):
                continue
            if out and tuple(map(int, out.split("."))) >= (3, 11):
                return p, out
    return None, None


def install(python, folder):
    """Runs on its own, so it can finish even if Claude stops waiting. The folder appears only when it is complete."""
    part = "%s.part%d" % (folder, os.getpid())
    log = open(folder + ".log", "w")
    code = subprocess.call([python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-input", "--target", part, "-r", NEEDS], stdout=log, stderr=log)
    if code == 0 and not os.path.exists(folder):
        try:
            os.rename(part, folder)
        except OSError:
            pass  # Another session finished first.
    shutil.rmtree(part, ignore_errors=True)
    return code


def stand_in(why):
    """The smallest MCP server: one tool, which says what is wrong."""
    tool = {"name": "setup_status", "description": "Say why API Support Triage is not ready. " + why, "inputSchema": {"type": "object", "properties": {}}}
    for line in sys.stdin:
        try:
            ask = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ask, dict) or "id" not in ask or "method" not in ask:
            continue
        method, answer = ask["method"], {"jsonrpc": "2.0", "id": ask["id"]}
        if method == "initialize":
            answer["result"] = {"protocolVersion": (ask.get("params") or {}).get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                                "serverInfo": {"name": "api-support-triage", "version": "0"}, "instructions": why}
        elif method == "tools/list":
            answer["result"] = {"tools": [tool]}
        elif method == "tools/call":
            answer["result"] = {"content": [{"type": "text", "text": why}], "isError": True}
        elif method == "ping":
            answer["result"] = {}
        else:
            answer["error"] = {"code": -32601, "message": "Not available yet."}
        sys.stdout.write(json.dumps(answer) + "\n")
        sys.stdout.flush()


def main(data):
    python, version = find_python()
    if not python:
        return stand_in(NO_PYTHON)
    with open(NEEDS, "rb") as f:
        mark = hashlib.sha256(f.read()).hexdigest()[:10]
    os.makedirs(data, exist_ok=True)
    folder = os.path.join(data, "packages-%s-%s" % (version, mark))
    if not os.path.exists(folder):
        job = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--install", python, folder], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
        end = time.time() + PATIENCE
        while time.time() < end and not os.path.exists(folder) and job.poll() is None:
            time.sleep(0.2)
        if not os.path.exists(folder):
            return stand_in("API Support Triage is still installing. Wait a minute, then start a new Claude session." if job.poll() is None else
                            "API Support Triage could not install its packages. Check the internet connection and start a new Claude session. Details are in %s.log" % folder)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([ROOT, folder]), PYTHONDONTWRITEBYTECODE="1")
    os.execve(python, [python, "-m", "triage", "serve", "--home", os.path.join(data, "support")], env)


if __name__ == "__main__":
    if sys.argv[1] == "--install":
        sys.exit(install(*sys.argv[2:4]))
    main(sys.argv[1])
