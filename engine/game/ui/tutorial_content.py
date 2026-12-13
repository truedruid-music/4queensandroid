import game_assets
"""Tutorial content definitions for the single-player gate flow."""

# Sections that gate single-player access. Deck Powers and Journeys are advanced,
# optional features taught in the gate flow but not required to unlock it, so
# profiles that finished the original sections are not re-locked by their addition.
REQUIRED_TUTORIAL_SECTION_IDS = [
    "the_game_intro",
    "core_turn_flow",
    "mana_and_costs",
    "card_types_and_zones",
    "win_condition_and_forfeit",
    "common_verbiage",
    "keyboard_shortcuts",
]

TUTORIAL_SECTIONS = [
    {
        "id": "the_game_intro",
        "title": "Introduction to 4 Queens",
        "slides": [
            {
                "image": game_assets.card_art_path('banners/logo1.png'),
                "text": "4 Queens is a card game fond on the Opal Continent."
                "\nDecks are made up of 40 cards that consist of a mix of Heroine, Action, Event, Item and Charm cards."
                "\nEach deck must contain 4 Heroines whose combined mana cost is at least 13, and 36 other cards. Usually involving 15-17 item cards.",
            },
            {
                "image": game_assets.card_art_path('icons/serena_icon.png'),
                "text": "4 Queens is a relaxing game where you're trying to play all 4 of your Heroines to the Field before your opponent."
                "\nPlays cannot be countered, and for the most part, Heroines cannot be targeted.",
            },
        ],
        "questions": [
            {
                "prompt": "How many cards are in a 4 Queens deck?",
                "choices": ["30", "40", "60"],
                "correct_index": 1,
            },
            {
                "prompt": "We have Heroines, Actions, Events, and Items. What is the fifth type of card?",
                "choices": ["Charms", "Instants", "Enchants"],
                "correct_index": 0,
            },
            
        ],
    },
    {
        "id": "core_turn_flow",
        "title": "Gameplay - Core Turn Flow",
        "slides": [
            {
                "image": game_assets.card_art_path('flats/pngs/Phase_Pole.png'),
                "text": "Each turn flows through Start, Draw, Main One, Counter, Main Two, and End. The light pole tells you what phase we're in.",
            },
            {
                "image": game_assets.card_art_path('card_101.png'),
                "text": "Play cards during your main phases and watch for triggered effects at Start/End.",
            },
            {
                "image": game_assets.card_art_path('icons/Eirwyn_Icon.png'),
                "text": "If your Opponent plays a Card on their Main One, it opens up the Counter Op step for you to Play an Action. \nBe careful though, if you play an Action, it opens your Opponents Main Two phase!",
            },
        ],
        "questions": [
            {
                "prompt": "Which phases can you normally play cards in?",
                "choices": ["Start and Draw", "Main One, Main Two, Opponent's Counter OP", "End only"],
                "correct_index": 1,
            },
            {
                "prompt": "Which phase comes immediately after Draw?",
                "choices": ["Main One", "End", "Counter"],
                "correct_index": 0,
            },
            {
                "prompt": "Can you play Cards during your Opponents Turn?",
                "choices": ["Yes", "No", "Of Course Not!"],
                "correct_index": 0,
            },
        ],
    },
    {
        "id": "mana_and_costs",
        "title": "Gameplay - Mana and Costs",
        "slides": [
            {
                "image": game_assets.card_art_path('flats/pngs/all_mana_symbols_ina_row.png'),
                "text": "Cards require mana to play. If you cannot pay all costs, the play will fail.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/item_snippet.png'),
                "text": "Item cards help generate mana and capacity for later turns.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/HeroineMana.png'),
                "text": "The 'Plus'(+) symbol seen on cards AKA 'Girl' Mana is paid by having Heroines on your Field.",
            },
        ],
        "questions": [
            {
                "prompt": "What happens if you cannot pay a card's full cost?",
                "choices": ["It still resolves", "It is discarded", "You cannot play it"],
                "correct_index": 2,
            },
            {
                "prompt": "What can items commonly help with?",
                "choices": ["Only deck shuffling", "Mana and capacity", "Instant victory"],
                "correct_index": 1,
            },
            {
                "prompt": "How can you pay Girl Mana?",
                "choices": ["Control Heroines on your Field", "Blue Mana", "Playing Items"],
                "correct_index": 0,
            },
        ],
    },
    {
        "id": "card_types_and_zones",
        "title": "Gameplay - Card Types and Zones",
        "slides": [
            {
                "image": game_assets.card_art_path('flats/pngs/ExampleHand.png'),
                "text": "There are 5 card types: Heroine, Action, Event, Item, and Charm. "
                "\nHeroines have timed effects and 4 are required on the Field to win."
                "\nActions have immediate effects."
                "\nEvents have timed effects.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/UsedPile_Example.png'),
                "text": "Cards move between your Deck, your Hand, the Field, and your Used pile depending on effects."
                "\nItems and Actions move immediately to the Used Pile after being played. Events, Heroines and Charms go to the Field."
                "\nMost Charms can be activated from the Field and sent to the Used Pile.",
            },
        ],
        "questions": [
            {
                "prompt": "Which card type is required to satisfy the win condition?",
                "choices": ["Heroine", "Event", "Charm"],
                "correct_index": 0,
            },
            {
                "prompt": "Where do played action/item cards end up after resolving?",
                "choices": ["Used pile", "Back to the Top of your Deck", "Your Opponent's Hand"],
                "correct_index": 0,
            },
        ],
    },
    {
        "id": "win_condition_and_forfeit",
        "title": "Win Condition and Forfeit",
        "slides": [
            {
                "image": game_assets.card_art_path('flats/pngs/4Heroines.png'),
                "text": "A standard match Win is achieved by controlling 4 heroines on your Field at the End of your turn.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/escape_menu.png'),
                "text": "Hitting the Escape Key and pressing 'Forfeit' ends the match early."
                "\nIn Single Player, You still may gain heroine bonus rewards if you forfeit, \nbut are no longer eligible for the game completion bonus.",
            },
        ],
        "questions": [
            {
                "prompt": "How many heroines are required on the field at the end of your turn in order to Win?",
                "choices": ["3", "4", "5"],
                "correct_index": 1,
            },
            {
                "prompt": "In Single Player, does Forfeiting grant you the full base win reward?",
                "choices": ["Yes", "No"],
                "correct_index": 1,
            },
        ],
    },
    {
        "id": "common_verbiage",
        "title": "Common Terminology and Keywords",
        "slides": [
            {
                "image": game_assets.card_art_path('flats/pngs/keyword_example.png'),
                "text": "You'll see italicized words on cards, these are known as Keywords. Keywords usually do specific things. If you pull up a card in-game, you'll see a small description of what the keyword means.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/italicized_example.png'),
                "text": "Some examples of Set 1 Keywords include Tuck, Flip, Peak, Weave, and Dream... For example, To Flip a card is to place it on Top of a Deck. You'll quickly learn what they all mean.",
            },
        ],
        "questions": [
            {
                "prompt": "Tuck, Flip, Peak, Weave, and Dream are examples of what?",
                "choices": ["Keywords", "What?", "I skipped that slide"],
                "correct_index": 0,
            },
            {
                "prompt": "Flipping a card does what?",
                "choices": ["Places it upside down", "Places it on Top of a Deck", "Shrug"],
                "correct_index": 1,
            },
        ],
    },
    {
        "id": "deck_powers",
        "title": "Deck Powers",
        "slides": [
            {
                "image": game_assets.card_art_path('flats/pngs/Scrounger_FX.png'),
                "text": "A Deck Power is an ability that belongs to the Deck itself, not to a card."
                "\nEvery deck carries exactly one. It is never drawn, never in your Decklist, and it can be used even with an empty hand."
                "\nIt is paid for from the same mana pool your cards use.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/Deck_1.png'),
                "text": "You choose your Deck Power in the Deckbuilder, inside the Deck Summary."
                "\nIn a match it sits as a medallion beside your Deck pile. Clicking that medallion, or opening the Decklist with the 'D' key, shows its full text and an ACTIVATE button.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/all_mana_symbols_ina_row.png'),
                "text": "Activating is at Action speed: any phase of your own turn, or during your opponent's Counter Op."
                "\nYou may use it once per round; it refreshes at the Start of your next turn."
                "\nYour opponent does not learn your Deck Power until you use it.",
            },
        ],
        "questions": [
            {
                "prompt": "Where do you choose your Deck's Power?",
                "choices": ["In a match, before turn 1", "In the Deckbuilder's Deck Summary", "It is rolled at random each match"],
                "correct_index": 1,
            },
            {
                "prompt": "How often can a Deck Power be used?",
                "choices": ["Once per turn", "Once per round", "As often as you can pay for it"],
                "correct_index": 1,
            },
            {
                "prompt": "What pays for a Deck Power?",
                "choices": ["A separate power pool", "The same mana pool that pays for cards", "Girl Mana only"],
                "correct_index": 1,
            },
        ],
    },
    {
        "id": "journeys",
        "title": "Journeys",
        "slides": [
            {
                "image": game_assets.card_art_path('flats/pngs/Journey_Chip.png'),
                "text": "A Journey is a shared quest that both players race in a match."
                "\nIt is announced from turn 1 as a countdown on the medallion above your Deck Power medallion. A red ring means it is still locked; it usually goes live somewhere between turns 5 and 9.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/Journey_Chip.png'),
                "text": "Once the race is live the ring turns green. Click the medallion to read the Journey's objectives and both players' progress."
                "\nOnly plays made after the unlock count, and only one player may claim a Journey.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/Journey_Claim.png'),
                "text": "The first player to complete every objective claims it, and picks 1 of 3 rewards at the Start of their next turn: draws, Peak, Pluck, Weave and other immediate effects."
                "\nThe other player gets nothing. A new Journey arms 3 turns after a claim.",
            },
        ],
        "questions": [
            {
                "prompt": "Who is racing a Journey?",
                "choices": ["Only you", "Both players", "Only the bot"],
                "correct_index": 1,
            },
            {
                "prompt": "What does a green ring on the Journey medallion mean?",
                "choices": ["The Journey has been claimed", "The race is live and counting", "The Journey is still locked"],
                "correct_index": 1,
            },
            {
                "prompt": "When does the claimer pick their reward?",
                "choices": ["The moment they complete it", "At the Start of their next turn", "After the match ends"],
                "correct_index": 1,
            },
        ],
    },
    {
        "id": "keyboard_shortcuts",
        "title": "Helpful Keyboard Shortcuts",
        "slides": [
            {
                "image": game_assets.card_art_path('flats/pngs/decklist_example.png'),
                "text": "In-Game - Pressing the 'D' key opens the Decklist, a current list of all the cards in your Deck.",
            },
            {
                "image": game_assets.card_art_path('flats/pngs/gamelog_example.png'),
                "text": "In-Game - Pressing the 'L' key opens the Game Log, a scrollable text log of all game actions.",
            },
        ],
        "questions": [
            {
                "prompt": "Which key on your keyboard opens the Decklist?",
                "choices": ["D", "E", "C"],
                "correct_index": 0,
            },
            {
                "prompt": "Pressing the 'L' key opens what during Gameplay?",
                "choices": ["Main Menu", "Game Log", "Lizards."],
                "correct_index": 1,
            },
        ],
    },
]


def get_section_by_id(section_id: str):
    """Return a tutorial section dict by id, or None if not found."""
    for section in TUTORIAL_SECTIONS:
        if section.get("id") == section_id:
            return section
    return None
