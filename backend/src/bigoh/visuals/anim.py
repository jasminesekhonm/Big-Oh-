"""Animation helpers that keep primitives intact inside a scene."""

from __future__ import annotations

from typing import Any

from manim import Animation, AnimationGroup, Mobject
from manim.animation.animation import prepare_animation


def together(owner: Mobject, *animations: Animation) -> AnimationGroup:
    """Run animations of a primitive's children at the same time.

    Always use this instead of a bare AnimationGroup or Swap inside a primitive.
    Those wrap their mobjects in a new Group that isn't in the scene;
    Scene.play then adds that Group, which strips the children out of the
    primitive and breaks its drawing order. Passing the primitive itself
    as the group avoids that.
    """
    return AnimationGroup(*animations, group=owner)  # pyright: ignore[reportArgumentType]


def animate(mob: Mobject, **anim_args: Any) -> Any:
    """`mob.animate`, typed as Any so method chains type-check.

    Manim types `.animate` as `Self | _AnimationBuilder`. Finish every chain
    with build().
    """
    builder: Any = mob.animate
    return builder(**anim_args) if anim_args else builder


def build(builder: Any) -> Animation:
    """Turn an `.animate` chain into an Animation (Manim's own conversion)."""
    return prepare_animation(builder)
