# Contributing to PackageSync

Thank you for helping out! For anything bigger than a small fix, please open an issue first, so that no work is wasted.

## Try your changes

1. Uninstall PackageSync if you have it installed through Package Control.
2. Clone your fork as `PackageSync` into the Packages folder of Sublime Text. `Preferences -> Browse Packages...` opens it.
3. Set `debug` to `true` in the settings of PackageSync & watch the console (`View -> Show Console`).

Use a [portable copy](https://www.sublimetext.com/docs/portable.html) of Sublime Text if you can. PackageSync deletes & overwrites settings, so a mistake can cost you your own.

## Tests

```
python3 -m unittest discover tests
```

These use a fake of the Sublime Text API & take less than a second. Please add a test for every bug fix.

Pull requests are also tested in real copies of Sublime Text 3 & 4 on Windows, see [tests/integration/run.py](tests/integration/run.py). You can run it yourself on Windows & Linux, with a throwaway copy of Sublime Text. Pull requests which only change the documentation, release notes or website are not tested.

## Code

| File | Purpose |
| --- | --- |
| `PackageSync.py` | the commands |
| `package_sync_helpers/backup.py` | backup & restore |
| `package_sync_helpers/sync.py` | online sync |
| `package_sync_helpers/watcher.py` | noticing changes in both folders |
| `package_sync_helpers/package_control.py` | installing & removing packages |
| `package_sync_helpers/cloud.py` | finding cloud folders |
| `package_sync_helpers/files.py` | finding, copying & replacing files |
| `package_sync_helpers/settings.py` | settings & messages |

The code has to work with Python 3.3, which Sublime Text 3 uses, and with 3.8 & 3.14 for Sublime Text 4. So please no f-strings, type hints for variables or `:=`. [AGENTS.md](AGENTS.md) lists the pitfalls worth knowing, for humans too.

## Releases

For maintainers:

1. Write the release note `messages/<version>.txt` & add it to `messages.json`. Package Control shows it to users after the update.
2. Add the version to `CHANGELOG.md`.
3. Merge to `master` & make sure that all checks have passed.
4. Create a GitHub release with the version as its tag, without a `v`. Package Control offers it to users from then on.
