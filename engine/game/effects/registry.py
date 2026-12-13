# game/effects/registry.py

from typing import Callable, Tuple

# Set-aware registry keys: (set_id, card_number) -> handler.
# SET1 stays implicit: @register_effect(36) == @register_effect(set_id="SET1", card_id=36).
_effect_registry: dict[Tuple[str, int], Callable] = {}
_activation_registry: dict[Tuple[str, int], Callable] = {}

def register_effect(card_id: int, set_id: str = "SET1"):
    """
    Register an effect handler for a given (set, card) id.

    Backward compatible: ``@register_effect(36)`` still registers SET1 card 36.
    New sets: ``@register_effect(set_id="SET2", card_id=1)`` or the positional
    form ``@register_effect("SET2", 1)``.

    :param card_id: card number within the set
    :param set_id: set identifier (defaults to SET1)
    """
    def decorator(fn):
        _effect_registry[(set_id, card_id)] = fn
        return fn
    return decorator

def get_effect(card_id: int, set_id: str = "SET1"):
    """Retrieve the effect handler for a given (set, card) id."""
    return _effect_registry.get((set_id, card_id))

def register_activation(card_id: int, set_id: str = "SET1"):
    """
    Register an activation handler for a given (set, card) id.

    Mirrors :func:`register_effect` semantics.
    """
    def deco(fn):
        _activation_registry[(set_id, card_id)] = fn
        return fn

    return deco

def get_activation(card_id: int, set_id: str = "SET1"):
    """Retrieve the activation handler for a given (set, card) id."""
    return _activation_registry.get((set_id, card_id))