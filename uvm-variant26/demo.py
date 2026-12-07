"""Показать пять этапов работы УВМ для варианта 26."""

import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as xml


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"
FIELDS = ["A=160, B=670", "A=69, B=34", "A=166", "A=82, B=9, C=15"]
PACKETS = ["a0 9e 02 00 00", "45 22 00 00 00", "a6 00 00 00 00",
           "52 c9 03 00 00"]
VECTORS = [
    [65, 34, 20, 8, 20, 34, 65],
    [0, 7, 31, 15, 15, 1, 63],
    [257, 1023, 1027, 3072, 8191, 131071, 4194303],
]
WORD_BYTES = 5


def cli(*args):
    """Запустить штатный скрипт УВМ и прочитать его вывод."""
    return subprocess.check_output([ROOT / "run.sh", *args], text=True)


def check(label, actual, expected):
    """Показать результат и остановить демонстрацию при расхождении."""
    print(f"{label}\n  Получено:  {actual}\n  Ожидалось: {expected}")
    if actual != expected:
        raise SystemExit("Значения расходятся. Демонстрация остановлена.")


def memory(folder, name, start, end):
    """Собрать пример, исполнить и прочитать ячейки из его XML-дампа."""
    binary = folder / f"{name}.bin"
    dump = folder / f"{name}.xml"
    cli("asm", EXAMPLES / f"{name}.yaml", binary)
    cli("run", binary, dump, "--range", str(start), str(end))
    return {int(cell.attrib["address"]): int(cell.text)
            for cell in xml.parse(dump).getroot()}


def demo(folder, pause):
    """Показать кодирование, операции с памятью и три векторных примера."""
    def stage(title):
        if pause:
            input(f"Enter → {title}")
        print(f"\n{title}")

    stage("Этап 1. Поля команд")
    source = EXAMPLES / "spec.yaml"
    binary = folder / "spec.bin"
    print(source.read_text().strip())
    lines = cli("asm", source, binary, "--fields").splitlines()
    check("Поля четырёх команд", "\n".join(lines[:-1]), "\n".join(FIELDS))

    stage("Этап 2. Машинный код")
    data = binary.read_bytes()
    check("Размер файла в байтах", len(data), 20)
    packets = [data[i:i + WORD_BYTES].hex(" ")
               for i in range(0, len(data), WORD_BYTES)]
    check("Байты команд", "\n".join(packets), "\n".join(PACKETS))

    stage("Этап 3. Копирование массива")
    cells = memory(folder, "copy", 10, 22)
    check("Исходные ячейки 10–12", [cells[i] for i in range(10, 13)],
          [4, 8, 15])
    check("Копия в ячейках 20–22", [cells[i] for i in range(20, 23)],
          [4, 8, 15])

    stage("Этап 4. Побитовое ИЛИ")
    cells = memory(folder, "bit_or", 25, 39)
    check("Первый операнд в ячейке 25", cells[25], 10)
    check("10 | 5, результат в ячейке 39", cells[39], 15)

    stage("Этап 5. Поэлементное ИЛИ двух векторов длины 7")
    for number, expected in enumerate(VECTORS, 1):
        cells = memory(folder, f"vector{number}", 0, 6)
        check(f"Пример {number}, ячейки 0–6",
              [cells[i] for i in range(len(expected))], expected)
    print("\nВсе пять этапов прошли проверку.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pause", action="store_true",
                        help="ждать Enter перед каждым этапом")
    with TemporaryDirectory() as work:
        demo(Path(work), parser.parse_args().pause)
