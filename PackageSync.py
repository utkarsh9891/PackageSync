"""
The commands of PackageSync. Their names are used in the menus, but also in the key
bindings of users, so they must not be changed.
"""
import os
import sys

import sublime
import sublime_plugin

# Sublime Text only reloads this file when the package is updated. Without this, the
# helper modules of the previous version would be used until the next restart.
for module_name in list(sys.modules):
    if module_name.startswith("%s.package_sync_helpers" % __package__):
        del sys.modules[module_name]

from .package_sync_helpers import backup  # noqa: E402
from .package_sync_helpers import cloud  # noqa: E402
from .package_sync_helpers import settings  # noqa: E402
from .package_sync_helpers import sync  # noqa: E402
from .package_sync_helpers import watcher  # noqa: E402

sync_queue = sync.Queue()


class PsyncLocalBackupZipCommand(backup.BackupCommand):
    format = backup.ZipFormat()


class PsyncLocalRestoreZipCommand(backup.RestoreCommand):
    format = backup.ZipFormat()


class PsyncLocalBackupFolderCommand(backup.BackupCommand):
    format = backup.FolderFormat()


class PsyncLocalRestoreFolderCommand(backup.RestoreCommand):
    format = backup.FolderFormat()


class PsyncLocalBackupListCommand(backup.BackupCommand):
    format = backup.ListFormat()


class PsyncLocalRestoreListCommand(backup.RestoreCommand):
    format = backup.ListFormat()


def set_online_sync_enabled(enabled):
    sublime.load_settings(settings.SETTINGS_FILE).set(
        "online_sync_enabled", enabled)
    sublime.save_settings(settings.SETTINGS_FILE)


def is_online_sync_available():
    psync_settings = settings.get_psync_settings()
    return bool(psync_settings["online_sync_enabled"] and os.path.isdir(psync_settings["online_sync_folder"]))


class PsyncOnlineSyncEnableCommand(sublime_plugin.WindowCommand):

    def is_enabled(self):
        return not settings.get_psync_settings()["online_sync_enabled"]

    def run(self):
        set_online_sync_enabled(True)
        watcher.start(settings.get_psync_settings())
        sublime.run_command("psync_online_sync", {"mode": ["pull", "push"]})


class PsyncOnlineSyncDisableCommand(sublime_plugin.WindowCommand):

    def is_enabled(self):
        return bool(settings.get_psync_settings()["online_sync_enabled"])

    def run(self):
        set_online_sync_enabled(False)
        watcher.stop()


class PsyncOnlineSyncCommand(sublime_plugin.ApplicationCommand):

    def is_enabled(self):
        return bool(settings.get_psync_settings()["online_sync_enabled"])

    def run(self, mode=["pull", "push"], override=False):
        online_sync_folder = settings.get_psync_settings()[
            "online_sync_folder"]
        if not os.path.isdir(online_sync_folder):
            sublime.error_message(
                "Invalid path provided for online_sync_folder in PackageSync settings. Online syncing has been "
                "turned off. Please correct and retry.\n %s" % online_sync_folder)
            set_online_sync_enabled(False)
            return

        # Check if sync is already running
        if sync_queue.has("sync_online"):
            settings.log(
                "PackageSync: Sync operation already running.", force=True)
        else:
            sync_queue.add(sync.Sync(mode, override), "sync_online")


class PsyncOnlinePullItemCommand(sublime_plugin.ApplicationCommand):

    def is_enabled(self):
        return is_online_sync_available()

    def run(self, item):
        sync_queue.add(sync.Sync(mode=["pull"], item=item))


class PsyncOnlinePushItemCommand(sublime_plugin.ApplicationCommand):

    def is_enabled(self):
        return is_online_sync_available()

    def run(self, item):
        sync_queue.add(sync.Sync(mode=["push"], item=item))


class PsyncOnlineSyncFolderCommand(sublime_plugin.WindowCommand):

    def is_enabled(self):
        return not sync_queue.has("sync_online")

    def run(self):
        # Not expanded, for the user to see what is in the settings
        sync_folder = sublime.load_settings(
            settings.SETTINGS_FILE).get("online_sync_folder")

        # Suggest a folder of its own, as PackageSync syncs everything inside
        choices = [[name, os.path.join(path, "PackageSync")]
                   for name, path in cloud.find_cloud_folders()]
        if sync_folder:
            choices.insert(0, ["Current folder", sync_folder])
        choices.append(["Other folder", os.path.join("~", "PackageSync")])

        if len(choices) == 1:
            self.prompt(choices[0][1])
            return

        def on_select(index):
            if index == -1:
                settings.notify_cancelled()
            else:
                # The quick panel has to be closed first
                sublime.set_timeout(lambda: self.prompt(choices[index][1]), 10)

        self.window.show_quick_panel(choices, on_select)

    def prompt(self, path):
        self.window.show_input_panel(
            "Online Sync Folder", path, self.on_done, None, settings.notify_cancelled)

    def on_done(self, entered_path):
        try:
            self.set_sync_folder(entered_path.strip())
        except Exception as e:
            settings.notify_error("Error while setting the online sync folder", e)

    def set_sync_folder(self, entered_path):
        path = settings.expand_path(entered_path)
        if not os.path.isabs(path):
            sublime.error_message("Invalid Path \n %s" % path)
            self.prompt(entered_path)
            return

        user_folder = os.path.realpath(settings.user_folder())
        if (os.path.realpath(path) + os.sep).startswith(user_folder + os.sep):
            sublime.error_message(
                "The online sync folder can not be inside of Sublime Text's own User folder.")
            self.prompt(entered_path)
            return

        names = os.listdir(path) if os.path.isdir(path) else []
        names = [name for name in names if not name.startswith(".")]
        override = any(name.endswith(".sublime-settings") for name in names)

        if override:
            if not sublime.ok_cancel_dialog(
                    "There are synced settings @ %s \n\nUse them on this machine? They replace your settings here, "
                    "while the packages of both are combined. "
                    "Your current settings are kept in the folder \"PackageSync Backup\"." % path, "Use them"):
                self.prompt(entered_path)
                return

        elif names:
            # All files inside would be synced, e.g. everything in the Dropbox
            subfolder = os.path.join(entered_path, "PackageSync")
            sublime.error_message(
                "This folder contains other files, but PackageSync needs a folder of its own.")
            self.prompt(subfolder)
            return

        elif not os.path.isdir(path):
            os.makedirs(path)

        own_settings = sublime.load_settings(settings.SETTINGS_FILE)
        own_settings.clear_on_change("package_sync")
        try:
            # Nothing has been synced with this folder yet
            sync.forget_last_run()

            own_settings.set("online_sync_enabled", True)
            own_settings.set("online_sync_folder", entered_path)
            sublime.save_settings(settings.SETTINGS_FILE)
            settings.notify("The online sync folder has been set to %s" % path)

            watcher.start(settings.get_psync_settings())

            # Run pkg_sync
            sublime.set_timeout(lambda: sublime.run_command(
                "psync_online_sync", {"mode": ["pull", "push"], "override": override}), 1000)

        finally:
            # Add the on_change listener again
            sublime.set_timeout(
                lambda: own_settings.add_on_change("package_sync", watcher.restart), 500)


def plugin_loaded():
    own_settings = sublime.load_settings(settings.SETTINGS_FILE)
    own_settings.clear_on_change("package_sync")
    own_settings.add_on_change("package_sync", watcher.restart)

    # Start watcher
    sublime.set_timeout(
        lambda: watcher.start(settings.get_psync_settings()), 100)

    # Run online package syncing
    sublime.set_timeout(lambda: sublime.run_command(
        "psync_online_sync", {"mode": ["pull", "push"]}), 1000)


def plugin_unloaded():
    sublime.load_settings(settings.SETTINGS_FILE).clear_on_change("package_sync")
    watcher.stop()
