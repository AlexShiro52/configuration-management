"""Ассемблер и интерпретатор учебной виртуальной машины варианта 26."""

import argparse
from pathlib import Path

import yaml


PUSH, READ, WRITE, OR = 160, 69, 166, 82
CODES = {"push": PUSH, "read": READ, "write": WRITE, "or": OR}
WIDTHS = {PUSH: (22,), READ: (6,), WRITE: (), OR: (6, 6)}
OPCODE_BITS = 8
WORD_BYTES = 5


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
        if type(value) is not int or not 0 <= value < 1 << width:
            raise ValueError(f"операнд {name} должен быть целым 0.."
                             f"{(1 << width) - 1}")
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
    args = cli.parse_args()
    try:
        args.action(args)
    except (OSError, ValueError, yaml.YAMLError) as error:
        cli.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()
