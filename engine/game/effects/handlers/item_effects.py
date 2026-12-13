# item_effects.py
from debug_log import debug
from game.effects.registry import *
from game.effects.helpers import *

from game.effects import helpers
import ai_effects_helpers


def _should_use_ai_helpers(ctx):
    """Return True when the active side is AI-controlled.
    
    AI action windows:
    - OP's normal turn (in ai/sim mode).
    - COUNTER_OP during PLAYER_TURN (OP response window, in ai/sim mode).
    - Any turn in sim mode (both players are AI).
    
    Only uses AI helpers in 'ai' or 'sim' mode. In multiplayer mode,
    this always returns False since both players are human-controlled.
    """
    try:
        mode = getattr(ctx, "game_mode", "human")
        # In sim mode, both players are AI — always use AI helpers
        if mode == "sim":
            return True
        # In ai mode, check for OP turn or counter-response windows
        if mode == "ai":
            from WhosTurn import WhosTurn
            if ctx.WhosTurnIsIt == WhosTurn.OP_TURN:
                return True
            if ctx.CurrentGameState == InGameState.COUNTER_OP and ctx.WhosTurnIsIt == WhosTurn.PLAYER_TURN:
                return True
    except Exception:
        pass
    return False

@register_effect(36)
def flowers(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Flowers - Add 1 Pink Mana")
    helpers.gain_item_mana(ctx, card, ["PINK"], on_complete=on_complete)
    return

@register_effect(37)
def skull_ring(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Skull Ring - Add 1 Black Mana")
    helpers.gain_item_mana(ctx, card, ["BLACK"], on_complete=on_complete)
    return

@register_effect(38)
def textbook(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Textbook - Add 1 Blue Mana")
    helpers.gain_item_mana(ctx, card, ["BLUE"], on_complete=on_complete)
    return

@register_effect(39)
def camping_gear(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Camping Gear - Add 1 Green Mana")
    helpers.gain_item_mana(ctx, card, ["GREEN"], on_complete=on_complete)
    return

@register_effect(40)
def coffee_mug(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Coffee Mug - Add 1 White Mana")
    helpers.gain_item_mana(ctx, card, ["WHITE"], on_complete=on_complete)
    return

@register_effect(41)
def verdant_fetish(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Verdant Fetish - Add 1 Green or 1 Black Mana")
    helpers.gain_item_mana(ctx, card, ["GREEN", "BLACK"], on_complete=on_complete)
    return

@register_effect(42)
def velvet_brew(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Velvet Brew - Add 1 Pink or 1 White Mana")
    helpers.gain_item_mana(ctx, card, ["PINK", "WHITE"], on_complete=on_complete)
    return

@register_effect(43)
def nautical_frond(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Nautical Frond - Add 1 Blue or Green Mana")
    helpers.gain_item_mana(ctx, card, ["BLUE", "GREEN"], on_complete=on_complete)
    return

@register_effect(44)
def rose_tinted_lenses(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Rose-Tinted Lenses - Add 1 Pink or 1 Blue Mana")
    helpers.gain_item_mana(ctx, card, ["PINK", "BLUE"], on_complete=on_complete)
    return

@register_effect(45)
def ebon_sash(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Ebon Sash - Add 1 Black or 1 Pink Mana")
    helpers.gain_item_mana(ctx, card, ["BLACK", "PINK"], on_complete=on_complete)
    return

@register_effect(46)
def twilight_brooch(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Twilight Brooch - Add 1 White or 1 Black Mana")
    helpers.gain_item_mana(ctx, card, ["WHITE", "BLACK"], on_complete=on_complete)
    return

@register_effect(47)
def ivory_study_desk(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Ivory Study Desk - Add 1 White or 1 Blue Mana")
    helpers.gain_item_mana(ctx, card, ["WHITE", "BLUE"], on_complete=on_complete)
    return

@register_effect(48)
def floral_necklace(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Floral Necklace - Add 1 Green or 1 Pink Mana")
    helpers.gain_item_mana(ctx, card, ["GREEN", "PINK"], on_complete=on_complete)
    return

@register_effect(49)
def shadow_lens(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Shadow Lens - Add 1 Blue or 1 Black Mana")
    helpers.gain_item_mana(ctx, card, ["BLUE", "BLACK"], on_complete=on_complete)
    return

@register_effect(50)
def verdant_circlet(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Verdant Circlet - Add 1 White or 1 Green Mana")
    helpers.gain_item_mana(ctx, card, ["WHITE", "GREEN"], on_complete=on_complete)
    return

@register_effect(51) #TESTED +mana capacity illuminate
def crimson_trinket(card, ctx, on_complete=None):
    """ When this enters, Gain 1 Pink Mana Capacity.
        Illuminate 2.
    """
    debug("[DEBUG] Activating effect for Crimson Trinket")
    illuminate_helper = ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate
    def stepTwo():
        illuminate_helper(ctx, xNum=2, on_complete=on_complete)
    
    helpers.gain_item_mana(ctx, card, ["PINK"], capacity=True, on_complete=stepTwo)

    return

@register_effect(52)
def ebon_mark(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Ebon Mark")
    illuminate_helper = ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate
    def stepTwo():
        illuminate_helper(ctx, xNum=2, on_complete=on_complete)
    
    helpers.gain_item_mana(ctx, card, ["BLACK"], capacity=True, on_complete=stepTwo)

    return

@register_effect(53)
def arcane_calculator(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Arcane Calculator - Add 2 Blue Mana")
    illuminate_helper = ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate
    def stepTwo():
        illuminate_helper(ctx, xNum=2, on_complete=on_complete)
    
    helpers.gain_item_mana(ctx, card, ["BLUE"], capacity=True, on_complete=stepTwo)

    return

@register_effect(54)
def forest_saddle(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Forest Saddle - Add 2 Green Mana")
    illuminate_helper = ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate
    def stepTwo():
        illuminate_helper(ctx, xNum=2, on_complete=on_complete)
    
    helpers.gain_item_mana(ctx, card, ["GREEN"], capacity=True, on_complete=stepTwo)

    return

@register_effect(55)
def celestial_slippers(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Celestial Slippers - Add 2 White Mana")
    illuminate_helper = ai_effects_helpers.ai_illuminate if _should_use_ai_helpers(ctx) else helpers.illuminate
    def stepTwo():
        illuminate_helper(ctx, xNum=2, on_complete=on_complete)
    
    helpers.gain_item_mana(ctx, card, ["WHITE"], capacity=True, on_complete=stepTwo)

    return

@register_effect(56)
def primal_totem(card, ctx, on_complete=None):
    """ When this enters, Gain 1 Green, Black, or Blue Mana Capacity. Peak 1.
    """
    debug("[DEBUG] Activating effect for Primal Totem - Choose Green, Black, or Blue Mana")
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)

    helpers.gain_item_mana(ctx, card, ["BLACK", "GREEN", "WHITE"], capacity=True, on_complete=stepTwo)
    return

@register_effect(57)
def gleaming_velvet_brew(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Gleaming Violet Brew - Choose Pink, White, or Green Mana")
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
        
    helpers.gain_item_mana(ctx, card, ["BLACK", "PINK", "WHITE"], capacity=True, on_complete=stepTwo)
    return

@register_effect(58)
def radiant_tideleaf(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Radiant Tideleaf - Choose Blue, Green, or White Mana")
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
        
    helpers.gain_item_mana(ctx, card, ["BLACK", "BLUE", "GREEN"], capacity=True, on_complete=stepTwo)
    return

@register_effect(59)
def roselight_lenses(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Roselight Ring - Choose Pink, Blue, or Black Mana")
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
        
    helpers.gain_item_mana(ctx, card, ["BLUE", "PINK", "WHITE"], capacity=True, on_complete=stepTwo)
    return

@register_effect(60)
def midnight_veil(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Midnight Veil - Choose Black, Pink, or Blue Mana")
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
        
    helpers.gain_item_mana(ctx, card, ["BLACK", "GREEN", "PINK"], capacity=True, on_complete=stepTwo)
    return

@register_effect(61)
def twilight_pendant(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Twilight Pendant - Choose White, Black, or Pink Mana")
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
        
    helpers.gain_item_mana(ctx, card, ["BLACK", "BLUE", "WHITE"], capacity=True, on_complete=stepTwo)
    return

@register_effect(62)
def ivory_quill_alt(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Skywhisper Quill - Choose White, Blue, or Green Mana")
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
        
    helpers.gain_item_mana(ctx, card, ["BLUE", "GREEN", "WHITE"], capacity=True, on_complete=stepTwo)
    return

@register_effect(63)
def meadow_bloom_bouquet(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Meadow Bloom Bouquet - Choose Green, Pink, or Black Mana")
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
        
    helpers.gain_item_mana(ctx, card, ["BLUE", "GREEN", "PINK"], capacity=True, on_complete=stepTwo)
    return

@register_effect(64)
def obsidian_prism(card, ctx, on_complete=None):
    debug("[DEBUG] Activating effect for Obsidian Prism - Choose Blue, Black, or White Mana")
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
        
    helpers.gain_item_mana(ctx, card, ["BLACK", "BLUE", "PINK"], capacity=True, on_complete=stepTwo)
    return

@register_effect(65)
def verdant_crest(card, ctx, on_complete=None):
    print('[DEBUG] Activating effect for Ezra\'s Emerald - Choose White, Green, or Pink Mana')
    def stepTwo():
        (ai_effects_helpers.ai_peak if _should_use_ai_helpers(ctx) else helpers.peak)(ctx, x=1, on_complete=on_complete)
        
    helpers.gain_item_mana(ctx, card, ["GREEN", "PINK", "WHITE"], capacity=True, on_complete=stepTwo)
    return