"""Проверки грамматики варианта 26, XML и интерфейса командной строки."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as xml

from src.main import ConfigError, translate

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "src" / "main.py"
ERROR = 1
USAGE_ERROR = 2


def parse(text):
    """Проверить, что транслятор возвращает корректный XML."""
    return xml.fromstring(translate(text))


def run_cli(*args):
    """Вызвать программу отдельным процессом."""
    return subprocess.run(
        [sys.executable, str(CLI), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )


class LanguageTests(unittest.TestCase):
    """Проверить все конструкции отдельно и во вложенных сочетаниях."""

    def test_numbers_and_comments(self):
        """Сохранить формы десятичных чисел и пропустить комментарии."""
        root = parse("# (def ignored ?\r\n.25 02.500 # inline\n0.0 # eof")
        self.assertEqual(root.tag, "config")
        self.assertEqual([x.tag for x in root], ["number"] * 3)
        self.assertEqual([x.text for x in root], [".25", "02.500", "0.0"])

    def test_nested_collections(self):
        """Проверить словари в списках и списки внутри словарей и списков."""
        root = parse("""
        begin
          _Mix9 := (list
            (list 1.0 .2)
            begin Inner2 := begin leaf := .3; end; end
          );
        end
        """)
        outer = root.find("./dict/entry[@name='_Mix9']/list")
        self.assertEqual(outer.findtext("./list/number"), "1.0")
        self.assertEqual([x.text for x in outer[0]], ["1.0", ".2"])
        path = "./dict/entry[@name='Inner2']/dict/entry[@name='leaf']/number"
        self.assertEqual(outer.findtext(path), ".3")

    def test_empty_collections(self):
        """Сохранить пустые массив и словарь как XML-элементы."""
        root = parse("(list) begin end")
        self.assertEqual([(x.tag, len(x)) for x in root],
                         [("list", 0), ("dict", 0)])

    def test_constants(self):
        """Подставить число, массив и словарь в разных позициях."""
        root = parse("""
        (def _n .5)
        (def L (list [_n] 2.0))
        (def D begin x := [L]; end)
        [D] (list [L] [D] [_n])
        """)
        self.assertEqual([x.tag for x in root], ["dict", "list"])
        self.assertEqual(root.findtext("./dict/entry/list/number"), ".5")
        self.assertEqual(root.findtext("./list/dict/entry/list/number"), ".5")
        self.assertEqual(root.findtext("./list/number"), ".5")
        self.assertEqual([x.text for x in root[1][0]], [".5", "2.0"])

    def test_nested_definitions(self):
        """Обрабатывать объявления внутри контейнеров в порядке записи."""
        root = parse("""
        (list (def list .1) [list])
        begin (def end [list]) end := [end]; end
        [end]
        """)
        self.assertEqual(root.findtext("./list/number"), ".1")
        self.assertEqual(root.findtext("./dict/entry[@name='end']/number"),
                         ".1")
        self.assertEqual(root.findtext("./number"), ".1")

    def test_semantic_errors(self):
        """Не допустить неизвестных констант, переобъявлений и дублей."""
        cases = [
            ("[missing]", "не объявлена"),
            ("[x] (def x .2)", "не объявлена"),
            ("(def x [x])", "не объявлена"),
            ("(def x .1) (def x .2)", "уже объявлена"),
            ("begin x := .1; x := .2; end", "повтор ключа"),
        ]
        for source, message in cases:
            with self.subTest(source=source):
                with self.assertRaisesRegex(ConfigError, message):
                    translate(source)
        translate("(def x .1)")
        with self.assertRaisesRegex(ConfigError, "не объявлена"):
            translate("[x]")

    def test_invalid_syntax(self):
        """Отклонить ошибки чисел, имён, разделителей и скобок."""
        cases = [
            "1", "3.", "-.5", ".2e3", ".1.2", ".1abc",
            "(list .2, .3)", "(list 1.2", "(listx .2)",
            "begin 2a := .1; end", "begin a-b := .1; end",
            "begin я := .1; end", "begin x = .1; end",
            "begin x := .1 end", "begin x := .1;",
            "(def x)", "[x", "[x y]", '"text"', "end",
        ]
        for source in cases:
            with self.subTest(source=source):
                with self.assertRaisesRegex(ConfigError, "строка .*столбец"):
                    translate(source)

    def test_error_coordinates(self):
        """Сообщить положение неожиданного символа и конца файла."""
        for source, where in [("# comment\n@", "2, столбец 1"),
                              ("(list\n  .2\n", "3, столбец 1")]:
            with self.subTest(source=source):
                with self.assertRaisesRegex(ConfigError, where):
                    translate(source)


class CliTests(unittest.TestCase):
    """Проверить чтение и запись именно через командную строку."""

    def test_examples(self):
        """Получить ожидаемый XML для двух разных областей."""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "result.xml"
            for name in ("greenhouse", "audio"):
                with self.subTest(name=name):
                    stem = ROOT / "examples" / name
                    result = run_cli("-i", stem.with_suffix(".cfg"), "-o", out)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(out.read_bytes(),
                                     stem.with_suffix(".xml").read_bytes())

    def test_errors_preserve_output(self):
        """При ошибке входа оставить существующий выходной файл."""
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "bad.cfg"
            out = Path(tmp) / "result.xml"
            source.write_text("begin key := 2.0 end", encoding="utf-8")
            out.write_bytes(b"old")
            result = run_cli("--input", source, "--output", out)
            self.assertEqual(result.returncode, ERROR)
            self.assertIn("строка 1", result.stderr)
            self.assertEqual(out.read_bytes(), b"old")

    def test_missing_file_and_parameters(self):
        """Обработать отсутствующий файл и обязательные параметры."""
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "missing.cfg"
            out = Path(tmp) / "result.xml"
            result = run_cli("-i", source, "-o", out)
            self.assertEqual(result.returncode, ERROR)
            self.assertIn("Ошибка", result.stderr)
            self.assertFalse(out.exists())
        self.assertEqual(run_cli().returncode, USAGE_ERROR)

    def test_same_file(self):
        """Защитить вход от перезаписи при совпадении путей."""
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input.cfg"
            source.write_text(".25", encoding="utf-8")
            self.assertEqual(run_cli("-i", source, "-o", source).returncode,
                             ERROR)
            self.assertEqual(source.read_text(encoding="utf-8"), ".25")
