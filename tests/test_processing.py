from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import ProcessingOptions, process_batch, process_image


class ImageProcessingTests(unittest.TestCase):
    def test_center_crop_outputs_exact_default_size(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "wide.png"
            output = root / "wide.webp"
            Image.new("RGB", (1600, 800), (20, 120, 220)).save(source)

            process_image(source, output, ProcessingOptions())

            with Image.open(output) as result:
                self.assertEqual(result.size, (800, 800))
                self.assertEqual(result.format, "WEBP")

    def test_custom_size_and_png_export_preserves_alpha(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "transparent.png"
            output = root / "transparent_out.png"
            Image.new("RGBA", (600, 1200), (255, 0, 0, 128)).save(source)

            process_image(source, output, ProcessingOptions(width=320, height=240, output_format="PNG"))

            with Image.open(output) as result:
                self.assertEqual(result.size, (320, 240))
                self.assertEqual(result.mode, "RGBA")
                self.assertLess(result.getchannel("A").getextrema()[0], 255)

    def test_jpg_export_flattens_transparency_to_white(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "transparent.png"
            output = root / "transparent.jpg"
            Image.new("RGBA", (800, 800), (0, 0, 255, 0)).save(source)

            process_image(source, output, ProcessingOptions(output_format="JPG"))

            with Image.open(output) as result:
                self.assertEqual(result.size, (800, 800))
                self.assertEqual(result.mode, "RGB")
                r, g, b = result.getpixel((400, 400))
                self.assertGreaterEqual(r, 245)
                self.assertGreaterEqual(g, 245)
                self.assertGreaterEqual(b, 245)

    def test_batch_keeps_going_after_invalid_file_and_avoids_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            output_dir = root / "out"
            first = root / "same.png"
            second = root / "nested" / "same.png"
            invalid = root / "bad.png"
            second.parent.mkdir()
            Image.new("RGB", (500, 900), (255, 0, 0)).save(first)
            Image.new("RGB", (900, 500), (0, 255, 0)).save(second)
            invalid.write_text("not an image", encoding="utf-8")

            results = process_batch(
                [first, invalid, second],
                output_dir,
                ProcessingOptions(width=100, height=100, output_format="WEBP"),
            )

            successes = [item for item in results if item.success]
            failures = [item for item in results if not item.success]

            self.assertEqual(len(successes), 2)
            self.assertEqual(len(failures), 1)
            self.assertTrue((output_dir / "same.webp").exists())
            self.assertTrue((output_dir / "same_2.webp").exists())
            for item in successes:
                self.assertIsNotNone(item.output_path)
                with Image.open(item.output_path) as result:
                    self.assertEqual(result.size, (100, 100))


if __name__ == "__main__":
    unittest.main()
