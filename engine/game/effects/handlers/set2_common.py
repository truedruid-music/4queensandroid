# game/effects/handlers/set2_common.py
"""Shared SET2 stub handler.

SET2 cards whose real effects are not implemented yet register this stub via
``@register_effect(set_id="SET2", card_id=N)``. The stub logs the dispatch and
completes the effect chain (``on_complete``) so the game never crashes or
leaves a card hanging mid-resolution. Real effects will replace these
registrations in the SET2 effect spec.

Stub semantics (spec §4.4):
- The card resolves visually (zone updates still run via on_complete).
- It NEVER falls through to a SET1 handler of the same number.
"""


def set2_stub_handler(card, ctx, on_complete=None):
    """Log and complete a not-yet-implemented SET2 card effect."""
    print(
        f"[SET2 STUB] Card #{card.card_number} ({card.name}) effect "
        f"not yet implemented — completing without effect."
    )
    if on_complete:
        on_complete()
    return False
