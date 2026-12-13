import unittest

from parsing import (clamp, describe, flatten, format_duration, merge_config, normalize_key, parse_bool, parse_duration, parse_kv, parse_port)


class ParsingTests(unittest.TestCase):
    def test_duration_minutes(self) -> None:
        self.assertEqual(parse_duration("45m"), 45)

    def test_duration_hours_and_minutes(self) -> None:
        self.assertEqual(parse_duration("1h30m"), 90)

    def test_duration_hours_only(self) -> None:
        self.assertEqual(parse_duration("2h"), 120)

    def test_duration_empty_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_duration("")

    def test_duration_missing_number_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_duration("h")

    def test_duration_bad_character_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_duration("1x")

    def test_duration_trailing_number_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_duration("1h30")

    def test_parse_kv_basic(self) -> None:
        self.assertEqual(parse_kv("a = 1\nb = 2"), {"a": "1", "b": "2"})

    def test_parse_kv_skips_comments_and_blank_lines(self) -> None:
        self.assertEqual(parse_kv("# note\n\na = 1"), {"a": "1"})

    def test_parse_kv_custom_separator(self) -> None:
        self.assertEqual(parse_kv("a:1", sep=":"), {"a": "1"})

    def test_parse_kv_missing_separator_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_kv("broken line")

    def test_merge_config_flat(self) -> None:
        self.assertEqual(merge_config({"a": 1}, {"b": 2}), {"a": 1, "b": 2})

    def test_merge_config_overrides(self) -> None:
        self.assertEqual(merge_config({"a": 1}, {"a": 3}), {"a": 3})

    def test_merge_config_nested(self) -> None:
        self.assertEqual(
            merge_config({"db": {"host": "h", "port": 1}}, {"db": {"port": 2}}),
            {"db": {"host": "h", "port": 2}},
        )

    def test_flatten_nested(self) -> None:
        self.assertEqual(flatten({"a": {"b": 1}, "c": 2}), {"a.b": 1, "c": 2})

    def test_flatten_empty_dict_kept(self) -> None:
        self.assertEqual(flatten({"a": {}}), {"a": {}})


    def test_parse_port_low_boundary(self) -> None:
        self.assertEqual(parse_port("1"), 1)

    def test_parse_port_high_boundary(self) -> None:
        self.assertEqual(parse_port("65535"), 65535)

    def test_parse_port_zero_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_port("0")

    def test_parse_port_too_high_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_port("65536")

    def test_clamp_below(self) -> None:
        self.assertEqual(clamp(-5, 0, 10), 0)

    def test_clamp_above(self) -> None:
        self.assertEqual(clamp(50, 0, 10), 10)

    def test_clamp_inside(self) -> None:
        self.assertEqual(clamp(5, 0, 10), 5)

    def test_clamp_equal_bounds(self) -> None:
        self.assertEqual(clamp(5, 3, 3), 3)

    def test_clamp_inverted_bounds_raises(self) -> None:
        with self.assertRaises(ValueError):
            clamp(5, 10, 0)

    def test_parse_bool_true_values(self) -> None:
        for value in ("1", "true", "YES", "on"):
            self.assertTrue(parse_bool(value))

    def test_parse_bool_false_values(self) -> None:
        for value in ("0", "false", "NO", "off"):
            self.assertFalse(parse_bool(value))

    def test_parse_bool_rejects_other(self) -> None:
        with self.assertRaises(ValueError):
            parse_bool("maybe")


    def test_format_duration(self) -> None:
        self.assertEqual(format_duration(90), "1h30m")

    def test_format_duration_under_hour(self) -> None:
        self.assertEqual(format_duration(45), "0h45m")

    def test_normalize_key(self) -> None:
        self.assertEqual(normalize_key("  User Name "), "user_name")

    def test_describe(self) -> None:
        self.assertEqual(describe({"b": 2, "a": 1}), "a=1&b=2")


if __name__ == "__main__":
    unittest.main()
