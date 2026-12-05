"""Проверки сборки, выполнения и XML через пользовательский интерфейс."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as xml


ROOT = Path(__file__).resolve().parents[1]
VECTORS = (
    ([65, 34, 20, 8, 20, 34, 65], [64, 32, 16, 8, 4, 2, 1]),
    ([0, 7, 31, 15, 15, 1, 63], [0, 0, 31, 15, 7, 1, 0]),
    ([257, 1023, 1027, 3072, 8191, 131071, 4194303],
     [1, 512, 3, 1024, 4096, 65535, 1]),
)


def cli(*args):
    """Запустить CLI тем же интерпретатором, что и тесты."""
    return subprocess.run([sys.executable, ROOT / "src/main.py", *args],
                          capture_output=True, text=True)


class CliTests(unittest.TestCase):
    """Проверки пользовательских команд и сообщений об ошибках."""

    def test_three_vector_dumps(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "vector.bin"
            dump = Path(folder) / "dump.xml"
            for index, (first, second) in enumerate(VECTORS, 1):
                with self.subTest(example=index):
                    source = ROOT / f"examples/vector{index}.yaml"
                    built = cli("asm", source, binary)
                    self.assertEqual(built.returncode, 0, built.stderr)
                    result = cli("run", binary, dump, "--range", "0", "22")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    root = xml.parse(dump).getroot()
                    self.assertEqual(root.attrib, {"start": "0", "end": "22"})
                    cells = list(root.iter("cell"))
                    self.assertEqual([int(c.get("address")) for c in cells],
                                     list(range(23)))
                    self.assertEqual([int(c.text) for c in cells],
                                     first + [0] * 9 + second)

    def test_spec_output(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "spec.bin"
            result = cli("asm", ROOT / "examples/spec.yaml", binary,
                         "--fields", "--test")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip().splitlines()[-1],
                             "Размер файла: 20 байт")
            self.assertIn("A=82, B=9, C=15", result.stdout)
            self.assertIn("0x52, 0xC9, 0x03, 0x00, 0x00", result.stdout)
            self.assertEqual(binary.stat().st_size, 20)

    def test_failed_execution_preserves_dump(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "bad.bin"
            dump = Path(folder) / "dump.xml"
            binary.write_bytes(bytes.fromhex("a600000000"))
            dump.write_text("старый дамп")
            for bounds in (("4", "3"), ("0", "1")):
                result = cli("run", binary, dump, "--range", *bounds)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Ошибка", result.stderr)
                self.assertEqual(dump.read_text(), "старый дамп")

    def test_bad_source(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "bad.yaml"
            binary = Path(folder) / "out.bin"
            for invalid in ("- [", "- [push, 4194304]", "command: push"):
                source.write_text(invalid)
                result = cli("asm", source, binary)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Ошибка", result.stderr)
                self.assertFalse(binary.exists())
