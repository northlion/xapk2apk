import json
import tempfile
import unittest
import zipfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from xapk2apk import (
    XapkError,
    convert_xapk,
    download_apkeditor_jar,
    download_uber_apk_signer_jar,
    get_apkeditor_jar,
    get_uber_apk_signer_jar,
    main,
)


class Xapk2ApkTests(unittest.TestCase):
    def make_xapk(self, root: Path, files: dict[str, bytes]) -> Path:
        xapk = root / "sample.xapk"
        with zipfile.ZipFile(xapk, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        return xapk

    def test_extracts_single_apk(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xapk = self.make_xapk(root, {"base.apk": b"apk bytes"})

            result = convert_xapk(xapk)

            self.assertEqual(result.mode, "single-apk")
            self.assertEqual(result.output.read_bytes(), b"apk bytes")
            self.assertEqual(result.output.name, "sample.apk")

    def test_merges_split_apks_to_standalone_apk(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xapk = self.make_xapk(
                root,
                {
                    "manifest.json": json.dumps({"package_name": "com.example.app"}).encode(),
                    "base.apk": b"base",
                    "config.arm64_v8a.apk": b"config",
                    "Android/obb/com.example.app/main.1.com.example.app.obb": b"obb",
                },
            )
            output = root / "merged.apk"

            def fake_merge(**kwargs):
                kwargs["output_apk"].write_bytes(b"merged apk")

            with (
                patch("xapk2apk.find_apkeditor_jar", return_value=root / "APKEditor.jar"),
                patch("xapk2apk.find_uber_apk_signer_jar", return_value=root / "uber-apk-signer.jar"),
                patch("xapk2apk.run_apkeditor_merge", side_effect=fake_merge),
                patch("xapk2apk.run_uber_apk_signer") as sign,
            ):
                result = convert_xapk(xapk, output)

            self.assertEqual(result.mode, "merged-apk")
            self.assertEqual(output.read_bytes(), b"merged apk")
            self.assertIn("OBB files", result.warnings[0])
            sign.assert_called_once()

    def test_can_extract_split_apks_without_merging(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xapk = self.make_xapk(
                root,
                {
                    "manifest.json": json.dumps({"package_name": "com.example.app"}).encode(),
                    "base.apk": b"base",
                    "config.arm64_v8a.apk": b"config",
                    "Android/obb/com.example.app/main.1.com.example.app.obb": b"obb",
                },
            )

            result = convert_xapk(xapk, merge_splits=False)

            self.assertEqual(result.mode, "split-apk")
            self.assertTrue((result.output / "apks" / "base.apk").is_file())
            self.assertTrue((result.output / "apks" / "config.arm64_v8a.apk").is_file())
            self.assertTrue((result.output / "obb" / "main.1.com.example.app.obb").is_file())
            self.assertTrue((result.output / "install.ps1").is_file())
            self.assertTrue((result.output / "push-obb.ps1").is_file())

    def test_split_apks_require_apkeditor_for_standalone_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xapk = self.make_xapk(root, {"base.apk": b"base", "config.xxhdpi.apk": b"config"})

            with patch("xapk2apk.find_apkeditor_jar", return_value=None):
                with self.assertRaisesRegex(XapkError, "APKEditor"):
                    convert_xapk(xapk, auto_download_apkeditor=False)

    def test_downloads_apkeditor_when_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            jar = Path(temp) / "tools" / "APKEditor.jar"

            with (
                patch("xapk2apk.find_apkeditor_jar", return_value=None),
                patch("xapk2apk.download_apkeditor_jar", return_value=jar) as download,
            ):
                result = get_apkeditor_jar(None, auto_download=True)

            self.assertEqual(result, jar)
            download.assert_called_once()

    def test_existing_apkeditor_skips_download_check(self):
        with tempfile.TemporaryDirectory() as temp:
            jar = Path(temp) / "tools" / "APKEditor.jar"

            with (
                patch("xapk2apk.find_apkeditor_jar", return_value=jar),
                patch("xapk2apk.download_apkeditor_jar") as download,
            ):
                result = get_apkeditor_jar(None, auto_download=True)

            self.assertEqual(result, jar)
            download.assert_not_called()

    def test_downloads_signer_when_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            jar = Path(temp) / "tools" / "uber-apk-signer.jar"

            with (
                patch("xapk2apk.find_uber_apk_signer_jar", return_value=None),
                patch("xapk2apk.download_uber_apk_signer_jar", return_value=jar) as download,
            ):
                result = get_uber_apk_signer_jar(None, auto_download=True)

            self.assertEqual(result, jar)
            download.assert_called_once()

    def test_existing_signer_skips_download_check(self):
        with tempfile.TemporaryDirectory() as temp:
            jar = Path(temp) / "tools" / "uber-apk-signer.jar"

            with (
                patch("xapk2apk.find_uber_apk_signer_jar", return_value=jar),
                patch("xapk2apk.download_uber_apk_signer_jar") as download,
            ):
                result = get_uber_apk_signer_jar(None, auto_download=True)

            self.assertEqual(result, jar)
            download.assert_not_called()

    def test_downloaded_apkeditor_uses_canonical_name(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            class Response:
                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, traceback):
                    return False

                def read(self, *_args):
                    return json.dumps(
                        {
                            "assets": [
                                {
                                    "name": "APKEditor-1.4.3.jar",
                                    "browser_download_url": "https://example.test/APKEditor-1.4.3.jar",
                                }
                            ]
                        }
                    ).encode()

            class BinaryResponse(Response):
                consumed = False

                def read(self, *_args):
                    if self.consumed:
                        return b""
                    self.consumed = True
                    return b"jar bytes"

            with patch("xapk2apk.urllib.request.urlopen", side_effect=[Response(), BinaryResponse()]):
                result = download_apkeditor_jar(root)

            self.assertEqual(result.name, "APKEditor.jar")
            self.assertEqual(result.read_bytes(), b"jar bytes")

    def test_downloaded_signer_uses_canonical_name(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            class Response:
                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, traceback):
                    return False

                def read(self, *_args):
                    return json.dumps(
                        {
                            "assets": [
                                {
                                    "name": "uber-apk-signer-1.3.0.jar",
                                    "browser_download_url": "https://example.test/uber-apk-signer-1.3.0.jar",
                                }
                            ]
                        }
                    ).encode()

            class BinaryResponse(Response):
                consumed = False

                def read(self, *_args):
                    if self.consumed:
                        return b""
                    self.consumed = True
                    return b"signer bytes"

            with patch("xapk2apk.urllib.request.urlopen", side_effect=[Response(), BinaryResponse()]):
                result = download_uber_apk_signer_jar(root)

            self.assertEqual(result.name, "uber-apk-signer.jar")
            self.assertEqual(result.read_bytes(), b"signer bytes")

    def test_rejects_archives_without_apks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xapk = self.make_xapk(root, {"manifest.json": b"{}"})

            with self.assertRaises(XapkError):
                convert_xapk(xapk)

    def test_progress_callback_receives_messages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xapk = self.make_xapk(root, {"base.apk": b"apk bytes"})
            messages: list[str] = []

            result = convert_xapk(xapk, progress=messages.append)

            self.assertEqual(result.mode, "single-apk")
            self.assertTrue(any("Input XAPK" in message for message in messages))
            self.assertTrue(any("Done" in message for message in messages))

    def test_json_mode_does_not_print_progress_to_stderr(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xapk = self.make_xapk(root, {"base.apk": b"apk bytes"})
            stdout = StringIO()
            stderr = StringIO()

            with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
                exit_code = main([str(xapk), "--json"])

            self.assertEqual(exit_code, 0)
            self.assertEqual(stderr.getvalue(), "")
            self.assertEqual(json.loads(stdout.getvalue())["mode"], "single-apk")

    def test_quiet_mode_suppresses_progress(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xapk = self.make_xapk(root, {"base.apk": b"apk bytes"})
            stderr = StringIO()
            stdout = StringIO()

            with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
                exit_code = main([str(xapk), "--quiet"])

            self.assertEqual(exit_code, 0)
            self.assertEqual(stderr.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
