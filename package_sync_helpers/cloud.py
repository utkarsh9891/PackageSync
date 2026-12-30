import json
import os


def _dropbox_folders(home):
    # Dropbox stores the location of its folder, which the user may have moved
    for base in (os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")):
        if base:
            yield os.path.join(base, "Dropbox", "info.json")
    yield os.path.join(home, ".dropbox", "info.json")


def _candidates(home):
    for info_file in _dropbox_folders(home):
        try:
            with open(info_file, "r", encoding="utf8") as f:
                for account in json.load(f).values():
                    yield "Dropbox", account["path"]
        except Exception:
            pass

    for variable in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.environ.get(variable):
            yield "OneDrive", os.environ[variable]

    # OSX, e.g. ~/Library/CloudStorage/GoogleDrive-name@example.com
    cloud_storage = os.path.join(home, "Library", "CloudStorage")
    if os.path.isdir(cloud_storage):
        for folder in sorted(os.listdir(cloud_storage)):
            path = os.path.join(cloud_storage, folder)
            if folder.startswith("GoogleDrive"):
                yield "Google Drive", os.path.join(path, "My Drive")
            elif not folder.startswith("."):
                yield folder.split("-")[0], path

    yield "iCloud Drive", os.path.join(
        home, "Library", "Mobile Documents", "com~apple~CloudDocs")
    yield "iCloud Drive", os.path.join(home, "iCloudDrive")
    if os.name == "nt":
        yield "Google Drive", "G:\\My Drive"

    for name in ("Dropbox", "OneDrive", "Google Drive", "Box", "Nextcloud", "ownCloud",
                 "Proton Drive", "pCloud Drive", "Sync"):
        yield name, os.path.join(home, name)


def find_cloud_folders():
    """
    List the (name, path) of the folders of known syncing applications.
    """
    folders = []
    known_paths = set()
    for name, path in _candidates(os.path.expanduser("~")):
        if not os.path.isdir(path):
            continue
        real_path = os.path.normcase(os.path.realpath(path))
        if real_path not in known_paths:
            known_paths.add(real_path)
            folders.append((name, path))
    return folders
