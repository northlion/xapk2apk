# Release Checklist

Before publishing the repository:

- Replace `https://github.com/your-name/xapk2apk` in `pyproject.toml` with the real repository URL.
- Confirm local sample APK/XAPK files are not staged.
- Confirm helper jars under `tools/` are not staged.
- Run `python -m unittest discover -s tests -v`.
- Create the GitHub repository and push `main`.
- Add repository topics such as `android`, `apk`, `xapk`, `split-apk`, and `python`.
