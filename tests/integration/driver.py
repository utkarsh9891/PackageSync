"""
Runs inside Sublime Text. Executes the scripts which run.py drops into the
command folder & writes back their results.
"""
import os
import sys
import threading
import time
import traceback

import sublime

DIR = os.environ["PSYNC_TEST_DIR"]


class Tee(object):
    def __init__(self, stream):
        self.stream = stream

    def write(self, text):
        with open(os.path.join(DIR, "console.log"), "a", encoding="utf8") as f:
            f.write(text)
        return self.stream.write(text)

    def __getattr__(self, name):
        return getattr(self.stream, name)


def execute(path):
    scope = {"sublime": sublime, "sys": sys, "result": None}
    try:
        with open(path, encoding="utf8") as f:
            exec(f.read(), scope)
        result = repr(scope["result"])
    except Exception:
        result = "ERROR " + traceback.format_exc()
    os.remove(path)
    with open(path + ".tmp", "w", encoding="utf8") as f:
        f.write(result)
    os.rename(path + ".tmp", path[:-len(".running")] + ".result")


def loop():
    while True:
        for name in sorted(os.listdir(DIR)):
            if name.endswith(".cmd"):
                path = os.path.join(DIR, name[:-4] + ".running")
                try:
                    os.rename(os.path.join(DIR, name), path)
                except OSError:
                    continue
                sublime.set_timeout(lambda path=path: execute(path), 0)
        time.sleep(0.1)


def plugin_loaded():
    sys.stdout = Tee(sys.stdout)
    thread = threading.Thread(target=loop)
    thread.daemon = True
    thread.start()
