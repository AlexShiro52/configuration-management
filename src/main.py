"""Преобразование учебного конфигурационного языка варианта 26 в XML."""

from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as xml

from lark import Lark, Transformer, UnexpectedInput, v_args
from lark.exceptions import VisitError

PARSER = Lark.open(
    "config.lark", rel_to=__file__, parser="lalr", lexer="basic"
)


class ConfigError(ValueError):
    """Ошибка синтаксиса или вычисления конфигурации."""


def fail(token, message):
    """Сообщить об ошибке с координатами имени во входном файле."""
    raise ConfigError(f"строка {token.line}, столбец {token.column}: {message}")


def container(tag, children):
    """Собрать XML-элемент из значений, пропустив объявления констант."""
    element = xml.Element(tag)
    element.extend(child for child in children if child is not None)
    return element


@v_args(inline=True)
class ToXml(Transformer):
    """Вычислить константы и преобразовать дерево разбора в XML."""

    def __init__(self):
        """Создать новую таблицу констант для одного файла."""
        super().__init__()
        self.constants = {}

    def start(self, *values):
        """Поместить значения верхнего уровня в общий XML-корень."""
        return container("config", values)

    def number(self, token):
        """Перенести исходную запись числа без округления."""
        element = xml.Element("number")
        element.text = str(token)
        return element

    def name(self, token):
        """Сохранить имя и координаты для диагностики."""
        return token

    def array(self, *values):
        """Преобразовать список значений с сохранением их порядка."""
        return container("list", values)

    def pair(self, name, value):
        """Вернуть пару из имени поля и соответствующего значения."""
        return name, value

    def dictionary(self, *pairs):
        """Создать XML-словарь и проверить уникальность ключей."""
        element = xml.Element("dict")
        keys = set()
        for name, value in filter(None, pairs):
            if name in keys:
                fail(name, f"повтор ключа {name}")
            keys.add(name)
            xml.SubElement(element, "entry", name=name).append(value)
        return element

    def definition(self, name, value):
        """Сохранить значение константы, не добавляя её объявление в XML."""
        if name in self.constants:
            fail(name, f"константа {name} уже объявлена")
        self.constants[name] = value

    def reference(self, name):
        """Подставить независимую копию значения объявленной константы."""
        if name not in self.constants:
            fail(name, f"константа {name} не объявлена")
        return deepcopy(self.constants[name])


def syntax_error(error, text):
    """Указать строку, столбец и фрагмент с синтаксической ошибкой."""
    token = getattr(error, "token", None)
    if getattr(token, "type", None) == "$END":
        line = text.count("\n") + 1
        column = len(text.rsplit("\n", 1)[-1]) + 1
        return ConfigError(f"строка {line}, столбец {column}: конец файла")
    location = f"строка {error.line}, столбец {error.column}"
    return ConfigError(f"{location}: неверный синтаксис\n"
                       f"{error.get_context(text).rstrip()}")


def translate(text):
    """Разобрать входной текст и вернуть XML в кодировке UTF-8."""
    try:
        root = ToXml().transform(PARSER.parse(text))
        xml.indent(root, space="  ")
        return xml.tostring(root, encoding="utf-8", xml_declaration=True)
    except UnexpectedInput as error:
        raise syntax_error(error, text) from error
    except VisitError as error:
        if isinstance(error.orig_exc, (ConfigError, RecursionError)):
            raise error.orig_exc from error
        raise


def main():
    """Преобразовать входной файл по аргументам командной строки."""
    parser = ArgumentParser(description="Конфигурационный язык → XML")
    parser.add_argument("-i", "--input", type=Path, required=True,
                        help="входной файл в UTF-8")
    parser.add_argument("-o", "--output", type=Path, required=True,
                        help="выходной XML-файл")
    args = parser.parse_args()
    try:
        data = translate(args.input.read_text(encoding="utf-8"))
        if args.output.exists() and args.input.samefile(args.output):
            raise ConfigError("входной и выходной файлы должны различаться")
        args.output.write_bytes(data + b"\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Ошибка: {error}\n")
    except RecursionError:
        parser.exit(1, "Ошибка: слишком большая глубина вложенности\n")


if __name__ == "__main__":
    main()
