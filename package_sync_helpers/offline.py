import sublime

import os
import fnmatch
import shutil

try:
    from . import tools
except ValueError:
    from package_sync_helpers import tools

prompt_parameters = {}


def create_temp_backup():
    psync_settings = tools.get_psync_settings()

    try:
        if os.path.exists(tools.temp_backup_folder):
            shutil.rmtree(tools.temp_backup_folder, True)

        shutil.copytree(tools.user_settings_folder, tools.temp_backup_folder)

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

    except Exception as e:
        tools.log("PackageSync: Error while creating temp backup.", force=True)
        tools.log("PackageSync: Error message: %s" % str(e), force=True)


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

    if not preserve_packages:
        # Delete all existing user settings & restore from temp backup
        shutil.rmtree(tools.user_settings_folder, True)
        shutil.copytree(
            tools.temp_restore_folder, tools.user_settings_folder)

    else:
        for src_root, dirs, files in os.walk(tools.temp_restore_folder):
            dst_root = src_root.replace(
                tools.temp_restore_folder, tools.user_settings_folder)

            if not os.path.exists(dst_root):
                os.mkdir(dst_root)

            for file in files:
                src_file = os.path.join(src_root, file)
                dst_file = os.path.join(dst_root, file)

                # Merged below, instead of being overwritten
                if src_file == package_control_file:
                    continue

                if os.path.exists(dst_file):
                    os.remove(dst_file)
                shutil.move(src_file, dst_root)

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
                "Backup already exists @ %s \nReplace it?" % path, "Continue")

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
