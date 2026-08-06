"""Module docstring.
Second line.
"""

import os  # noqa: F401
from collections import defaultdict  # noqa: F401

CONSTANT = "ignore me"


def top_level(alpha, beta):
    """Top doc."""
    total = alpha + beta
    return total


@decorator_one  # noqa: F821
@decorator_two("x")  # noqa: F821
async def async_worker(payload):
    """Async doc."""
    await payload.run()
    return payload.status


class Outer:
    """Outer doc."""

    class Inner:
        """Inner doc."""

        def collide(self, value):
            """Inner collide doc."""
            return value.transform()

    @property
    def decorated_prop(self):
        return self.Inner

    def helper(self):
        def nested(value):
            return value + 1

        return nested(1)


class Alpha:
    def collide(self):
        return "alpha"


class Beta:
    def collide(self):
        return "beta"
