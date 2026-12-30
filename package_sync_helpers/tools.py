import sublime
import sublime_plugin

import os
import shutil
import sys
import tempfile
import time
import json
import fnmatch
import threading

# Never installed or removed by PackageSync, as both of them are running
PROTECTED_PACKAGES = ("Package Control", "PackageSync")

local_watcher = None
remote_watcher = None


def expand_path(path):
    """
    Expand ~ and environment variables, so that a path works on every machine.
    """
    return os.path.expandvars(os.path.expanduser(path)) if path else ""


def get_psync_settings():
    s = sublime.load_settings("PackageSync.sublime-settings")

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
        psync_settings['ignore_files'].append("PackageSync.sublime-settings")

    return psync_settings


def set_psync_settings(**kwargs):
    s = sublime.load_settings("PackageSync.sublime-settings")
    for setting, value in kwargs.items():
        s.set(setting, value)
    sublime.save_settings("PackageSync.sublime-settings")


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


def init_paths():
    desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")

    #: Path of file to be used when backing up to or restoring from the sublime-settings file for Package Control
    global default_list_backup_path
    default_list_backup_path = os.path.join(
        desktop_path, "SublimePackagesList.txt")

    #: Path of the installed "/packages/user/" folder to backup or restore
    global user_settings_folder
    user_settings_folder = os.path.join(sublime.packages_path(), "User")

    #: Path to be used when backing up to or restoring from the "/packages/user" folder as a folder
    global default_folder_backup_path
    default_folder_backup_path = os.path.join(
        desktop_path, "SublimePackagesBackup")

    #: Path to be used when backing up to or restoring from the "/packages/user" folder as a zip file
    global default_zip_backup_path
    default_zip_backup_path = os.path.join(
        desktop_path, "SublimePackagesBackup.zip")

    #: Path to be used as temporary location to store files during backup operation
    global temp_backup_folder
    temp_backup_folder = os.path.join(
        tempfile.gettempdir(), "backup_" + str(time.time()))

    #: Path to be used as temporary location to store files during restore operation
    global temp_restore_folder
    temp_restore_folder = os.path.join(
        tempfile.gettempdir(), "restore_" + str(time.time()))


def add_packagesync_to_installed_packages():
    package_control_settings = sublime.load_settings(
        "Package Control.sublime-settings")
    installed_packages = package_control_settings.get(
        "installed_packages") or []

    if "PackageSync" not in installed_packages:
        log("PackageSync: Adding self to installed packages list")
        installed_packages.append("PackageSync")

    package_control_settings.set("installed_packages", installed_packages)
    sublime.save_settings("Package Control.sublime-settings")


def restore_installed_packages_list(packages, preserve_existing):
    """
    Write a restored package list to the Package Control settings.

    With preserve_existing, the packages which are already listed are kept.
    Package Control uninstalls any package that is missing from this list.
    """
    package_control_settings = sublime.load_settings(
        "Package Control.sublime-settings")

    installed_packages = []
    if preserve_existing:
        installed_packages = package_control_settings.get(
            "installed_packages") or []

    for package_name in packages:
        if package_name not in installed_packages:
            installed_packages.append(package_name)

    package_control_settings.set("installed_packages", installed_packages)
    sublime.save_settings("Package Control.sublime-settings")


def is_package_present(package_name):
    return os.path.exists(os.path.join(
        sublime.installed_packages_path(), package_name + ".sublime-package")) \
        or os.path.isdir(os.path.join(sublime.packages_path(), package_name))


def get_missing_packages():
    """
    List the packages which Package Control should have, but are not on disk.
    """
    package_control_settings = sublime.load_settings(
        "Package Control.sublime-settings")

    # Package Control's own option to never install missing packages
    if package_control_settings.get("install_missing", True) is False:
        return []

    # Both of the protected packages are running already
    return [item for item in package_control_settings.get("installed_packages") or []
            if item not in PROTECTED_PACKAGES and not is_package_present(item)]


def get_package_control_3_cleanup():
    """
    Get the module which installs missing & removes unlisted packages.

    Package Control 3 has no command for this. Returns None for other versions,
    or if it runs in another plugin host.
    """
    modules = "Package Control.package_control."
    if modules + "commands.install_packages_command" in sys.modules:
        return None
    return sys.modules.get(modules + "package_cleanup")


def run_package_control_install():
    try:
        cleanup = get_package_control_3_cleanup()
        if cleanup:
            # Remove the last-run file in order to trigger the package
            # installation
            pkg_control_last_run = os.path.join(
                sublime.packages_path(), "User", "Package Control.last-run")
            if os.path.isfile(pkg_control_last_run):
                os.remove(pkg_control_last_run)

            cleanup.PackageCleanup().start()
            return

        # The modules of Package Control may be in another plugin host, where they
        # can not be reached. Commands work across plugin hosts.
        missing_packages = get_missing_packages()
        log("PackageSync: Packages to install: %s" % missing_packages)

        # Never pass an empty list. Package Control treats it as "no filter" and
        # would install every package that exists.
        if not missing_packages:
            return

        sublime.run_command(
            "install_packages", {"packages": missing_packages, "unattended": True})
        # The same for Package Control 3 in another plugin host. Sublime Text
        # ignores commands which do not exist, so only one of them does something.
        if sublime.active_window():
            sublime.active_window().run_command(
                "advanced_install_package", {"packages": missing_packages})

    except Exception as e:
        notify_error("Error while installing packages via Package Control.", e)


def install_new_packages():
    # TODO: Verify whether this function call is actually needed. Added as
    # a hack only to cater to a user issue
    # Add PackageSync to the installed packages list if it has been removed
    add_packagesync_to_installed_packages()

    sublime.set_timeout(run_package_control_install, 1000)


def apply_synced_packages(previous_packages, packages):
    """
    Install & remove packages after the package list has been synced.
    """
    removed_packages = [item for item in previous_packages
                        if item not in packages and item not in PROTECTED_PACKAGES]

    # Sublime Text 3 may not notice that the file has changed
    settings = sublime.load_settings("Package Control.sublime-settings")
    current_packages = settings.get("installed_packages") or []
    new_packages = [
        item for item in current_packages if item not in removed_packages]
    new_packages += [item for item in packages if item not in new_packages]
    if set(new_packages) != set(current_packages):
        settings.set("installed_packages", new_packages)
        sublime.save_settings("Package Control.sublime-settings")

    # Package Control's own option to never remove unlisted packages
    if settings.get("remove_orphaned", True) is False:
        removed_packages = []

    present_packages = [
        item for item in removed_packages if is_package_present(item)]

    delay = 1000
    # Package Control 3 removes them on its own. An empty list must never be
    # passed here either.
    if present_packages and not get_package_control_3_cleanup():
        notify("Removing packages which were removed on another machine: %s" %
               ", ".join(present_packages))
        sublime.run_command("remove_packages", {"packages": present_packages})
        # Early versions of Package Control 4 do not wait for this to finish
        delay = 6000

    if present_packages or get_missing_packages():
        sublime.set_timeout(run_package_control_install, delay)


def load_last_run_data():
    try:
        with open(os.path.join(sublime.packages_path(), "User", "PackageSync.last-run"), "r", encoding="utf8") as f:
            last_run_data = json.load(f)
    except:
        last_run_data = {}

    return last_run_data


def save_last_run_data(**kwargs):
    # Load current last run data
    last_run_data = load_last_run_data()

    # Update with new values
    for key, value in kwargs.items():
        last_run_data[key] = value

    try:
        with open(os.path.join(sublime.packages_path(), "User", "PackageSync.last-run"), "w", encoding="utf8") as f:
            json.dump(last_run_data, f, sort_keys=True, indent=4)
    except Exception as e:
        log("PackageSync: Error while updating PackageSync.last-run", force=True)
        log("PackageSync: Error message %s" % str(e), force=True)


def read_settings_file(settings_path):
    with open(settings_path, "r", encoding="utf-8-sig") as f:
        # Sublime Text writes trailing commas & allows comments in its settings
        # files. The json module accepts neither of them.
        return sublime.decode_value(f.read())


def read_user_preferences():
    """
    Read the preferences from disk. Returns None if they can not be read.
    """
    path = os.path.join(user_settings_folder, "Preferences.sublime-settings")
    try:
        preferences = read_settings_file(path) if os.path.exists(path) else {}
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

    settings = sublime.load_settings("Preferences.sublime-settings")
    for key in previous_preferences:
        if key not in preferences:
            settings.erase(key)
    for key, value in preferences.items():
        if settings.get(key) != value:
            settings.set(key, value)


def get_installed_packages_list(settings_path):
    """
    Read the installed packages list from a backup or settings file.

    Raises an error if there is no valid list. An empty list must not be returned
    instead, as Package Control would then uninstall all packages.
    """
    package_control_settings = read_settings_file(settings_path)

    installed_packages = None
    if isinstance(package_control_settings, dict):
        installed_packages = package_control_settings.get("installed_packages")

    if not isinstance(installed_packages, list):
        raise ValueError(
            "No installed_packages list found in %s" % settings_path)

    return [item for item in installed_packages if isinstance(item, str)]


def find_files(path, psync_settings):
    """
    Find the files which are to be synced, by their path relative to the folder.
    """
    found_files = {}
    for root, dirs, files in os.walk(path):
        # Changed in place, for os.walk to skip them
        dirs[:] = [
            item for item in dirs if item not in psync_settings["ignore_dirs"]]

        for file in files:
            absolute_path = os.path.join(root, file)
            relative_path = os.path.relpath(absolute_path, path)

            if any(fnmatch.fnmatch(relative_path, p) for p in psync_settings["ignore_files"]) \
                    or not any(fnmatch.fnmatch(relative_path, p) for p in psync_settings["include_files"]):
                continue

            try:
                version = os.path.getmtime(absolute_path)
            except OSError:
                # Deleted in the meantime
                continue

            found_files[relative_path] = {
                "version": version, "path": absolute_path, "dir": os.path.dirname(relative_path)}

    return found_files


def previous_backup_path(path, number):
    base, extension = (path, "") if os.path.isdir(path) else os.path.splitext(path)
    return "%s (previous %d)%s" % (base, number, extension)


def keep_previous_backup(path, count):
    """
    Rename an existing backup, and all but the oldest of those before it.

    Returns the new path of the existing backup, or None if there is none to keep.
    """
    if count < 1 or not os.path.exists(path):
        return None

    paths = [previous_backup_path(path, number)
             for number in range(1, count + 1)]
    remove_path(paths[-1])
    for older, newer in zip(reversed(paths), reversed(paths[:-1])):
        if os.path.exists(newer):
            os.rename(newer, older)
    os.rename(path, paths[0])
    return paths[0]


def new_backup_question():
    if get_psync_settings()["previous_backups_to_keep"] > 0:
        return "Create a new one? The existing backup is kept as a previous version."
    return "Replace it?"


def confirm_new_backup(path):
    return sublime.ok_cancel_dialog(
        "Backup already exists @ %s \n%s" % (path, new_backup_question()))


def remove_path(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


def replace_file(source, target, previous_to_keep=0):
    """
    Copy source to target. An existing target stays intact if copying fails.
    """
    previous = None
    # Named so that it matches none of the file patterns used for syncing
    temp_target = os.path.join(
        os.path.dirname(target), ".psync-%s.tmp" % time.time())
    try:
        shutil.copy2(source, temp_target)
        previous = keep_previous_backup(target, previous_to_keep)
        os.replace(temp_target, target)
    except Exception:
        if previous and not os.path.exists(target):
            os.rename(previous, target)
        raise
    finally:
        if os.path.exists(temp_target):
            os.remove(temp_target)


def replace_folder(source, target, previous_to_keep=0):
    """
    Copy source to target. An existing target stays intact if copying fails.
    """
    # Keep a target which is a link to another folder
    target = os.path.realpath(target)
    temp_target = "%s.psync-%s" % (target, time.time())
    old_target = temp_target + "-old"

    try:
        shutil.copytree(source, temp_target)
        previous = keep_previous_backup(target, previous_to_keep)
        if os.path.exists(target):
            os.rename(target, old_target)
            previous = old_target
        try:
            os.rename(temp_target, target)
        except Exception:
            if previous:
                os.rename(previous, target)
            raise
    finally:
        shutil.rmtree(temp_target, True)

    shutil.rmtree(old_target, True)


def keep_copy(path, relative_path, reason):
    """
    Keep a copy of a file which online sync is about to delete or replace.
    """
    # Outside of the Packages folder, so that Sublime Text does not load it
    copy_path = os.path.join(
        os.path.dirname(sublime.packages_path()), "PackageSync Backup", reason, relative_path)
    if not os.path.isdir(os.path.dirname(copy_path)):
        os.makedirs(os.path.dirname(copy_path))
    replace_file(path, copy_path)
    return copy_path


def packagesync_cancelled():
    log("PackageSync: Backup/Restore/Sync operation cancelled", force=True)


def start_watcher(psync_settings):
    global local_watcher
    global remote_watcher

    # Never leave an old watcher running next to the new one
    stop_watcher()

    if not psync_settings.get("online_sync_enabled", False):
        return

    local_dir = os.path.join(sublime.packages_path(), "User")
    remote_dir = psync_settings.get("online_sync_folder")

    local_watcher = WatcherThread(
        local_dir, "psync_online_push_item", psync_settings)
    local_watcher.start()

    remote_watcher = WatcherThread(
        remote_dir, "psync_online_pull_item", psync_settings)
    remote_watcher.start()


def pause_watcher(status=True, local=True, remote=True):
    if local_watcher and local:
        local_watcher.pause(status)

    if remote_watcher and remote:
        remote_watcher.pause(status)


def restart_watcher():
    start_watcher(get_psync_settings())

    # Run sync operation
    sublime.set_timeout(
        lambda: sublime.run_command("psync_online_sync", {"mode": ["pull", "push"]}), 3000)


def stop_watcher():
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
                log("PackageSync: Error while watching for changes: %s" %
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

        self.files_map = find_files(dir_to_watch, psync_settings)
        self.pause = False

    def loop(self):
        with self.lock:
            previous_files = self.files_map
            self.files_map = find_files(self.dir_to_watch, self.psync_settings)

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
