# ClickForMe v0.2.0

ClickForMe now comes as a Windows app you unzip and run, with no Python needed. It remembers your settings, keeps notes with each recording, saves playback presets, loads files dropped on its window, and speaks twelve languages.

## Highlights

- **Ready-to-run Windows app.** Download one zip, unzip it, and start `ClickForMe.exe`.
- **Your settings stay.** Language, human-like clicks, random offset, loop, and the window's size and position are restored on every start.
- **Portable mode.** Keep the app, its settings and its logs together on a USB stick.
- **Recording details.** Give a recording a title, notes and tags. They are saved in the `.cfm.json` file.
- **Playback presets.** Save your playback options under a name and apply them with one click. Share them with others as `.cfm-presets.json` files.
- **Easier editing.** Move an action up or down (`Alt+Up` / `Alt+Down`), or duplicate it (`Ctrl+D`).
- **Drag and drop.** Drop a `.cfm.json` file on the window to load it.
- **Tray icon.** Closing the window can keep ClickForMe running in the tray, with your hotkeys still active. Play, stop or quit from the tray menu.
- **Quick tour.** A short tour on first start shows the basics. Open it again any time with **Quick Tour**.
- **Twelve languages.** Japanese, Simplified Chinese, Korean and Polish join Turkish, English, German, Spanish, Russian, French, Italian and Portuguese.
- **Safer saving.** Recordings are written in a way that a crash or a locked file can no longer leave half a file behind.

## Download and Install (Windows 10 and 11, 64-bit)

1. Download `ClickForMe-0.2.0-win64.zip` from the assets below.
2. Unzip it anywhere you like, and open the `ClickForMe` folder.
3. Start `ClickForMe.exe`.

The app is not code-signed yet, so Windows SmartScreen may say "Windows protected your PC" the first time. Select **More info**, then **Run anyway**.

To check the download, compare its SHA-256 hash with the `.sha256` file next to it:

```powershell
Get-FileHash .\ClickForMe-0.2.0-win64.zip -Algorithm SHA256
```

**Where your data goes.** Settings, presets and logs are kept in `%APPDATA%\ClickForMe`, so they carry over when you unzip a newer version.

**Portable mode.** Create an empty file named `ClickForMe.portable` next to `ClickForMe.exe`. ClickForMe then keeps its settings, presets and logs in that folder instead. The folder must be writable.

## Known Limitations

- **Recordings saved by 0.2.0 do not open in 0.1.0.** They use a new file format (version 2) that holds the recording details. Version 0.2.0 still opens recordings saved by 0.1.0.
- **Some translations are machine-made.** The Japanese, Chinese, Korean and Polish translations, and the newer text in the other languages, have not yet been checked by native speakers. [Corrections are welcome](https://github.com/suspiriaa/ClickForMe/blob/main/docs/localization.md#waiting-for-native-review).
- **SmartScreen warning.** The app is not code-signed, so Windows may warn on first start (see above).
- **Drag and drop limits.** Files must be dropped on the window's content, not its title bar. Dropping does not work while ClickForMe runs as administrator.
- **Extra mouse buttons.** Vendor-specific mouse buttons beyond the standard five are still not recorded.

## Reporting a Problem

Open an issue on [GitHub](https://github.com/suspiriaa/ClickForMe/issues). Attach the log file, `%APPDATA%\ClickForMe\logs\clickforme.log` (in portable mode, `logs\clickforme.log` next to the app). It helps a lot.

## Support ClickForMe

ClickForMe is free and open source. If it saves you time, you can support its development:

- [Patreon](https://www.patreon.com/cw/Tonuce)
- [Kreosus](https://kreosus.com/tonuce)
- [Star the project on GitHub](https://github.com/suspiriaa/ClickForMe)

The full list of changes is in the [changelog](https://github.com/suspiriaa/ClickForMe/blob/main/CHANGELOG.md).
