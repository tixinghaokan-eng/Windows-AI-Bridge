import unittest
from unittest.mock import Mock
from contextlib import redirect_stdout
import io
from bridge import validate, pixels, play


def plan(*steps):
    return {"target": "test.exe", "steps": list(steps)}


class Tests(unittest.TestCase):
    def setUp(self):
        self.d = Mock()
        self.d.focus.return_value = (1, 45, "Test.exe")
        self.d.stopped.return_value = False
        self.d.rect.return_value = (0, 0, 1000, 1000)
        self.d.cursor.return_value = (100, 200)
        self.d.owns_cursor.return_value = True
        self.click = {"op": "click", "x": 100, "y": 200}

    def run_steps(self, *steps):
        with redirect_stdout(io.StringIO()):
            return play(plan(*steps), self.d, lambda _: None)

    def test_edges(self):
        self.assertEqual(pixels(999, 0, (-1920, 123, 1920, 500)), (-1, 123))
        self.assertEqual(pixels(0, 999, (0, 0, 400, 300)), (0, 299))

    def test_denied(self):
        for step in ({"op": "shell"}, {"op": "key","key": "enter"},
                     dict(self.click, y=True), dict(self.click, x=1000), dict(self.click, extra=0)):
            with self.assertRaises(ValueError):
                validate(plan(step))
        for data in (plan(), plan(*([self.click]*31)), plan(*([{"op":"wait","ms":3000}]*6))):
            with self.assertRaises(ValueError):
                validate(data)

    def test_sequence(self):
        self.assertEqual(self.run_steps(self.click, {"op":"key","key":"down"}, {"op":"scroll","ticks":-1}), 3)
        self.d.click.assert_called_once()
        self.d.key.assert_called_once_with(40)
        self.d.scroll.assert_called_once_with(-1)

    def test_switch(self):
        self.d.focus.side_effect = [(1,45,"test.exe")]*3+[(2,45,"test.exe")]
        with self.assertRaises(RuntimeError):
            self.run_steps(self.click)
        self.d.click.assert_not_called()

    def test_escape(self):
        self.d.stopped.return_value = True
        with self.assertRaises(RuntimeError):
            self.run_steps(self.click)
        self.d.move.assert_not_called()

    def test_overlay(self):
        self.d.owns_cursor.return_value = False
        with self.assertRaises(RuntimeError):
            self.run_steps(self.click)
        self.d.click.assert_not_called()

    def test_moved(self):
        self.d.cursor.return_value = (101, 200)
        with self.assertRaises(RuntimeError):
            self.run_steps(self.click)
        self.d.click.assert_not_called()
