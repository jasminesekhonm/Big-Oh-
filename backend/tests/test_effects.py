from bigoh.compose.effects import Lookup, Read, line_effects, resolve_lookup, resolve_read
from bigoh.lesson import Binding

CODE = """class Solution:
    def f(self, nums, target):
        seen = {}
        for i in range(len(nums)):
            if target - nums[i] in seen:
                return [seen[target - nums[i]], i]
            if nums[i] not in seen:
                seen[nums[i]] = i
            nums[i + 1] = nums[i - 1] + nums[0]
"""
BINDINGS = [
    Binding(var="nums", view="array"),
    Binding(var="i", view="pointer", of="nums"),
    Binding(var="target", view="scalar"),
    Binding(var="seen", view="hashmap"),
]


def test_line_effects() -> None:
    eff = line_effects(CODE, BINDINGS)
    # Line 5's membership test has a computed key: not a Name, so no Lookup, but its read shows.
    assert eff[5] == [Read("nums", "i", 0)]
    assert Lookup("seen", "nums", True, True) not in eff.get(7, [])
    assert Read("nums", "i", 0) in eff[7]
    # Writes are CellSet ops, not reads; reads with offsets and constants are recognised.
    assert eff[9] == [Read("nums", "i", -1), Read("nums", None, 0)] or set(eff[9]) == {
        Read("nums", "i", -1),
        Read("nums", None, 0),
    }
    assert 4 not in eff  # the for loop header reads len(nums), not a cell


def test_resolve() -> None:
    snap = {"nums": [3, 8, 1], "i": 2, "need": 8, "seen": {"__map__": [[3, 0], [8, 1]]}}
    assert resolve_read(Read("nums", "i", 0), snap) == 2
    assert resolve_read(Read("nums", "i", 1), snap) is None  # out of range
    assert resolve_lookup(Lookup("seen", "need", True, False), snap) == (8, True)
    assert resolve_lookup(Lookup("seen", 5, False, False), snap) == (5, False)
    assert resolve_lookup(Lookup("seen", "missing", True, False), snap) is None
