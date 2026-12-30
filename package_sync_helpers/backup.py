"""
Backing up to & restoring from a zip file, a folder or a list of packages.
"""
import contextlib
import json
import os
import shutil
import tempfile
import unicodedata
import zipfile

import sublime
import sublime_plugin

from . import files
from . import package_control
from . import settings


@contextlib.contextmanager
def temp_folder():
    path = tempfile.mkdtemp(prefix="packagesync_")
    try:
        yield path
    finally:
        shutil.rmtree(path, True)


def preserve_packages():
    return settings.get_psync_settings()["preserve_packages"] is not False


def copy_user_settings(target):
    """
    Copy the user settings which are to be backed up to a new folder.
    """
    psync_settings = settings.get_psync_settings()

    def ignored_dirs(folder, names):
        return [name for name in names if name in psync_settings["ignore_dirs"]
                and os.path.isdir(os.path.join(folder, name))]

    shutil.copytree(settings.user_folder(), target,
                    ignore=ignored_dirs, ignore_dangling_symlinks=True)

    for root, dirs, names in os.walk(target):
        for name in names:
            path = os.path.join(root, name)
            if not files.is_synced(os.path.relpath(path, target), psync_settings):
                os.remove(path)


def read_user_preferences():
    """
    Read the preferences from disk. Returns None if they can not be read.
    """
    path = os.path.join(settings.user_folder(), "Preferences.sublime-settings")
    try:
        preferences = files.read_settings_file(
            path) if os.path.exists(path) else {}
    except Exception:
        return None
    return preferences if isinstance(preferences, dict) else None


def apply_restored_preferences(previous_preferences):
    """
    Bring the preferences in memory in line with the restored file.

    Sublime Text 3 may not notice that the file has changed. Package Control
    saves the preferences whenever it installs a package, and would overwrite the
    restored ones with those which are still in memory.
    """
    preferences = read_user_preferences()
    if preferences is None or previous_preferences is None:
        return

    loaded_preferences = sublime.load_settings("Preferences.sublime-settings")
    for key in previous_preferences:
        if key not in preferences:
            loaded_preferences.erase(key)
    for key, value in preferences.items():
        if loaded_preferences.get(key) != value:
            loaded_preferences.set(key, value)


@contextlib.contextmanager
def keep_own_settings():
    """
    Bring back the settings of PackageSync itself if they are gone afterwards.
    """
    path = os.path.join(settings.user_folder(), settings.SETTINGS_FILE)
    content = None
    if os.path.isfile(path):
        with open(path, "rb") as f:
            content = f.read()
    try:
        yield
    finally:
        if content is not None and not os.path.exists(path) and os.path.isdir(os.path.dirname(path)):
            with open(path, "wb") as f:
                f.write(content)


def comparable_path(path):
    # The same file may be spelled differently in the backup and on disk, if
    # the file system ignores case (Windows, OSX)
    return unicodedata.normalize("NFC", path).lower()


def delete_other_settings(kept_paths):
    """
    Delete everything from the User folder, except for the given paths.
    """
    for root, dirs, names in os.walk(settings.user_folder()):
        for name in dirs[:] + names:
            path = os.path.join(root, name)
            if comparable_path(path) in kept_paths:
                continue

            if name in dirs:
                dirs.remove(name)
            try:
                files.remove_path(path)
            except Exception as e:
                settings.log("PackageSync: Unable to delete %s: %s" %
                             (path, str(e)), force=True)


def restore_user_settings(source):
    """
    Restore the user settings from a folder.
    """
    package_list_file = os.path.join(source, package_control.SETTINGS_FILE)
    preserve = preserve_packages()

    # Read the package list first, so that nothing has been changed yet if the
    # backup turns out to be unusable
    packages = None
    if os.path.isfile(package_list_file):
        packages = package_control.read_package_list(package_list_file)

    previous_preferences = read_user_preferences()

    with keep_own_settings():
        restored_paths = set()
        for root, dirs, names in os.walk(source):
            target_root = os.path.normpath(os.path.join(
                settings.user_folder(), os.path.relpath(root, source)))
            restored_paths.add(comparable_path(target_root))

            if not os.path.isdir(target_root):
                files.remove_path(target_root)
                os.mkdir(target_root)

            for name in names:
                path = os.path.join(root, name)
                target = os.path.join(target_root, name)
                restored_paths.add(comparable_path(target))

                # Merged below, instead of being overwritten
                if preserve and path == package_list_file:
                    continue

                if os.path.isdir(target):
                    files.remove_path(target)
                files.replace_file(path, target)

        # Only done once everything has been restored, so that a failure can not
        # leave the user without any settings
        if not preserve:
            delete_other_settings(restored_paths)

    apply_restored_preferences(previous_preferences)

    if packages is not None:
        package_control.restore_package_list(packages, preserve)


class ZipFormat(object):
    name = "Zip backup of packages & settings"
    setting = "zip_backup_path"
    default_name = "SublimePackagesBackup.zip"
    is_folder = False

    def create(self, path, previous_to_keep):
        with temp_folder() as temp:
            folder = os.path.join(temp, "settings")
            archive = os.path.join(temp, "backup.zip")
            copy_user_settings(folder)

            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
                for root, dirs, names in os.walk(folder):
                    for name in dirs + names:
                        item = os.path.join(root, name)
                        z.write(item, os.path.relpath(item, folder))

            files.replace_file(archive, path, previous_to_keep)

    def restore(self, path):
        with temp_folder() as temp:
            with zipfile.ZipFile(path, "r") as z:
                z.extractall(temp)
            restore_user_settings(temp)


class FolderFormat(object):
    name = "Backup of packages & settings"
    setting = "folder_backup_path"
    default_name = "SublimePackagesBackup"
    is_folder = True

    def create(self, path, previous_to_keep):
        with temp_folder() as temp:
            folder = os.path.join(temp, "settings")
            copy_user_settings(folder)
            files.replace_folder(folder, path, previous_to_keep)

    def restore(self, path):
        restore_user_settings(path)


class ListFormat(object):
    name = "Backup of installed packages list"
    setting = "list_backup_path"
    default_name = "SublimePackagesList.txt"
    is_folder = False

    def create(self, path, previous_to_keep):
        with temp_folder() as temp:
            temp_path = os.path.join(temp, "list.txt")
            with open(temp_path, "w", encoding="utf8") as f:
                json.dump(
                    {"installed_packages": package_control.get_package_list()}, f, indent=4)
            files.replace_file(temp_path, path, previous_to_keep)

    def restore(self, path):
        package_control.restore_package_list(
            package_control.read_package_list(path), preserve_packages())


class LocationCommand(sublime_plugin.WindowCommand):
    """
    Base of the commands which need the location of a backup, either from the
    settings or by asking for it.
    """
    format = None

    def run(self):
        psync_settings = settings.get_psync_settings()
        path = psync_settings[self.format.setting]
        default_path = os.path.join(
            os.path.expanduser("~"), "Desktop", self.format.default_name)

        if psync_settings["prompt_for_location"]:
            self.prompt(path or default_path)
        elif not path:
            self.perform(default_path)
        elif not self.is_valid(path):
            sublime.error_message(
                "Invalid path provided in user-settings. Please correct & then retry.\n %s" % path)
        elif self.confirm(path):
            self.perform(path)
        else:
            settings.notify_cancelled()

    def prompt(self, path):
        self.window.show_input_panel(
            "Backup Path", path, self.on_done, None, settings.notify_cancelled)

    def on_done(self, entered_path):
        path = settings.expand_path(entered_path.strip())
        if not self.is_valid(path):
            sublime.error_message("Please provide a valid path for backup.")
            self.prompt(entered_path)
        elif self.confirm(path):
            self.perform(path)
        else:
            self.prompt(entered_path)

    def confirm(self, path):
        return True


class BackupCommand(LocationCommand):

    def is_valid(self, path):
        return os.path.isabs(path)

    def confirm(self, path):
        if not os.path.exists(path) or (os.path.isdir(path) and not os.listdir(path)):
            return True

        question = "Replace it?"
        if settings.get_psync_settings()["previous_backups_to_keep"] > 0:
            question = "Create a new one? The existing backup is kept as a previous version."
        return sublime.ok_cancel_dialog("Backup already exists @ %s \n%s" % (path, question), "Continue")

    def perform(self, path):
        try:
            if not os.path.isdir(os.path.dirname(path)):
                os.makedirs(os.path.dirname(path))
            self.format.create(
                path, settings.get_psync_settings()["previous_backups_to_keep"])
            settings.notify("%s created at %s" % (self.format.name, path))
        except Exception as e:
            settings.notify_error("Error while creating the backup", e)


class RestoreCommand(LocationCommand):

    def is_valid(self, path):
        return os.path.isdir(path) if self.format.is_folder else os.path.isfile(path)

    def perform(self, path):
        try:
            settings.log("PackageSync: Restoring from %s" % path, force=True)
            self.format.restore(path)
            package_control.install_restored_packages()
            settings.notify(
                "Backup restored. Missing packages are being installed.")
        except Exception as e:
            settings.notify_error("Error while restoring the backup", e)
