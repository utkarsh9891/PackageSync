"""
Everything which deals with Package Control & its list of installed packages.
"""
import os
import sys

import sublime

from . import files
from . import settings

SETTINGS_FILE = "Package Control.sublime-settings"

# Never installed or removed by PackageSync, as both of them are running
PROTECTED_PACKAGES = ("Package Control", "PackageSync")


def get_package_list():
    return sublime.load_settings(SETTINGS_FILE).get("installed_packages") or []


def set_package_list(packages):
    if packages != get_package_list():
        sublime.load_settings(SETTINGS_FILE).set("installed_packages", packages)
        sublime.save_settings(SETTINGS_FILE)


def read_package_list(settings_path):
    """
    Read the installed packages list from a backup or settings file.

    Raises an error if there is no valid list. An empty list must not be returned
    instead, as Package Control would then uninstall all packages.
    """
    package_control_settings = files.read_settings_file(settings_path)

    installed_packages = None
    if isinstance(package_control_settings, dict):
        installed_packages = package_control_settings.get("installed_packages")

    if not isinstance(installed_packages, list):
        raise ValueError(
            "No installed_packages list found in %s" % settings_path)

    return [item for item in installed_packages if isinstance(item, str)]


def restore_package_list(packages, preserve_existing):
    """
    Use a restored package list. With preserve_existing, the packages which are
    already listed are kept.

    Package Control uninstalls any package that is missing from this list.
    """
    existing_packages = get_package_list() if preserve_existing else []
    set_package_list(existing_packages + [
        item for item in packages if item not in existing_packages])


def merge_package_lists(local, remote, last_synced):
    """
    Combine the changes which were made on both sides since the last sync.

    Without a last synced list, e.g. when a machine joins a sync folder, nothing
    is known to have been removed & all packages are kept.
    """
    removed = [item for item in last_synced or []
               if (item not in local or item not in remote)
               and item not in PROTECTED_PACKAGES]
    merged = remote + [item for item in local if item not in remote]
    return [item for item in merged if item not in removed]


def is_package_present(package_name):
    return os.path.exists(os.path.join(
        sublime.installed_packages_path(), package_name + ".sublime-package")) \
        or os.path.isdir(os.path.join(sublime.packages_path(), package_name))


def get_missing_packages():
    """
    List the packages which Package Control should have, but are not on disk.
    """
    # Package Control's own option to never install missing packages
    if sublime.load_settings(SETTINGS_FILE).get("install_missing", True) is False:
        return []

    return [item for item in get_package_list()
            if item not in PROTECTED_PACKAGES and not is_package_present(item)]


def get_version_3_cleanup():
    """
    Get the module which installs missing & removes unlisted packages.

    Package Control 3 has no command for this. Returns None for other versions,
    or if it runs in another plugin host.
    """
    modules = "Package Control.package_control."
    if modules + "commands.install_packages_command" in sys.modules:
        return None
    return sys.modules.get(modules + "package_cleanup")


def install_missing_packages():
    try:
        cleanup = get_version_3_cleanup()
        if cleanup:
            # Remove the last-run file in order to trigger the package
            # installation
            pkg_control_last_run = os.path.join(
                settings.user_folder(), "Package Control.last-run")
            if os.path.isfile(pkg_control_last_run):
                os.remove(pkg_control_last_run)

            cleanup.PackageCleanup().start()
            return

        # The modules of Package Control may be in another plugin host, where they
        # can not be reached. Commands work across plugin hosts.
        missing_packages = get_missing_packages()
        settings.log("PackageSync: Packages to install: %s" % missing_packages)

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
        settings.notify_error("Error while installing packages via Package Control.", e)


def install_restored_packages():
    # Package Control would uninstall PackageSync if the backup is without it
    restore_package_list(["PackageSync"], True)

    sublime.set_timeout(install_missing_packages, 1000)


def apply_synced_packages(previous_packages, packages):
    """
    Install & remove packages after the package list has been synced.
    """
    removed_packages = [item for item in previous_packages
                        if item not in packages and item not in PROTECTED_PACKAGES]

    # Sublime Text 3 may not notice that the file has changed
    current_packages = get_package_list()
    new_packages = [
        item for item in current_packages if item not in removed_packages]
    new_packages += [item for item in packages if item not in new_packages]
    if set(new_packages) != set(current_packages):
        set_package_list(new_packages)

    # Package Control's own option to never remove unlisted packages
    if sublime.load_settings(SETTINGS_FILE).get("remove_orphaned", True) is False:
        removed_packages = []

    present_packages = [
        item for item in removed_packages if is_package_present(item)]

    delay = 1000
    # Package Control 3 removes them on its own. An empty list must never be
    # passed here either.
    if present_packages and not get_version_3_cleanup():
        settings.notify("Removing packages which were removed on another machine: %s" %
               ", ".join(present_packages))
        sublime.run_command("remove_packages", {"packages": present_packages})
        # Early versions of Package Control 4 do not wait for this to finish
        delay = 6000

    if present_packages or get_missing_packages():
        sublime.set_timeout(install_missing_packages, delay)
