import sublime
import sublime_plugin
import os
import tempfile
import time
import shutil
import zipfile
import json
import sys

# Sublime Text only reloads this file when the package is updated. Without this, the
# helper modules of the previous version would be used until the next restart.
for module_name in list(sys.modules):
    if module_name.startswith("%s.package_sync_helpers" % __package__):
        del sys.modules[module_name]

try:
    from .package_sync_helpers import cloud
    from .package_sync_helpers import tools
    from .package_sync_helpers import online
    from .package_sync_helpers import offline
except ValueError:
    from package_sync_helpers import cloud
    from package_sync_helpers import tools
    from package_sync_helpers import online
    from package_sync_helpers import offline

sync_queue = online.Queue()


class PsyncLocalBackupListCommand(sublime_plugin.WindowCommand):

    # def is_enabled(self):
    #     return True

    def run(self):
        psync_settings = tools.get_psync_settings()

        if psync_settings["prompt_for_location"] == False:
            list_backup_path = psync_settings["list_backup_path"]

            backup_path = None
            try:
                if list_backup_path == "":
                    backup_path = tools.default_list_backup_path
                elif os.path.exists(list_backup_path):
                    if tools.confirm_new_backup(list_backup_path):
                        backup_path = list_backup_path
                    else:
                        backup_path = None
                elif os.path.isabs(os.path.dirname(list_backup_path)):
                    backup_path = list_backup_path
                else:
                    sublime.error_message(
                        "Invalid path provided in user-settings. Please correct & then retry.")
                    backup_path = None
            except Exception as e:
                tools.notify_error("Error while fetching backup path.", e)

            self.backup_pkg_list(backup_path)
        else:
            offline.prompt_parameters = {
                "mode": "backup",
                "type": "file",
                "window_context": self.window,
                "initial_text": tools.default_list_backup_path,
                "operation_to_perform": self.backup_pkg_list,
                "on_change": None,
                "on_cancel": tools.packagesync_cancelled
            }
            offline.prompt_for_location()

    def backup_pkg_list(self, backup_path):
        if backup_path is not None:
            try:
                package_control_settings = sublime.load_settings(
                    "Package Control.sublime-settings")
                installed_packages = package_control_settings.get(
                    "installed_packages") or []

                if not os.path.exists(os.path.dirname(backup_path)):
                    os.makedirs(os.path.dirname(backup_path))

                temp_list_file_path = os.path.join(
                    tempfile.gettempdir(), str(time.time())) + ".txt"
                try:
                    with open(temp_list_file_path, "w") as _backupFile:
                        json.dump(
                            {"installed_packages": installed_packages}, _backupFile, indent=4)
                    tools.replace_file(
                        temp_list_file_path, backup_path, tools.get_psync_settings()["previous_backups_to_keep"])
                finally:
                    tools.remove_path(temp_list_file_path)

                tools.notify("Backup of installed packages list created at %s" %
                             backup_path)
            except Exception as e:
                tools.notify_error("Error while backing up installed packages list", e)
        else:
            tools.packagesync_cancelled()


class PsyncLocalRestoreListCommand(sublime_plugin.WindowCommand):

    # def is_enabled(self):
    #     return True

    def run(self):
        psync_settings = tools.get_psync_settings()

        if psync_settings["prompt_for_location"] == False:
            list_backup_path = psync_settings["list_backup_path"]

            backup_path = None
            try:
                if list_backup_path == "":
                    backup_path = tools.default_list_backup_path
                elif os.path.isfile(list_backup_path):
                    backup_path = list_backup_path
                else:
                    sublime.error_message(
                        "Invalid path provided in user-settings. Please correct & then retry.")
                    backup_path = None
            except Exception as e:
                tools.notify_error("Error while fetching backup path.", e)

            self.restore_pkg_list(backup_path)
        else:
            offline.prompt_parameters = {
                "mode": "restore",
                "type": "file",
                "window_context": self.window,
                "initial_text": tools.default_list_backup_path,
                "operation_to_perform": self.restore_pkg_list,
                "on_change": None,
                "on_cancel": tools.packagesync_cancelled
            }
            offline.prompt_for_location()

    def restore_pkg_list(self, backup_path):
        if backup_path is not None:
            try:
                tools.log("PackageSync: Restoring package list from %s" %
                      backup_path)
                tools.restore_installed_packages_list(
                    tools.get_installed_packages_list(backup_path),
                    tools.get_psync_settings()["preserve_packages"] != False)

                tools.install_new_packages()
                tools.notify("Backup restored. Missing packages are being installed.")

            except Exception as e:
                tools.notify_error("Error while restoring packages from package list", e)
        else:
            tools.packagesync_cancelled()


class PsyncLocalBackupFolderCommand(sublime_plugin.WindowCommand):

    # def is_enabled(self):
    #     return True

    def run(self):
        psync_settings = tools.get_psync_settings()

        if psync_settings["prompt_for_location"] == False:
            folder_backup_path = psync_settings["folder_backup_path"]

            backup_path = None
            try:
                if folder_backup_path == "":
                    backup_path = tools.default_folder_backup_path
                elif os.path.exists(folder_backup_path) and len(os.listdir(folder_backup_path)) > 0:
                    if tools.confirm_new_backup(folder_backup_path):
                        backup_path = folder_backup_path
                    else:
                        backup_path = None
                elif os.path.isabs(os.path.dirname(folder_backup_path)):
                    backup_path = folder_backup_path
                else:
                    sublime.error_message(
                        "Invalid path provided in user-settings. Please correct & then retry.")
                    backup_path = None
            except Exception as e:
                tools.notify_error("Error while fetching backup path.", e)

            self.backup_folder(backup_path)
        else:
            offline.prompt_parameters = {
                "mode": "backup",
                "type": "folder",
                "window_context": self.window,
                "initial_text": tools.default_folder_backup_path,
                "operation_to_perform": self.backup_folder,
                "on_change": None,
                "on_cancel": tools.packagesync_cancelled
            }
            offline.prompt_for_location()

    def backup_folder(self, backup_path):
        if backup_path is not None:
            try:
                offline.create_temp_backup()

                tools.replace_folder(
                    tools.temp_backup_folder, backup_path, tools.get_psync_settings()["previous_backups_to_keep"])

                tools.notify("Backup of packages & settings created at %s" %
                             backup_path)
            except Exception as e:
                tools.notify_error("Error while backing up packages to folder", e)
        else:
            tools.packagesync_cancelled()


class PsyncLocalRestoreFolderCommand(sublime_plugin.WindowCommand):

    # def is_enabled(self):
    #     return True

    def run(self):
        psync_settings = tools.get_psync_settings()

        if psync_settings["prompt_for_location"] == False:
            folder_backup_path = psync_settings["folder_backup_path"]

            backup_path = None
            try:
                if folder_backup_path == "":
                    backup_path = tools.default_folder_backup_path
                elif os.path.isdir(folder_backup_path):
                    backup_path = folder_backup_path
                else:
                    sublime.error_message(
                        "Invalid path provided in user-settings. Please correct & then retry.")
                    backup_path = None
            except Exception as e:
                tools.notify_error("Error while fetching backup path.", e)

            self.restore_folder(backup_path)
        else:
            offline.prompt_parameters = {
                "mode": "restore",
                "type": "folder",
                "window_context": self.window,
                "initial_text": tools.default_folder_backup_path,
                "operation_to_perform": self.restore_folder,
                "on_change": None,
                "on_cancel": tools.packagesync_cancelled
            }
            offline.prompt_for_location()

    def restore_folder(self, backup_path):
        if backup_path is not None:
            try:
                tools.log(
                    "PackageSync: Restoring package list & user settings from %s" % backup_path, force=True)
                # Backup PackageSync user settings before restore operation
                packagesync_settings_backup = os.path.join(
                    tempfile.gettempdir(), str(time.time()))
                packagesync_settings_original = os.path.join(
                    tools.user_settings_folder, "PackageSync.sublime-settings")
                # Verify that user setting are present before backing up
                if os.path.exists(packagesync_settings_original):
                    shutil.copy2(
                        packagesync_settings_original, packagesync_settings_backup)
                    tools.log("PackageSync: PackageSync.sublime-settings backed up to %s" %
                          packagesync_settings_backup, force=True)

                if os.path.exists(tools.temp_restore_folder):
                    shutil.rmtree(tools.temp_restore_folder, True)
                # Copy to temp restore folder & restore as per the preserve
                # setting
                shutil.copytree(backup_path, tools.temp_restore_folder)
                try:
                    offline.restore_from_temp()
                finally:
                    # Restore PackageSync user settings if they were backed up,
                    # even if the restore operation has failed
                    if os.path.exists(packagesync_settings_backup) and not os.path.exists(packagesync_settings_original) \
                            and os.path.isdir(tools.user_settings_folder):
                        shutil.copy2(
                            packagesync_settings_backup, packagesync_settings_original)
                        tools.log("PackageSync: PackageSync.sublime-settings restored from %s" %
                              packagesync_settings_backup, force=True)

                tools.install_new_packages()
                tools.notify("Backup restored. Missing packages are being installed.")

            except Exception as e:
                tools.notify_error("Error while restoring packages from folder", e)
        else:
            tools.packagesync_cancelled()


class PsyncLocalBackupZipCommand(sublime_plugin.WindowCommand):

    # def is_enabled(self):
    #     return True

    def run(self):
        psync_settings = tools.get_psync_settings()

        if psync_settings["prompt_for_location"] == False:
            zip_backup_path = psync_settings["zip_backup_path"]

            backup_path = None
            try:
                if zip_backup_path == "":
                    backup_path = tools.default_zip_backup_path
                elif os.path.exists(zip_backup_path):
                    if tools.confirm_new_backup(zip_backup_path):
                        backup_path = zip_backup_path
                    else:
                        backup_path = None
                elif os.path.isabs(os.path.dirname(zip_backup_path)):
                    backup_path = zip_backup_path
                else:
                    sublime.error_message(
                        "Invalid path provided in user-settings. Please correct & then retry.")
                    backup_path = None
            except Exception as e:
                tools.notify_error("Error while fetching backup path.", e)

            self.backup_zip(backup_path)
        else:
            offline.prompt_parameters = {
                "mode": "backup",
                "type": "file",
                "window_context": self.window,
                "initial_text": tools.default_zip_backup_path,
                "operation_to_perform": self.backup_zip,
                "on_change": None,
                "on_cancel": tools.packagesync_cancelled
            }
            offline.prompt_for_location()

    def backup_zip(self, backup_path):
        if backup_path is not None:
            try:
                offline.create_temp_backup()

                temp_zip_file_path = os.path.join(
                    tempfile.gettempdir(), str(time.time())) + ".zip"

                # create temp backup zip from the temp backup
                z = zipfile.ZipFile(temp_zip_file_path, 'w')
                basePath = tools.temp_backup_folder.rstrip("\\/") + ""
                basePath = basePath.rstrip("\\/")

                for root, dirs, files in os.walk(tools.temp_backup_folder):
                    for item in (files + dirs):
                        itemPath = os.path.join(root, item)
                        inZipPath = itemPath.replace(
                            basePath, "", 1).lstrip("\\/")
                        z.write(itemPath, inZipPath)

                # close the temp backup file
                z.close()

                if not os.path.exists(os.path.dirname(backup_path)):
                    os.makedirs(os.path.dirname(backup_path))
                try:
                    tools.replace_file(
                        temp_zip_file_path, backup_path, tools.get_psync_settings()["previous_backups_to_keep"])
                finally:
                    tools.remove_path(temp_zip_file_path)

                tools.notify("Zip backup of packages & settings created at %s" %
                             backup_path)
            except Exception as e:
                tools.notify_error("Error while backing up packages to zip file", e)
        else:
            tools.packagesync_cancelled()


class PsyncLocalRestoreZipCommand(sublime_plugin.WindowCommand):

    # def is_enabled(self):
    #     return True

    def run(self):
        psync_settings = tools.get_psync_settings()

        if psync_settings["prompt_for_location"] == False:
            zip_backup_path = psync_settings["zip_backup_path"]

            backup_path = None
            try:
                if zip_backup_path == "":
                    backup_path = tools.default_zip_backup_path
                elif os.path.isfile(zip_backup_path):
                    backup_path = zip_backup_path
                else:
                    sublime.error_message(
                        "Invalid path provided in user-settings. Please correct & then retry.")
                    backup_path = None
            except Exception as e:
                tools.notify_error("Error while fetching backup path.", e)

            self.restore_zip(backup_path)
        else:
            offline.prompt_parameters = {
                "mode": "restore",
                "type": "file",
                "window_context": self.window,
                "initial_text": tools.default_zip_backup_path,
                "operation_to_perform": self.restore_zip,
                "on_change": None,
                "on_cancel": tools.packagesync_cancelled
            }
            offline.prompt_for_location()

    def restore_zip(self, backup_path):
        if backup_path is not None:
            try:
                tools.log(
                    "PackageSync: Restoring package list & user settings from %s" % backup_path, force=True)
                # Backup PackageSync user settings before restore operation
                packagesync_settings_backup = os.path.join(
                    tempfile.gettempdir(), str(time.time()))
                packagesync_settings_original = os.path.join(
                    tools.user_settings_folder, "PackageSync.sublime-settings")
                # Verify that user setting are present before backing up
                if os.path.exists(packagesync_settings_original):
                    shutil.copy2(
                        packagesync_settings_original, packagesync_settings_backup)
                    tools.log("PackageSync: PackageSync.sublime-settings backed up to %s" %
                          packagesync_settings_backup, force=True)

                if os.path.exists(tools.temp_restore_folder):
                    shutil.rmtree(tools.temp_restore_folder, True)

                # Extract to temp restore folder & then perform restore operation
                # as per the preserve setting
                #
                # Sublime 2 has Python 2.6.9 as interpreter. So using with zipfile.ZipFile would not work
                # Therefore explicitly open & close the zip file for operation
                z = zipfile.ZipFile(backup_path, "r")
                z.extractall(tools.temp_restore_folder)
                z.close()

                try:
                    offline.restore_from_temp()
                finally:
                    # Restore PackageSync user settings if they were backed up,
                    # even if the restore operation has failed
                    if os.path.exists(packagesync_settings_backup) and not os.path.exists(packagesync_settings_original) \
                            and os.path.isdir(tools.user_settings_folder):
                        shutil.copy2(
                            packagesync_settings_backup, packagesync_settings_original)
                        tools.log("PackageSync: PackageSync.sublime-settings restored from %s" %
                              packagesync_settings_backup, force=True)

                tools.install_new_packages()
                tools.notify("Backup restored. Missing packages are being installed.")

            except Exception as e:
                tools.notify_error("Error while restoring packages from zip file", e)
        else:
            tools.packagesync_cancelled()


class PsyncOnlineSyncEnableCommand(sublime_plugin.WindowCommand):

    def is_enabled(self):
        s = tools.get_psync_settings()
        return not s.get("online_sync_enabled", False)

    def run(self):
        s = sublime.load_settings("PackageSync.sublime-settings")
        s.set("online_sync_enabled", True)
        sublime.save_settings("PackageSync.sublime-settings")

        # Start watcher
        tools.start_watcher(tools.get_psync_settings())

        # Run online package syncing module
        sublime.run_command("psync_online_sync", {"mode": ["pull", "push"]})


class PsyncOnlineSyncDisableCommand(sublime_plugin.WindowCommand):

    def is_enabled(self):
        s = tools.get_psync_settings()
        return s.get("online_sync_enabled", False)

    def run(self):
        s = sublime.load_settings("PackageSync.sublime-settings")
        s.set("online_sync_enabled", False)
        sublime.save_settings("PackageSync.sublime-settings")

        # Stop watcher
        tools.stop_watcher()


class PsyncOnlineSyncCommand(sublime_plugin.ApplicationCommand):

    def is_enabled(self):
        s = tools.get_psync_settings()
        return s.get("online_sync_enabled", False) and s.get("online_sync_folder", False) != False

    def run(self, mode=["pull", "push"], override=False):
        # Load settings
        settings = sublime.load_settings("PackageSync.sublime-settings")

        # Check for valid online_sync_folder
        online_sync_folder = tools.get_psync_settings()["online_sync_folder"]
        if not os.path.isdir(online_sync_folder):
            sublime.error_message(
                "Invalid path provided for online_sync_folder in PackageSync settings. Online syncing has been turned off. Please correct and retry.\n %s" % online_sync_folder)
            settings.set("online_sync_enabled", False)
            sublime.save_settings("PackageSync.sublime-settings")
            return

        # Check if sync is already running
        if not sync_queue.has("sync_online"):
            t = online.Sync(mode, override)
            sync_queue.add(t, "sync_online")
        else:
            tools.log("PackageSync: Sync operation already running.", force=True)


class PsyncOnlinePullItemCommand(sublime_plugin.ApplicationCommand):

    def is_enabled(self):
        s = tools.get_psync_settings()
        return s.get("online_sync_enabled", False) and s.get("online_sync_folder", False) and os.path.isdir(s.get("online_sync_folder"))

    def run(self, item):
        tools.log("PsyncOnlinePullItemCommand %s", item)

        # Start a thread to pull the current item
        t = online.Sync(mode=["pull"], item=item)
        sync_queue.add(t)


class PsyncOnlinePushItemCommand(sublime_plugin.ApplicationCommand):

    def is_enabled(self):
        s = tools.get_psync_settings()
        return s.get("online_sync_enabled", False) and s.get("online_sync_folder", False) and os.path.isdir(s.get("online_sync_folder"))

    def run(self, item):
        tools.log("PsyncOnlinePushItemCommand %s", item)

        # Start a thread to push the current item
        t = online.Sync(mode=["push"], item=item)
        sync_queue.add(t)


class PsyncOnlineSyncFolderCommand(sublime_plugin.WindowCommand):

    def is_enabled(self):
        return not sync_queue.has("sync_online")

    def run(self):
        # Not expanded, for the user to see what is in the settings
        sync_folder = sublime.load_settings(
            "PackageSync.sublime-settings").get("online_sync_folder")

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
                tools.packagesync_cancelled()
            else:
                # The quick panel has to be closed first
                sublime.set_timeout(lambda: self.prompt(choices[index][1]), 10)

        self.window.show_quick_panel(choices, on_select)

    def prompt(self, path):
        self.window.show_input_panel(
            "Online Sync Folder", path, self.on_done, None, tools.packagesync_cancelled)

    def on_done(self, entered_path):
        try:
            self.set_sync_folder(entered_path.strip())
        except Exception as e:
            tools.notify_error("Error while setting the online sync folder", e)

    def set_sync_folder(self, entered_path):
        path = tools.expand_path(entered_path)
        if not os.path.isabs(path):
            sublime.error_message("Invalid Path \n %s" % path)
            self.prompt(entered_path)
            return

        user_folder = os.path.realpath(tools.user_settings_folder)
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

        settings = sublime.load_settings("PackageSync.sublime-settings")
        settings.clear_on_change("package_sync")
        try:
            # Reset last-run file for Package Control & PackageSync
            for name in ("Package Control.last-run", "PackageSync.last-run"):
                last_run_file = os.path.join(tools.user_settings_folder, name)
                if os.path.isfile(last_run_file):
                    os.remove(last_run_file)

            # Adjust settings
            settings.set("online_sync_enabled", True)
            settings.set("online_sync_folder", entered_path)
            sublime.save_settings("PackageSync.sublime-settings")
            tools.notify("The online sync folder has been set to %s" % path)

            tools.start_watcher(tools.get_psync_settings())

            # Run pkg_sync
            sublime.set_timeout(lambda: sublime.run_command(
                "psync_online_sync", {"mode": ["pull", "push"], "override": override}), 1000)

        finally:
            # Add the on_change listener again
            sublime.set_timeout(
                lambda: settings.add_on_change("package_sync", tools.restart_watcher), 500)


def plugin_loaded():
    tools.init_paths()

    s = sublime.load_settings("PackageSync.sublime-settings")
    s.clear_on_change("package_sync")
    s.add_on_change("package_sync", tools.restart_watcher)
    sublime.save_settings("PackageSync.sublime-settings")

    # Start watcher
    sublime.set_timeout(
        lambda: tools.start_watcher(tools.get_psync_settings()), 100)

    # Run online package syncing
    sublime.set_timeout(lambda: sublime.run_command(
        "psync_online_sync", {"mode": ["pull", "push"]}), 1000)


def plugin_unloaded():
    s = sublime.load_settings("PackageSync.sublime-settings")
    s.clear_on_change("package_sync")
    sublime.save_settings("PackageSync.sublime-settings")

    # Stop folder watcher
    tools.stop_watcher()


if sublime.version()[0] == "2":
    plugin_loaded()
