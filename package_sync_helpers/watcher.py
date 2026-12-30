"""
Watching the User folder (local) & the online sync folder (remote) for changes.
"""
import os
import threading
import time

import sublime

from . import files
from . import settings

local_watcher = None
remote_watcher = None


def start(psync_settings):
    global local_watcher
    global remote_watcher

    # Never leave an old watcher running next to the new one
    stop()

    if not psync_settings.get("online_sync_enabled", False):
        return

    local_watcher = WatcherThread(
        settings.user_folder(), "psync_online_push_item", psync_settings)
    local_watcher.start()

    remote_watcher = WatcherThread(
        psync_settings["online_sync_folder"], "psync_online_pull_item", psync_settings)
    remote_watcher.start()


def pause(status=True, local=True, remote=True):
    if local_watcher and local:
        local_watcher.pause(status)

    if remote_watcher and remote:
        remote_watcher.pause(status)


def restart():
    start(settings.get_psync_settings())

    # Run sync operation
    sublime.set_timeout(
        lambda: sublime.run_command("psync_online_sync", {"mode": ["pull", "push"]}), 3000)


def stop():
    global local_watcher
    global remote_watcher

    for watcher in (local_watcher, remote_watcher):
        if watcher:
            watcher.stop = True
            watcher.watcher.pause = True

    local_watcher = None
    remote_watcher = None


class WatcherThread(threading.Thread):

    stop = False

    def __init__(self, dir_to_watch, callback, psync_settings):
        threading.Thread.__init__(self)
        self.daemon = True
        self.sync_interval = psync_settings["online_sync_interval"]
        self.watcher = Watcher(dir_to_watch, callback, psync_settings)

    def run(self):
        while not self.stop:
            try:
                self.watcher.loop()
            except Exception as e:
                # Keep on watching, e.g. if a folder is unavailable for a while
                settings.log("PackageSync: Error while watching for changes: %s" %
                    str(e), force=True)
            time.sleep(self.sync_interval)

    def pause(self, status=True):
        # Update file list before unpause watcher
        if not status:
            self.watcher.loop()
        self.watcher.pause = status


class Watcher(object):

    pause = True

    def __init__(self, dir_to_watch, callback, psync_settings):
        self.dir_to_watch = dir_to_watch
        self.callback = callback
        self.psync_settings = psync_settings

        # Used by both the watcher thread & the sync thread
        self.lock = threading.RLock()

        self.files_map = files.find_files(dir_to_watch, psync_settings)
        self.pause = False

    def loop(self):
        with self.lock:
            previous_files = self.files_map
            self.files_map = files.find_files(self.dir_to_watch, self.psync_settings)

            for key, value in previous_files.items():
                if key not in self.files_map and not os.path.exists(value["path"]):
                    self.report("d", key, value)

            for key, value in self.files_map.items():
                if key not in previous_files:
                    self.report("c", key, value)
                elif value["version"] != previous_files[key]["version"]:
                    self.report("m", key, value)

    def report(self, change, key, value):
        if self.pause:
            return
        item = dict({"type": change, "key": key}, **value)
        sublime.set_timeout(
            lambda: sublime.run_command(self.callback, {"item": item}), 0)
