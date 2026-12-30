import sublime

import os
import fnmatch
import shutil
import unicodedata

try:
    from . import tools
except ValueError:
    from package_sync_helpers import tools

prompt_parameters = {}


def create_temp_backup():
    """
    Copy the user settings which are to be backed up to the temp backup folder.

    Errors are passed on to the caller, so that an incomplete copy never
    replaces an existing backup.
    """
    psync_settings = tools.get_psync_settings()

    if os.path.exists(tools.temp_backup_folder):
        shutil.rmtree(tools.temp_backup_folder, True)

    shutil.copytree(
        tools.user_settings_folder, tools.temp_backup_folder, ignore_dangling_symlinks=True)

    for root, dirs, files in os.walk(tools.temp_backup_folder):
        for dir in dirs:
            if dir in psync_settings["ignore_dirs"]:
                shutil.rmtree(os.path.join(root, dir), True)

        for file in files:
            absolute_path = os.path.join(root, file)
            relative_path = os.path.relpath(
                absolute_path, tools.temp_backup_folder)

            include_matches = [
                fnmatch.fnmatch(relative_path, p) for p in psync_settings["include_files"]]
            ignore_matches = [
                fnmatch.fnmatch(relative_path, p) for p in psync_settings["ignore_files"]]

            if any(ignore_matches) or not any(include_matches):
                os.remove(absolute_path)


def comparable_path(path):
    # The same file may be spelled differently in the backup and on disk, if
    # the file system ignores case (Windows, OSX)
    return unicodedata.normalize("NFC", path).lower()


def restore_from_temp():
    """
    Restore the user settings from the temp restore folder.

    Errors are passed on to the caller, so that it does not carry on as if the
    restore had worked.
    """
    package_control_file = os.path.join(
        tools.temp_restore_folder, "Package Control.sublime-settings")
    preserve_packages = tools.get_psync_settings()["preserve_packages"] != False

    # Read the package list first, so that nothing has been changed yet if the
    # backup turns out to be unusable
    new_installed_packages = None
    if os.path.isfile(package_control_file):
        new_installed_packages = tools.get_installed_packages_list(
            package_control_file)

    previous_preferences = tools.read_user_preferences()

    restored_paths = set()
    for src_root, dirs, files in os.walk(tools.temp_restore_folder):
        dst_root = src_root.replace(
            tools.temp_restore_folder, tools.user_settings_folder)
        restored_paths.add(comparable_path(dst_root))

        if not os.path.isdir(dst_root):
            tools.remove_path(dst_root)
            os.mkdir(dst_root)

        for file in files:
            src_file = os.path.join(src_root, file)
            dst_file = os.path.join(dst_root, file)
            restored_paths.add(comparable_path(dst_file))

            # Merged below, instead of being overwritten
            if preserve_packages and src_file == package_control_file:
                continue

            if os.path.isdir(dst_file):
                tools.remove_path(dst_file)
            tools.replace_file(src_file, dst_file)

    if not preserve_packages:
        # Delete the user settings which are not part of the backup. Only done
        # once everything has been restored, so that a failure can not leave the
        # user without any settings.
        for root, dirs, files in os.walk(tools.user_settings_folder):
            for name in dirs[:] + files:
                path = os.path.join(root, name)
                if comparable_path(path) in restored_paths:
                    continue

                if name in dirs:
                    dirs.remove(name)
                try:
                    tools.remove_path(path)
                except Exception as e:
                    tools.log("PackageSync: Unable to delete %s: %s" %
                              (path, str(e)), force=True)

    tools.apply_restored_preferences(previous_preferences)

    if new_installed_packages is not None:
        tools.restore_installed_packages_list(
            new_installed_packages, preserve_packages)


def backup_with_prompt_on_done(path):
    global prompt_parameters

    if os.path.exists(path) == True:

        if sublime.version()[0] == "2":
            if sublime.ok_cancel_dialog(
                    "Backup already exists @ %s \nReplace it?" % path, "Continue") == True:
                prompt_parameters["operation_to_perform"](path)

            else:
                tools.packagesync_cancelled()
        else:
            confirm_override = sublime.yes_no_cancel_dialog(
                "Backup already exists @ %s \n%s" % (path, tools.new_backup_question()), "Continue")

            if confirm_override == sublime.DIALOG_YES:
                prompt_parameters["operation_to_perform"](path)
            elif confirm_override == sublime.DIALOG_NO:
                prompt_parameters["initial_text"] = path
                prompt_for_location()
            else:
                tools.packagesync_cancelled()

    elif os.path.isabs(os.path.dirname(path)) == True:
        prompt_parameters["operation_to_perform"](path)

    else:
        sublime.error_message("Please provide a valid path for backup.")
        prompt_parameters["initial_text"] = path
        prompt_for_location()


def restore_with_prompt_on_done(path):
    global prompt_parameters

    if os.path.exists(path) == True:
        if prompt_parameters["type"] == "file" and os.path.isfile(path) == True:
            prompt_parameters["operation_to_perform"](path)

        elif prompt_parameters["type"] == "folder" and os.path.isdir(path) == True:
            prompt_parameters["operation_to_perform"](path)

        else:
            sublime.error_message("Please provide a valid path for backup.")
            prompt_parameters["initial_text"] = path
            prompt_for_location()

    else:
        sublime.error_message("Please provide a valid path for backup.")
        prompt_parameters["initial_text"] = path
        prompt_for_location()


def prompt_for_location():
    if prompt_parameters["mode"] == "backup":
        prompt_parameters["window_context"].show_input_panel("Backup Path", prompt_parameters[
                                                             "initial_text"], backup_with_prompt_on_done, None, tools.packagesync_cancelled)
    elif prompt_parameters["mode"] == "restore":
        prompt_parameters["window_context"].show_input_panel("Backup Path", prompt_parameters[
                                                             "initial_text"], restore_with_prompt_on_done, None, tools.packagesync_cancelled)
