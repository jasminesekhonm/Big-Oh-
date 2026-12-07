from bigoh.compose.code_display import compact_signatures

LEETCODE = """class Solution:
    def twoSum(self, nums: list[int], target: int) -> list[int]:
        seen = {}  # value -> index
        return []
"""


def test_compacts_a_leetcode_signature_and_keeps_line_numbers() -> None:
    out = compact_signatures(LEETCODE)
    assert out.split("\n")[1] == "    def twoSum(self, nums, target):"
    assert out.count("\n") == LEETCODE.count("\n")
    assert out.split("\n")[2] == LEETCODE.split("\n")[2]


def test_leaves_signatures_it_cannot_safely_rewrite() -> None:
    defaults = "class Solution:\n    def f(self, k: int = 3) -> int:\n        return k\n"
    multiline = (
        "class Solution:\n    def f(\n        self, k: int\n    ) -> int:\n        return k\n"
    )
    comment = "class Solution:\n    def f(self, k: int) -> int:  # note\n        return k\n"
    for code in (defaults, multiline, comment):
        assert compact_signatures(code) == code
