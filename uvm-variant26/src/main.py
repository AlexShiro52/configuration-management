"""Ассемблер и интерпретатор учебной виртуальной машины варианта 26."""

import argparse
from pathlib import Path
from xml.etree import ElementTree as xml

import yaml


PUSH, READ, WRITE, OR = 160, 69, 166, 82
CODES = {"push": PUSH, "read": READ, "write": WRITE, "or": OR}
WIDTHS = {PUSH: (22,), READ: (6,), WRITE: (), OR: (6, 6)}
OPCODE_BITS = 8
WORD_BYTES = 5
MIN_OPERAND = 0
MIN_ADDRESS = 0


def instruction(row):
    """Проверить строку YAML и вернуть кортеж полей (A, B, C)."""
    if not isinstance(row, list) or not row:
        raise ValueError("ожидается непустой список команды")
    name, *args = row
    if not isinstance(name, str) or name not in CODES:
        raise ValueError(f"неизвестная команда {name!r}")
    code = CODES[name]
    widths = WIDTHS[code]
    if len(args) != len(widths):
        raise ValueError(f"{name} требует операндов: {len(widths)}")
    for value, width in zip(args, widths):
        upper_bound = 1 << width
        if type(value) is not int or not MIN_OPERAND <= value < upper_bound:
            raise ValueError(f"операнд {name} должен быть целым "
                             f"{MIN_OPERAND}..{upper_bound - 1}")
    return (code, *args)


def parse(source):
    """Разобрать YAML-программу и указать номер ошибочной команды."""
    rows = yaml.safe_load(source)
    if not isinstance(rows, list):
        raise ValueError("программа должна быть списком команд YAML")
    program = []
    for number, row in enumerate(rows, 1):
        try:
            program.append(instruction(row))
        except ValueError as error:
            raise ValueError(f"команда {number}: {error}") from error
    return program


def fields(command):
    """Показать поля команды в обозначениях спецификации."""
    return ", ".join(f"{key}={value}" for key, value in zip("ABC", command))


def encode(command):
    """Упаковать поля команды в пять байт, начиная с младшего."""
    code, *args = command
    word = code
    shift = OPCODE_BITS
    for value, width in zip(args, WIDTHS[code]):
        word |= value << shift
        shift += width
    return word.to_bytes(WORD_BYTES, "little")


def assemble(args):
    """Прочитать и проверить программу ассемблера."""
    program = parse(args.source.read_text(encoding="utf-8"))
    binary = bytearray()
    for command in program:
        packet = encode(command)
        binary.extend(packet)
        if args.fields:
            print(fields(command))
        if args.test:
            print(", ".join(f"0x{byte:02X}" for byte in packet))
    args.output.write_bytes(binary)
    print(f"Размер файла: {len(binary)} байт")


def decode(packet):
    """Распаковать одну команду и проверить зарезервированные биты."""
    if len(packet) != WORD_BYTES:
        raise ValueError("неполная команда")
    code = packet[0]
    if code not in WIDTHS:
        raise ValueError(f"неизвестный код {code}")
    rest = int.from_bytes(packet, "little") >> OPCODE_BITS
    args = []
    for width in WIDTHS[code]:
        args.append(rest & ((1 << width) - 1))
        rest >>= width
    if rest:
        raise ValueError("ненулевые зарезервированные биты")
    return (code, *args)


def execute(binary):
    """Выполнить двоичную программу и вернуть память данных."""
    stack = []
    memory = {}
    for offset in range(0, len(binary), WORD_BYTES):
        try:
            code, *args = decode(binary[offset:offset + WORD_BYTES])
            if code == PUSH:
                stack.append(args[0])
            elif code == READ:
                stack.append(memory.get(stack.pop() + args[0], 0))
            elif code == WRITE:
                value = stack.pop()
                memory[stack.pop()] = value
            elif code == OR:
                dest_offset, src_offset = args
                first = memory.get(stack.pop() + src_offset, 0)
                second = stack.pop()
                memory[stack.pop() + dest_offset] = first | second
        except IndexError as error:
            raise ValueError(f"байт {offset}: пустой стек") from error
    return memory


def interpret(args):
    """Выполнить файл и записать выбранный диапазон памяти в XML."""
    start, end = args.addresses
    if not MIN_ADDRESS <= start <= end:
        raise ValueError("нужен диапазон 0 <= начало <= конец")
    memory = execute(args.source.read_bytes())
    root = xml.Element("memory", start=str(start), end=str(end))
    for address in range(start, end + 1):
        cell = xml.SubElement(root, "cell", address=str(address))
        cell.text = str(memory.get(address, 0))
    xml.indent(root)
    xml.ElementTree(root).write(args.output, encoding="utf-8",
                                xml_declaration=True)


def main():
    """Разобрать аргументы командной строки и запустить выбранный режим."""
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    asm = modes.add_parser("asm", help="собрать YAML-программу")
    asm.add_argument("source", type=Path, help="исходный файл YAML")
    asm.add_argument("output", type=Path, help="выходной двоичный файл")
    asm.add_argument("--test", action="store_true", help="показать команды")
    asm.add_argument("--fields", action="store_true", help="показать поля")
    asm.set_defaults(action=assemble)
    run = modes.add_parser("run", help="выполнить двоичную программу")
    run.add_argument("source", type=Path, help="входной двоичный файл")
    run.add_argument("output", type=Path, help="выходной дамп XML")
    run.add_argument("--range", dest="addresses", nargs=2, type=int,
                     required=True, metavar=("START", "END"))
    run.set_defaults(action=interpret)
    args = cli.parse_args()
    try:
        if args.output.exists() and args.output.samefile(args.source):
            raise ValueError("выберите разные входной и выходной файлы")
        args.action(args)
    except (OSError, ValueError, yaml.YAMLError) as error:
        cli.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()
