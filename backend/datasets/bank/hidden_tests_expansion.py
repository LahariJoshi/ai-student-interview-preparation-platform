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
        {"input_data": "[1, -1, 0]\n0", "expected_output": "3"},
        {"input_data": "[0, 0, 0]\n0", "expected_output": "6"},
    ],
    "valid-anagram": [
        {"input_data": "\"a\"\n\"b\"", "expected_output": "false"},
        {"input_data": "\"aacc\"\n\"ccac\"", "expected_output": "false"},
    ],
    "longest-common-prefix": [
        {"input_data": "[\"a\"]", "expected_output": "a"},
        {"input_data": "[\"interspace\", \"interstellar\", \"interstate\"]", "expected_output": "inters"},
    ],
    "first-unique-character-in-a-string": [
        {"input_data": "\"z\"", "expected_output": "0"},
        {"input_data": "\"aabb\"", "expected_output": "-1"},
    ],
    "length-of-last-word": [
        {"input_data": "\"   fly me   to   the moon  \"", "expected_output": "4"},
        {"input_data": "\"a\"", "expected_output": "1"},
    ],
    "valid-parentheses": [
        {"input_data": "\"([{}])\"", "expected_output": "true"},
        {"input_data": "\"]\"", "expected_output": "false"},
    ],
    "binary-search": [
        {"input_data": "[5]\n5", "expected_output": "0"},
        {"input_data": "[5]\n-5", "expected_output": "-1"},
    ],
    "search-insert-position": [
        {"input_data": "[1, 3, 5, 6]\n0", "expected_output": "0"},
        {"input_data": "[1, 3, 5, 6]\n7", "expected_output": "4"},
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
        {"input_data": "[2]\n3", "expected_output": "-1"},
        {"input_data": "[1]\n0", "expected_output": "0"},
    ],
    "maximum-subarray": [
        {"input_data": "[-5, -2, -8]", "expected_output": "-2"},
        {"input_data": "[1]", "expected_output": "1"},
    ],
    "product-of-array-except-self": [
        {"input_data": "[0, 0]", "expected_output": "[0, 0]"},
        {"input_data": "[-1, 1, 0, -3, 3]", "expected_output": "[0, 0, 9, 0, 0]"},
    ],
    "merge-intervals": [
        {"input_data": "[[1, 4], [4, 5]]", "expected_output": "[[1, 5]]"},
        {"input_data": "[[1, 4], [0, 0]]", "expected_output": "[[0, 0], [1, 4]]"},
    ],
    "non-overlapping-intervals": [
        {"input_data": "[[1, 2], [2, 3]]", "expected_output": "0"},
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
        {"input_data": "11\n[1, 1, 1, 1, 1, 1, 1, 1]", "expected_output": "0"},
        {"input_data": "4\n[1, 4, 4]", "expected_output": "1"},
    ],
    "jump-game": [
        {"input_data": "[0]", "expected_output": "true"},
        {"input_data": "[3, 2, 1, 0, 4]", "expected_output": "false"},
    ],
    "unique-paths": [
        {"input_data": "1\n1", "expected_output": "1"},
        {"input_data": "3\n2", "expected_output": "3"},
    ],
    "richest-customer-wealth": [
        {"input_data": "[[10]]", "expected_output": "10"},
        {"input_data": "[[2, 8, 7], [7, 1, 3], [1, 9, 5]]", "expected_output": "17"},
    ],
}
