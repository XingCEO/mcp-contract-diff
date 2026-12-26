"""Contract regressions for JSON Schema instance equality."""

import itertools
import json
import subprocess
import sys
import unittest

from mcp_contract_diff import analyze


def diff(before, after, *, output=False):
    key = "outputSchema" if output else "inputSchema"

    def catalog(schema):
        return {"tools": [{"name": "lookup", key: schema}]}

    return analyze({"before": catalog(before), "after": catalog(after)})


class JsonEqualityTests(unittest.TestCase):
    def test_boolean_does_not_equal_a_number(self):
        for boolean, number, output in itertools.product((True, False), (0, 1), (True, False)):
            with self.subTest(boolean=boolean, number=number, output=output):
                result = diff({"enum": [boolean]}, {"enum": [number]}, output=output)
                self.assertEqual(result["breaking"], 1)

    def test_nested_change_reports_the_escaped_pointer(self):
        def schema(value):
            return {"properties": {"a/b~c": {"items": {"enum": [{"flag": [value]}]}}}}

        result = diff(schema(False), schema(0))
        self.assertEqual(result["breaking"], 1)
        self.assertEqual(result["findings"][0]["path"],
                         "/inputSchema/properties/a~1b~0c/items/enum")

    def test_equal_numbers_in_reordered_sets_are_compatible(self):
        old = {"enum": [1, None, {"a": [-0.0], "b": True}]}
        new = {"enum": [{"b": True, "a": [0]}, None, 1.0]}
        for output in (True, False):
            self.assertEqual(diff(old, new, output=output)["findings"], [])

    def test_array_element_order_and_object_keys_matter(self):
        for left, right in (([1, 2], [2, 1]), ({"x": 1}, {"y": 1}), ({}, [])):
            with self.subTest(left=left):
                self.assertEqual(diff({"enum": [left]}, {"enum": [right]})["breaking"], 1)

    def test_opposite_directions_for_introducing_boolean_alternative(self):
        old = {"enum": [0]}
        new = {"enum": [False, 0.0]}
        self.assertEqual(diff(old, new)["breaking"], 0)
        self.assertEqual(diff(old, new, output=True)["breaking"], 1)
        self.assertEqual(diff(new, old)["breaking"], 1)
        self.assertEqual(diff(new, old, output=True)["breaking"], 0)

    def test_unknown_constraints_detect_null_and_typed_changes(self):
        for old, new in (({}, {"const": None}), ({"const": True}, {"const": 1})):
            result = diff(old, new)
            self.assertEqual(result["breaking"], 0)
            self.assertEqual([(f["path"], f["severity"]) for f in result["findings"]],
                             [("/inputSchema/const", "review")])

    def test_malformed_enum_is_an_input_error(self):
        for bad in ("red", {"x": 1}, None):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "enum"):
                diff({}, {"enum": bad})

    def test_stdin_distinguishes_booleans(self):
        def catalog(value):
            return {"tools": [{"name": "read", "outputSchema": {"enum": [value]}}]}

        process = subprocess.run(
            [sys.executable, "-m", "mcp_contract_diff", "-"],
            input=json.dumps({"before": catalog(1), "after": catalog(True)}),
            text=True, capture_output=True,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)["breaking"], 1)
