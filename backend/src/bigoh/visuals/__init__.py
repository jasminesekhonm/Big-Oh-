"""Deterministic Manim primitives: the visual vocabulary of every video.

Rules for every primitive in this package:

- It is a VGroup subclass whose methods *return* Animations. It never calls
  `scene.play`; the composer owns timing.
- Same input, same frames: no LLM calls, no I/O (except bundled fonts), no
  unseeded randomness.
- Colors, fonts and sizes come from `theme` only.
- Never return a remover animation (FadeOut, Uncreate, ...) on one of the
  primitive's own children: Manim then pulls the whole group out of the scene.
  Fade children to zero opacity instead. Introducers (Create, FadeIn) on
  children are safe in Manim 0.22.
- Don't override Mobject methods. Manim calls `set`, `move_to` and `remove`
  internally, which is why the APIs use `set_cell`/`set_value`, `point_to` and
  `delete`. Likewise never use the attribute names `target` or `saved_state`
  (`.animate` and `save_state` overwrite them).
- Two `.animate` calls on the same mobject in one play() override each other:
  chain the changes into one builder instead.
- Return a bare AnimationGroup or Swap never; use `anim.together(self, ...)`.
"""
