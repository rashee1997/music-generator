"""The shared preset-schema helpers every engine's validator uses (scripts/preset_schema.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import preset_schema as ps


class NumTests(unittest.TestCase):
    def test_numbers(self):
        for v in (0, 1.5, -3, 1e9):
            self.assertTrue(ps.num(v), v)
        for v in (True, False, '1', None, [1], float('nan'), float('inf')):
            self.assertFalse(ps.num(v), v)


class UnknownTests(unittest.TestCase):
    def test_error_policy(self):
        out = ps.unknown('voice', {'a': 1, 'x': 2}, {'a', 'b'}, [])
        self.assertEqual(out, ['voice: unknown key "x" (known: a, b)'])

    def test_warn_policy_says_ignored(self):
        out = ps.unknown('voice', {'x': 2}, {'a'}, [], policy='warn')
        self.assertEqual(out, ['voice: unknown key "x" (known: a) (ignored)'])

    def test_ignore_policy_says_nothing(self):
        self.assertEqual(ps.unknown('space', {'x': 2}, {'a'}, [], policy='ignore'), [])

    def test_known_keys_pass(self):
        self.assertEqual(ps.unknown('w', {'a': 1}, {'a'}, []), [])


class CheckValueTests(unittest.TestCase):
    def test_in_range(self):
        out = []
        self.assertTrue(ps.check_value('world.g', 9.81, 0.01, 50.0, 'm/s2', out))
        self.assertEqual(out, [])

    def test_out_of_range_message(self):
        out = []
        self.assertFalse(ps.check_value('world.g', 99, 0.01, 50.0, 'm/s2', out))
        self.assertEqual(out, ['world.g=99: outside 0.01 to 50 (m/s2)'])

    def test_not_a_number(self):
        out = []
        self.assertFalse(ps.check_value('world.g', 'x', 0.0, 1.0, None, out))
        self.assertEqual(out, ["world.g: needs a number, got 'x'"])


class FieldsTests(unittest.TestCase):
    def test_register_and_read(self):
        rows = [dict(path='modes.q', type='number', range=[1, 1000], default=30, unit='-', doc='quality')]
        ps.register_fields('unittest_kind', rows)
        self.assertEqual(ps.fields('unittest_kind'), rows)
        self.assertEqual(ps.fields('nothing_declared_this'), [])


if __name__ == '__main__':
    unittest.main()
