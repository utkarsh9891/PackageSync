"""
Syncing the User folder (local) with the online sync folder (remote).
"""
import json
import os
import tempfile
import threading
import time

import sublime

from . import files
from . import package_control
from . import settings
from . import watcher

PACKAGE_LIST = package_control.SETTINGS_FILE


class Queue(object):

    def __init__(self):
        self.current = None
        self.pool = []

    def start(self):
        # Clear old thread
        if self.current and self.current["thread"].is_alive():
            sublime.set_timeout(lambda: self.start(), 500)

        else:
            # Reset current thread, since it ended
            self.current = None

            # Check for elements in pool
            if self.pool:
                self.current = self.pool.pop(0)
                self.current["thread"].start()

                # Attemp a new start of the thread
                sublime.set_timeout(lambda: self.start(), 500)

    def has(self, key):
        items = self.pool + ([self.current] if self.current else [])
        return any(item["key"] == key for item in items)

    def add(self, thread, key=None):
        self.pool += [{"key": key if key else thread.name, "thread": thread}]
        self.start()


def is_newer(item, other):
    return int(item["version"]) > int(other["version"])


def last_run_file():
    return os.path.join(settings.user_folder(), "PackageSync.last-run")


def load_last_run_data():
    try:
        with open(last_run_file(), "r", encoding="utf8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_last_run_data(**kwargs):
    last_run_data = load_last_run_data()
    last_run_data.update(kwargs)
    with open(last_run_file(), "w", encoding="utf8") as f:
        json.dump(last_run_data, f, sort_keys=True, indent=4)


def forget_last_run():
    files.remove_path(last_run_file())


class Sync(threading.Thread):

    def __init__(self, mode=["pull", "push"], override=False, item=None):
        self.psync_settings = settings.get_psync_settings()
        self.mode = mode
        self.item = item
        self.override = override
        self.local_dir = settings.user_folder()
        self.remote_dir = self.psync_settings["online_sync_folder"]
        self.failed_files = []

        threading.Thread.__init__(self)

    def run(self):
        # Checked before anything else, as an empty folder looks just like a
        # folder from which the user has deleted all files
        if self.is_sync_folder_unavailable():
            settings.notify("Sync skipped, as the online sync folder is empty or unavailable. "
                         "If this is intended, define the online sync folder again.")
            return

        pull, push = "pull" in self.mode, "push" in self.mode

        # Stop watcher and wait for the poll
        watcher.pause(local=pull, remote=push)
        try:
            if self.item:
                self.sync_items([self.item], pull)
            else:
                settings.log("PackageSync: Complete sync started.", force=True)
                if pull:
                    self.sync_all(True)
                if push:
                    self.sync_all(False)
                if not self.failed_files:
                    settings.notify("Sync done.")

        except Exception as e:
            settings.log("PackageSync: Error message: %s" % str(e), force=True)
            settings.notify("Sync failed. See the console for details.")

        finally:
            # Restart watcher again
            watcher.pause(False, local=pull, remote=push)

        if self.failed_files:
            settings.notify("Unable to sync %s. See the console for details." %
                         ", ".join(sorted(set(self.failed_files))))

    def is_sync_folder_unavailable(self):
        """
        Check if all files of the last sync have vanished from the sync folder.

        This happens when the syncing application is not running, has been signed
        out or has not finished downloading.
        """
        if not load_last_run_data().get("last_run_data_remote"):
            return False

        return not self.find_files(self.remote_dir)

    def find_files(self, path):
        return files.find_files(path, self.psync_settings)

    def sync_all(self, pull):
        """
        Bring one side up to date with the other: the local side for a pull, the
        remote side for a push.
        """
        settings.log("PackageSync: %s all started with override = %s" %
                  ("Pull" if pull else "Push", self.override))

        last_run_data = load_last_run_data()
        last_local = last_run_data.get("last_run_data_local", {})
        last_remote = last_run_data.get("last_run_data_remote", {})

        source_dir, target_dir = self.remote_dir, self.local_dir
        last_source, last_target = last_remote, last_local
        if not pull:
            source_dir, target_dir = target_dir, source_dir
            last_source, last_target = last_target, last_source

        source, target = self.find_files(source_dir), self.find_files(target_dir)

        items = []
        # Deletions which are left for the opposite direction to deal with
        pending_source, pending_target = {}, {}
        # Changes which are left for it as well, so must still look like changes
        changed_target = {}

        for key, value in last_source.items():
            # Files which still exist have not been deleted, but are ignored by now
            if key in source or os.path.exists(os.path.join(source_dir, key)):
                continue
            if key in target and key in last_target and is_newer(target[key], last_target[key]):
                # Changed on one side & deleted on the other. The change wins.
                pending_source[key] = value
                changed_target[key] = last_target[key]
            else:
                items.append({"type": "d", "key": key})

        for key, value in source.items():
            item = dict({"key": key}, **value)
            if key not in target:
                deleted = key in last_target and not os.path.exists(
                    os.path.join(target_dir, key))
                if deleted and not (key in last_source and is_newer(value, last_source[key])):
                    pending_target[key] = last_target[key]
                    continue
                items.append(dict(item, type="c"))
            elif is_newer(value, target[key]) or self.override:
                items.append(dict(item, type="m"))

        self.sync_items(items, pull)

        # Set data for next last sync
        source, target = self.find_files(source_dir), self.find_files(target_dir)
        source = dict(pending_source, **source)
        target = dict(pending_target, **target)
        target.update(changed_target)
        save_last_run_data(
            last_run_data_local=target if pull else source,
            last_run_data_remote=source if pull else target)

    def sync_items(self, items, pull):
        for item in items:
            try:
                self.sync_item(item, pull)
            except Exception as e:
                # The other files can still be synced
                self.failed_files.append(item["key"])
                settings.log("PackageSync: Error while syncing %s: %s" %
                          (item["key"], str(e)), force=True)

    def sync_item(self, item, pull):
        """
        Copy or delete a single file.
        """
        settings.log("PackageSync: %s started for %s" %
                  ("Pull" if pull else "Push", item))

        key = item["key"]
        last_run_data = load_last_run_data()
        last_local = last_run_data.get("last_run_data_local", {})
        last_remote = last_run_data.get("last_run_data_remote", {})

        target_dir = self.local_dir if pull else self.remote_dir
        target = os.path.join(target_dir, key)

        if item["type"] != "d":
            # Skip if the watcher has detected a file which was just copied
            last_target = (last_local if pull else last_remote).get(key, {})
            if last_target.get("version") == item["version"] and os.path.exists(target):
                return

        if key == PACKAGE_LIST:
            self.sync_package_list(item, pull, last_run_data)
            return

        if item["type"] == "d":
            if os.path.isfile(target):
                if pull:
                    copy_path = files.keep_copy(target, key, "deleted")
                    settings.log("PackageSync: Deleting %s, a copy is kept at %s" % (
                        target, copy_path), force=True)
                os.remove(target)

            last_local.pop(key, None)
            last_remote.pop(key, None)

            # Remove the directory if it is empty, just a cosmetic issue
            folder = os.path.dirname(target)
            if os.path.dirname(key) and os.path.isdir(folder) and not os.listdir(folder):
                os.rmdir(folder)

        else:
            if not os.path.isdir(os.path.dirname(target)):
                os.makedirs(os.path.dirname(target))
            if pull and self.override and os.path.isfile(target):
                files.keep_copy(target, key, "replaced")
            files.replace_file(item["path"], target)
            settings.log("PackageSync: Updated %s" % target)

            self.remember(key, item["version"], last_local, last_remote)

        save_last_run_data(
            last_run_data_local=last_local, last_run_data_remote=last_remote)

    def remember(self, key, version, last_local, last_remote):
        for folder, last_data in ((self.local_dir, last_local), (self.remote_dir, last_remote)):
            last_data[key] = {
                "path": os.path.join(folder, key), "dir": os.path.dirname(key), "version": version}

    def sync_package_list(self, item, pull, last_run_data):
        """
        Merge the package lists of both sides, instead of copying the newer one.

        Otherwise, packages which have just been installed on one machine would
        get uninstalled by a change made on another one.
        """
        last_local = last_run_data.get("last_run_data_local", {})
        last_remote = last_run_data.get("last_run_data_remote", {})

        if item["type"] == "d":
            # Never deleted on the other side, as Package Control would uninstall
            # all packages. The next complete sync brings the file back.
            last_local.pop(PACKAGE_LIST, None)
            last_remote.pop(PACKAGE_LIST, None)
            save_last_run_data(
                last_run_data_local=last_local, last_run_data_remote=last_remote)
            return

        local_path = os.path.join(self.local_dir, PACKAGE_LIST)
        remote_path = os.path.join(self.remote_dir, PACKAGE_LIST)
        source_path, target_path = local_path, remote_path
        if pull:
            source_path, target_path = target_path, source_path

        # Fails for an unusable file, which must not be copied
        source_packages = package_control.read_package_list(source_path)
        try:
            target_packages = package_control.read_package_list(target_path)
        except Exception:
            target_packages = None

        if target_packages is None:
            packages = source_packages
        else:
            local, remote = source_packages, target_packages
            if pull:
                local, remote = remote, local
            packages = package_control.merge_package_lists(
                local, remote, last_run_data.get("installed_packages"))

        if pull and self.override and os.path.isfile(local_path):
            files.keep_copy(local_path, PACKAGE_LIST, "replaced")

        if set(packages) == set(source_packages):
            files.replace_file(source_path, target_path)
        else:
            content = files.read_settings_file(source_path)
            content["installed_packages"] = packages
            temp_path = os.path.join(
                tempfile.gettempdir(), "psync_%s.json" % time.time())
            try:
                with open(temp_path, "w", encoding="utf8") as f:
                    json.dump(content, f, indent=4, sort_keys=True)
                files.replace_file(temp_path, local_path)
                files.replace_file(temp_path, remote_path)
            finally:
                files.remove_path(temp_path)

        self.remember(PACKAGE_LIST, os.path.getmtime(local_path),
                      last_local, last_remote)
        save_last_run_data(
            last_run_data_local=last_local, last_run_data_remote=last_remote,
            installed_packages=packages)

        previous_packages = (target_packages if pull else source_packages) or []
        if set(previous_packages) != set(packages):
            sublime.set_timeout(
                lambda: package_control.apply_synced_packages(previous_packages, packages), 0)
