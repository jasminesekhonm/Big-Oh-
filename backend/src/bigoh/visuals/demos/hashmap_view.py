from manim import UP, VGroup

from bigoh.visuals import theme
from bigoh.visuals.hashmap import HashMapView, SetView
from bigoh.visuals.text import sans


class HashMapViewDemo(theme.BigOhScene):
    def construct(self) -> None:
        seen = HashMapView(label="value → index")
        caption = sans("put · lookup · delete", size=theme.TEXT_CAPTION)
        caption.to_edge(UP, buff=0.8)
        seen.next_to(caption, direction=-UP, buff=0.9)
        self.add(seen, caption)

        self.play(seen.put(3, 0))
        self.play(seen.put(8, 1))
        self.play(seen.lookup(2))  # miss
        self.play(seen.put(1, 2))
        self.play(seen.put(6, 3))
        self.play(seen.lookup(6))  # hit
        self.play(seen.put(8, 9))  # overwrite
        self.play(seen.delete(3))
        self.play(seen.highlight(6, theme.GOOD))
        self.wait(0.5)


class SetViewDemo(theme.BigOhScene):
    def construct(self) -> None:
        window = SetView(label="window")
        caption = sans("A set, in insertion order", size=theme.TEXT_CAPTION)
        group = VGroup(caption, window)
        caption.to_edge(UP, buff=0.8)
        window.next_to(caption, direction=-UP, buff=0.9)
        self.add(group)

        for ch in "abc":
            self.play(window.put(ch))
        self.play(window.lookup("a"))
        self.play(window.delete("a"))
        self.play(window.lookup("z"))
        self.play(window.put("a"), window.highlight("b", theme.ACTIVE))
        self.wait(0.5)
