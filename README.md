# xapk2apk

[中文说明](README.zh-CN.md)

`xapk2apk` converts an XAPK archive into one APK that can be installed directly.

It handles two common XAPK layouts:

- a single APK inside the archive, which is extracted as-is
- split APKs, which are merged into a standalone APK with APKEditor and then re-signed with uber-apk-signer

OBB files are external app data. They usually cannot be embedded into a normal
APK unless the app itself is changed to read those assets from inside the APK.
When OBB files are present, the tool prints a warning.

## Requirements

- Python 3.10+
- Java 17+
- Internet access on first split-APK conversion, unless helper jars are already available locally

Helper jars are downloaded only when missing:

- [APKEditor](https://github.com/REAndroid/APKEditor)
- [uber-apk-signer](https://github.com/patrickfav/uber-apk-signer)

Downloaded helper jars are saved with stable names:

```text
tools/APKEditor.jar
tools/uber-apk-signer.jar
```

If these helper jars already exist locally, `xapk2apk` uses them directly and
does not check GitHub for updates.

## Usage

Recommended usage:

```powershell
python .\xapk2apk.py .\app.xapk
```

The default output is `app.apk` next to the input XAPK.

Choose an output path:

```powershell
python .\xapk2apk.py .\app.xapk -o .\out\app.apk
```

Example progress output:

```text
[xapk2apk] Input XAPK: E:\apps\app.xapk
[xapk2apk] Found 5 APK file(s), 0 OBB file(s)
[xapk2apk] Split APK detected; output APK: E:\apps\app.apk
[xapk2apk] Using APKEditor: E:\apps\tools\APKEditor.jar (download skipped)
[xapk2apk] Merging split APKs
[xapk2apk] Merged APK written: E:\apps\app.apk
[xapk2apk] Using signer: E:\apps\tools\uber-apk-signer.jar (download skipped)
[xapk2apk] Re-signing merged APK
[xapk2apk] Signature verified by signer
[xapk2apk] Done
Merged standalone APK: E:\apps\app.apk
```

## Helper Tool Locations

By default, split APK conversion first looks for helper jars in these locations:

```text
.\tools\APKEditor.jar
.\tools\uber-apk-signer.jar
```

It also supports these optional locations and environment variables:

```text
.\APKEditor.jar
.\uber-apk-signer.jar
APKEDITOR_JAR
UBER_APK_SIGNER_JAR
```

Use specific helper jars:

```powershell
python .\xapk2apk.py .\app.xapk --apkeditor .\tools\APKEditor.jar --signer .\tools\uber-apk-signer.jar
```

Disable automatic downloads:

```powershell
python .\xapk2apk.py .\app.xapk --no-download
```

## Other Modes

Overwrite an explicit output path:

```powershell
python .\xapk2apk.py .\app.xapk -o .\out\app.apk -f
```

Print JSON:

```powershell
python .\xapk2apk.py .\app.xapk --json
```

Suppress progress messages:

```powershell
python .\xapk2apk.py .\app.xapk --quiet
```

Extract split APKs without merging:

```powershell
python .\xapk2apk.py .\app.xapk --extract-splits
```

## Development

Run tests:

```powershell
python -m unittest discover -s tests -v
```

Install as a local command:

```powershell
python -m pip install -e .
xapk2apk .\app.xapk
```

## Notes

- Merged APKs are re-signed with a debug certificate by default, so they cannot
  be used as official updates for apps signed with another certificate.
- Some apps may rely on OBB data, runtime integrity checks, device targeting, or
  dynamic delivery behavior that cannot be represented by a single standalone APK.
- Only convert apps you have the right to inspect, modify, or redistribute.

## License

This project is licensed under the [MIT License](LICENSE).
