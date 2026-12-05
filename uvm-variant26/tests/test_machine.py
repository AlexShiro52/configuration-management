"""Проверка формата команд, машинного кода и исполнения программ."""

import unittest
from pathlib import Path

from src import main as vm


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SPEC = [(160, 670), (69, 34), (166,), (82, 9, 15)]


class MachineTests(unittest.TestCase):
    """Проверки по контрольным данным варианта 26."""

    def test_spec_fields(self):
        program = vm.parse((EXAMPLES / "spec.yaml").read_text())
        self.assertEqual(program, SPEC)
        self.assertEqual(vm.fields(program[-1]), "A=82, B=9, C=15")

    def test_invalid_operands(self):
        for row in ([], ["jump"], ["push", True], ["push", -1],
                    ["push", 1 << 22], ["read", 64], ["write", 0], ["or", 1]):
            with self.subTest(row=row), self.assertRaises(ValueError):
                vm.instruction(row)

    def test_boundaries(self):
        self.assertEqual(vm.instruction(["push", 4194303]), (160, 4194303))
        self.assertEqual(vm.instruction(["or", 0, 63]), (82, 0, 63))

    def test_control_bytes(self):
        expected = ("a09e020000", "4522000000", "a600000000", "52c9030000")
        self.assertEqual([vm.encode(cmd).hex() for cmd in SPEC],
                         list(expected))

    def test_decoding(self):
        for command in SPEC:
            self.assertEqual(vm.decode(vm.encode(command)), command)

    def test_corrupt_binary(self):
        for packet in ("", "a00000", "ff00000000", "a600000001"):
            with self.subTest(packet=packet), self.assertRaises(ValueError):
                vm.decode(bytes.fromhex(packet))

    def test_empty_stack(self):
        for command in ((vm.READ, 0), (vm.WRITE,)):
            with self.subTest(cmd=command), self.assertRaisesRegex(
                    ValueError, "пустой стек"):
                vm.execute(vm.encode(command))

    def test_copy_array(self):
        source = (EXAMPLES / "copy.yaml").read_text()
        memory = vm.execute(b"".join(map(vm.encode, vm.parse(source))))
        for start in (10, 20):
            self.assertEqual([memory[start + i] for i in range(3)], [4, 8, 15])

    def test_or_offsets_and_stack_order(self):
        source = (EXAMPLES / "bit_or.yaml").read_text()
        memory = vm.execute(b"".join(map(vm.encode, vm.parse(source))))
        self.assertEqual(memory, {25: 10, 39: 15})
