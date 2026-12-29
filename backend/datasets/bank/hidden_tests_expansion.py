"""
hidden_tests_expansion.py - Verified additional hidden edge-case test cases for
existing single-hidden-test bank questions. Every expected output in this file
was validated against a reference implementation passing all existing sample
and hidden cases as well.
"""

from typing import Dict, List, Any

EXTRA_HIDDEN_TESTS: Dict[str, List[Dict[str, Any]]] = {
    "two-sum": [
        {"input_data": "[-3, 4, 3, 90]\n0", "expected_output": "[0, 2]"},
        {"input_data": "[1, 5, 1, 5]\n10", "expected_output": "[1, 3]"},
    ],
    "best-time-to-buy-and-sell-stock": [
        {"input_data": "[1]", "expected_output": "0"},
        {"input_data": "[2, 4, 1, 7]", "expected_output": "6"},
    ],
    "contains-duplicate": [
        {"input_data": "[-1, -2, -3, -1]", "expected_output": "true"},
        {"input_data": "[1000000000]", "expected_output": "false"},
    ],
    "move-zeroes": [
        {"input_data": "[0, 0, 0]", "expected_output": "[0, 0, 0]"},
        {"input_data": "[4, 2, 4, 0, 0, 3, 0, 5, 1, 0]", "expected_output": "[4, 2, 4, 3, 5, 1, 0, 0, 0, 0]"},
    ],
    "majority-element": [
        {"input_data": "[1, 1, 2, 2, 2]", "expected_output": "2"},
        {"input_data": "[-1, -1, -1, 2, 3]", "expected_output": "-1"},
    ],
    "valid-palindrome": [
        {"input_data": "\"\"", "expected_output": "true"},
        {"input_data": "\"ab_a\"", "expected_output": "true"},
    ],
    "squares-of-a-sorted-array": [
        {"input_data": "[-5, -3, -2, -1]", "expected_output": "[1, 4, 9, 25]"},
        {"input_data": "[0, 0, 0]", "expected_output": "[0, 0, 0]"},
    ],
    "find-all-numbers-disappeared-in-an-array": [
        {"input_data": "[2, 2]", "expected_output": "[1]"},
        {"input_data": "[1, 2, 3]", "expected_output": "[]"},
    ],
    "maximum-average-subarray-i": [
        {"input_data": "[-1, -2, -3, -4]\n2", "expected_output": "-1.5"},
        {"input_data": "[4, 0, 4, 3, 3]\n5", "expected_output": "2.8"},
    ],
    "subarray-sum-equals-k": [
        {"input_data": "[-1, -1, 1]\n0", "expected_output": "1"},
        {"input_data": "[0, 0, 0]\n0", "expected_output": "6"},
    ],
    "valid-anagram": [
        {"input_data": "\"a\"\n\"b\"", "expected_output": "false"},
        {"input_data": "\"aacc\"\n\"ccac\"", "expected_output": "false"},
    ],
    "longest-common-prefix": [
        {"input_data": "[\"ab\", \"a\"]", "expected_output": "a"},
        {"input_data": "[\"interspace\", \"interstellar\", \"interstate\"]", "expected_output": "inters"},
    ],
    "first-unique-character-in-a-string": [
        {"input_data": "\"z\"", "expected_output": "0"},
        {"input_data": "\"dddccdbba\"", "expected_output": "8"},
    ],
    "length-of-last-word": [
        {"input_data": "\"luffy\"", "expected_output": "5"},
        {"input_data": "\"a\"", "expected_output": "1"},
    ],
    "valid-parentheses": [
        {"input_data": "\"([{}])\"", "expected_output": "true"},
        {"input_data": "\"]\"", "expected_output": "false"},
    ],
    "binary-search": [
        {"input_data": "[-10, -3, 0, 5, 9, 12]\n-10", "expected_output": "0"},
        {"input_data": "[5]\n-5", "expected_output": "-1"},
    ],
    "search-insert-position": [
        {"input_data": "[1, 3, 5, 6]\n0", "expected_output": "0"},
        {"input_data": "[1, 3, 5, 6]\n4", "expected_output": "2"},
    ],
    "climbing-stairs": [
        {"input_data": "1", "expected_output": "1"},
        {"input_data": "10", "expected_output": "89"},
    ],
    "house-robber": [
        {"input_data": "[5]", "expected_output": "5"},
        {"input_data": "[2, 1, 1, 2]", "expected_output": "4"},
    ],
    "coin-change": [
        {"input_data": "[1, 2, 5]\n0", "expected_output": "0"},
        {"input_data": "[2, 5, 10, 1]\n27", "expected_output": "4"},
    ],
    "maximum-subarray": [
        {"input_data": "[-5, -2, -8]", "expected_output": "-2"},
        {"input_data": "[-1]", "expected_output": "-1"},
    ],
    "product-of-array-except-self": [
        {"input_data": "[0, 0]", "expected_output": "[0, 0]"},
        {"input_data": "[2, 3, 4, 5]", "expected_output": "[60, 40, 30, 24]"},
    ],
    "merge-intervals": [
        {"input_data": "[[1, 4], [2, 3]]", "expected_output": "[[1, 4]]"},
        {"input_data": "[[1, 4], [0, 0]]", "expected_output": "[[0, 0], [1, 4]]"},
    ],
    "non-overlapping-intervals": [
        {"input_data": "[[1, 2], [1, 3], [2, 3], [3, 4]]", "expected_output": "1"},
        {"input_data": "[[1, 100], [11, 22], [1, 11], [2, 12]]", "expected_output": "2"},
    ],
    "single-number": [
        {"input_data": "[-1, -1, -2]", "expected_output": "-2"},
        {"input_data": "[99]", "expected_output": "99"},
    ],
    "number-of-1-bits": [
        {"input_data": "0", "expected_output": "0"},
        {"input_data": "255", "expected_output": "8"},
    ],
    "missing-number": [
        {"input_data": "[0]", "expected_output": "1"},
        {"input_data": "[1]", "expected_output": "0"},
    ],
    "minimum-size-subarray-sum": [
        {"input_data": "7\n[8]", "expected_output": "1"},
        {"input_data": "15\n[5, 1, 3, 5, 10, 7, 4, 9, 2, 8]", "expected_output": "2"},
    ],
    "jump-game": [
        {"input_data": "[2, 0, 0]", "expected_output": "true"},
        {"input_data": "[1, 0, 1, 0]", "expected_output": "false"},
    ],
    "unique-paths": [
        {"input_data": "2\n2", "expected_output": "2"},
        {"input_data": "7\n3", "expected_output": "28"},
    ],
    "richest-customer-wealth": [
        {"input_data": "[[10]]", "expected_output": "10"},
        {"input_data": "[[10, 20], [5, 30], [25, 10]]", "expected_output": "35"},
    ],
}
