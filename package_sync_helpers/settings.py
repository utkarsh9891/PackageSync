"""
The settings of PackageSync, the folders of Sublime Text & messages to the user.
"""
import os

import sublime

SETTINGS_FILE = "PackageSync.sublime-settings"


def expand_path(path):
    """
    Expand ~ and environment variables, so that a path works on every machine.
    """
    return os.path.expandvars(os.path.expanduser(path)) if path else ""


def get_psync_settings():
    s = sublime.load_settings(SETTINGS_FILE)

    psync_settings = {
        "debug": s.get("debug", False),
        "prompt_for_location": s.get("prompt_for_location", False),
        "list_backup_path": expand_path(s.get("list_backup_path", "")),
        "zip_backup_path": expand_path(s.get("zip_backup_path", "")),
        "folder_backup_path": expand_path(s.get("folder_backup_path", "")),
        "ignore_files": s.get("ignore_files", []) + ["PackageSync.last-run"],
        "include_files": s.get("include_files", []),
        "ignore_dirs": s.get("ignore_dirs", []),
        "preserve_packages": s.get("preserve_packages", True),
        "previous_backups_to_keep": int(s.get("previous_backups_to_keep", 3) or 0),
        "online_sync_enabled": s.get("online_sync_enabled", False),
        "online_sync_folder": expand_path(s.get("online_sync_folder", "")),
        "online_sync_interval": s.get("online_sync_interval", 10),
    }
    if s.get("sync_package_sync_settings") is not True:
        psync_settings["ignore_files"].append(SETTINGS_FILE)

    return psync_settings


def user_folder():
    return os.path.join(sublime.packages_path(), "User")


def data_folder():
    """
    A folder for files of PackageSync itself.

    Outside of the Packages folder, so that Sublime Text does not load them.
    """
    return os.path.join(os.path.dirname(sublime.packages_path()), "PackageSync Backup")


def log(*args, force=False, **kwargs):
    psync_settings = get_psync_settings()
    if force or psync_settings.get('debug'):
        print(*args, **kwargs)


def notify(message):
    """
    Tell the user in the status bar & the console. Works from any thread.
    """
    log("PackageSync: %s" % message, force=True)
    sublime.set_timeout(
        lambda: sublime.status_message("PackageSync: %s" % message), 0)


def notify_error(message, error):
    """
    Tell the user in a dialog & the console. Only meant for operations which the
    user has started, as a dialog interrupts whatever they are doing.
    """
    log("PackageSync: %s" % message, force=True)
    log("PackageSync: Error message: %s" % str(error), force=True)
    sublime.set_timeout(
        lambda: sublime.error_message("PackageSync: %s\n\n%s" % (message, error)), 0)


def notify_cancelled():
    log("PackageSync: Backup/Restore/Sync operation cancelled", force=True)
