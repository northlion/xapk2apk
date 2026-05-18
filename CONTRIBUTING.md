# Contributing

Thanks for helping improve `xapk2apk`.

## Development Setup

```powershell
git clone https://github.com/your-name/xapk2apk.git
cd xapk2apk
python -m unittest discover -s tests -v
```

The project currently uses only the Python standard library.

## Pull Requests

- Keep changes focused.
- Add or update tests for behavior changes.
- Do not commit APK, XAPK, OBB, keystore, or downloaded jar files.
- Run the test suite before opening a pull request.

## Third-Party Tools

`xapk2apk` can download helper jars at runtime:

- APKEditor from `REAndroid/APKEditor`
- uber-apk-signer from `patrickfav/uber-apk-signer`

These jars are not vendored in this repository.
