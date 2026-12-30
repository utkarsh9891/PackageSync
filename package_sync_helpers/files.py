"""
Finding, copying & replacing files without losing anything if that fails.
"""
import fnmatch
import os
import shutil
import time

import sublime

from . import settings


def read_settings_file(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        # Sublime Text writes trailing commas & allows comments in its settings
        # files. The json module accepts neither of them.
        return sublime.decode_value(f.read())


def is_synced(relative_path, psync_settings):
    """
    Check the include_files & ignore_files settings. The latter take precedence.
    """
    def matches(patterns):
        return any(fnmatch.fnmatch(relative_path, pattern) for pattern in patterns)

    return matches(psync_settings["include_files"]) and not matches(psync_settings["ignore_files"])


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

            if not is_synced(relative_path, psync_settings):
                continue

            try:
                version = os.path.getmtime(absolute_path)
            except OSError:
                # Deleted in the meantime
                continue

            found_files[relative_path] = {
                "version": version, "path": absolute_path, "dir": os.path.dirname(relative_path)}

    return found_files


def remove_path(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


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
    copy_path = os.path.join(settings.data_folder(), reason, relative_path)
    if not os.path.isdir(os.path.dirname(copy_path)):
        os.makedirs(os.path.dirname(copy_path))
    replace_file(path, copy_path)
    return copy_path
