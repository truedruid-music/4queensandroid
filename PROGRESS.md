# Progress note

Last updated: 2027-01-01.

## Done

- **Phase 9aq (Heroines milestone claim freeze)**: Tapping the 66%
  "Holo Style / Click Effect" milestone on a heroine's sheet rebuilt the
  sheet's milestone list and the Heroines list during the tap's own touch-up.
  `HeroinesScreen._claim` now schedules the claim for the next frame (as the
  gift pick already did) and ignores a double tap while it waits. The claim
  also shows a short confirmation line. `data.heroines()` now carries the real
  claimed milestones (`claimed_pcts`), so claiming 66% before 33% marks the
  66% Holo row Taken instead of leaving it looking claimable.
  Version 0.1.30.
  Check: headless data check on a copy of the player profile (claim 66 then
  33, milestones flagged per threshold); the screen was not viewed because
  Kivy cannot open a window here.

- **Phase 9ap (card 88 opponent choice)**: When the AI played Card 88
  Suppressed Insights, the opponent's "shuffle a card of your choice" step
  picked at random instead of asking the player. The AI dispatcher swaps
  `helpers.*` for `ai_*` while an OP card runs, so the handler's choice of the
  normal helper still got the AI helper. `ai_dispatcher.normal_helper(name)`
  now returns the unswapped helper, and the human-opponent decision paths in
  card 88, SET2 #5 Riva, SET2 #12 Aimi and Solstice Voyage use it.
  Audited all SET1 and SET2 cards that give the opponent a choice. Eirwyn
  (SET1 #34) was the one other card that picked for the player: "they
  Discard 1" used a random pick. It now asks the human opponent for the card
  with the normal modal, and still lets an AI opponent pick.
  The How to Play screen's CARD TYPES entries now show the same punch shape
  beside each type name, in the type colour.
  Version 0.1.29.
  Check: headless AI-mode test of card 88 asked `pick_cards` with the user's
  hand and shuffled the chosen card, then ran the Weave and completed. A
  headless Eirwyn test asked the human for the discard and let the AI pick
  when the human owned Eirwyn. The How to Play screen was not viewed.

- **Phase 9ao (match summary fix, list type tags, decision previews)**:
  - The MATCH SUMMARY sheet listed every timeline line in one Label. A long
    match made that one texture taller than a phone GPU allows, so the sheet
    drew blank. `FeedSheet` now splits the lines into blocks of 18, each with
    its own small Label, and sizes the scroll view from their heights.
  - Card list rows show a punch shape for their type: Action a play triangle,
    Event a diamond, Heroine a circle, Item a square and Charm a ring, with the
    type colour as a quiet second cue. `TypePunch` is drawn at the left of the
    row; `CardRow(show_type=True)` is used by the Used Pile and `DeckRow` takes
    `kind` for the deck list. The shape sits before the name, so it works
    beside mana costs and does not replace the gold selected/playable border.
  - `Tappable` now fires `long_press_action()` after a held press of 0.45 s
    when the finger does not drag, and a long press does not also count as a
    tap. `CardRow` and `CardFace` take `on_long_press`; the rule-question rows
    and option-card faces pass `_inspect`, so an Illuminate, Peak or Tutor pick
    opens the card preview on a hold without answering or choosing it. Blind
    Pluck rows keep their hidden identity. Hints on pick and order questions
    mention holding to read.
  Version 0.1.27 adds the missing `Clock` import in `app/kit`, which had made
  every menu button press raise `NameError` on the phone.
  Check: compile passed; timeline chunking checked on 60 lines (4 blocks); the
  changed UI was not viewed because Kivy cannot open a window here.

- **Phase 9an (mana preview for Items in hand)**: a hand Item that adds mana
  or Mana Capacity now shows its colours right after the card name, one symbol
  per colour with a "/" between colours, so a player can pick an Item without
  opening the card. `data.item_generated_mana_colours` reads pool mana and
  `data.item_capacity_colours` reads Mana Capacity; `ManaPreview` and
  `ManaProduce` draw them, and `CardNameLine` keeps the name at its natural
  width beside the symbols and shortens it only when both will not fit. A
  Capacity Item wears a new gold Capacity mark (an up arrow over a bar,
  `assets/mana/Capacity.png`, built by `tools/build_assets.py mana`) before
  its colours, so capacity and spendable mana are distinct. Both the roomy
  and compact hand rows show the preview. The pool has 15 pool-mana Items
  and 15 Capacity Items. Check: compile passed; data check listed the colours
  for all 30 Items; the Capacity.png image is 60 x 60 RGBA and looks right; a
  live match hand from the facade carried the card text the preview reads.
  The rendered hand was not viewed because Kivy cannot open a window in this
  headless environment.

- **Phase 9am (Gold Keys, Gold Key Spin)**: single-player AI wins now roll a
  5% Golden Key drop (`KEY_DROP_RATE`) through `data.match_reward`, shown on the
  result sheet. The Court Cup champion prize adds 1 Golden Key beside the gold
  and pack. The Store lists a GOLDEN KEYS section with a Gold Key Spin row when
  keys are held; `data.golden_key_spin()` spends one key on the rules'
  `spin_golden_key` table (always wins: packs, Silver Key, gifts, tickets or a
  Heroine). Check: data probe forced drops, ran repeated Gold Key Spins,
  verified a Cup final pays the key, and a headless store run showed the Gold
  Key Spin view. Not checked on a phone.

- **Phase 9al (decklist copy controls, 0.1.21)**: each row in the Deck Builder's
  `DecklistDrawer` is now a `DecklistRow` (`Tappable`): a tap selects the card
  (gold edge, lighter plate) and opens its `CardSheet` details, and a minus and
  plus stepper on the row adds or removes a copy through the builder's `_step`.
  The main list, footer, stats and drawer count update live, the drawer keeps
  its scroll position across a rebuild, and a copy-limit note shows in the
  drawer's hint line (otherwise the line stays the how-to hint). SP owned
  limits and the one-copy Heroine limit use the same cap as the main list.
  Back closes the card details first, then the drawer. Check: headless touch
  run on the builder (33 checks: add, minus, cap note, remove, select, details
  sheet above the drawer, back order, scroll kept, SP owned and Heroine caps)
  passed; render shots of the open drawer, a selected row and the details
  sheet looked right. Not checked on a phone.

- **Phase 9ak (APK test run fixes)**: the match deck pile's card back sat too
  high because the hidden DECK label split the button box with the image and
  the cover fit drew past the plate. `CardbackButton` now stacks both children
  in a `FloatLayout` that fills the plate, and uses `fit_mode="contain"` so
  the whole back stays centered inside the frame. `main.py` sets
  `Window.softinput_mode = "below_target"` so the screen lifts above the
  Android keyboard and the focused field stays in view (Card Art Quiz). The
  Chain Game prompt now adds the character count of the card to name, e.g.
  "The next card starts with this letter · 13 characters". Check: headless
  shots and layout probe showed the deck button art at 28,20 / 26x38 inside
  the 30x42 plate, the chain hint read 13 for "Divine Vision"; the phone
  keyboard lift was not checked on a device.

- **Phase 9aj (Music screen)**: Settings has a new MUSIC row that opens
  `app/screens/music.py` (`MusicScreen`, back to Settings). `data.music_tracks()`
  lists the 7 songs from `unlockables_data.MUSIC_TRACKS` with unlocked and
  active state; the 4 heroines' 33% affection tracks show LOCKED. An unlocked
  row toggles ON/OFF through `data.save_music_playlist` (settings.ini
  `active_playlist`; locked songs keep their saved state) and
  `audio.audio.set_playlist`. `app/audio.py` now plays the active playlist:
  one song loops, a list moves to the next song when one ends, unknown ids
  drop out and an empty list is silence. The 6 missing desktop songs
  (`bg_music2..7.mp3`) are copied into `assets/audio/` (about 38 MB more in the
  APK). `main.py` sets the playlist before `start_music`. Check: data probe
  toggled bgm_2 off/on, refused locked bgm_7, dropped unknown ids; shots of
  Settings and Music showed the new row, 3 ON songs and 4 LOCKED songs; the
  row callback fired in the shot probe. Phone playback not checked.

- **Phase 9aj (Learn to Play: Journeys and Deck Powers)**: the Learn to Play
  screen has a new JOURNEYS section and a new DECK POWERS section after DECK
  BUILDING. `JOURNEY_STEPS` in `app/screens/tutorial.py` walks the six stages
  (Sealed, Opens, Race, Claim, Prize, Next) with the same numbered panels and
  gold down arrows as the turn flow. `JOURNEY_GOALS` lists what a Journey can
  ask, `JOURNEY_LIST` lists all 11 Journeys with their goal text from
  `journeys.json`, and `JOURNEY_REWARD_GROUPS` lists the reward options by
  kind. `DECK_POWER_POINTS` explains the one-power-per-deck rule, how to use
  it, the once-per-turn limit and that it is not a card play;
  `DECK_POWER_LIST` lists the nine player powers from `deck_powers.json`.
  WORDS gains "Deck Power" and "Journey".

- **Phase 9ai (Holo Maker slider fix, opacity range)**: the Speed (and Min/Max)
  slider did not answer a touch. A Kivy BoxLayout does not clip, so the hidden
  zero-height RGB and opacity boxes kept their children's touch boxes on top of
  the visible rows. New `_ControlGroup` in `app/screens/holo_maker.py` returns
  False from every touch event while its height is 0. The Min, Max and fixed
  Opacity sliders now run from 20% to 90% (defaults stay 35%/60%/50%), with
  the same clamp on save and load. Check: a touch-drag on the Speed slider
  changed the value 1.00 -> 2.58 and the preview speed; the slider ranges read
  0.2..0.9.

- **Phase 9ah (Learn to Play turn flow)**: the Learn to Play screen has a new
  TURN STATES AND FLOW section after A TURN. `TURN_STATES` in
  `app/screens/tutorial.py` lists the six engine states in order (Turn start,
  Draw, Main one, Counter Op, Main two, Turn end). `_turn_flow` draws each
  state as a numbered panel with a short rule line, linked by a gold down
  arrow (`_FlowArrow`). The Counter Op note says only Action cards can be
  played there; Main two only happens after a counter Action. A note points
  to the turn chip in a match, which shows the same list with the current
  state lit in gold.

- **Phase 9ag (result sheet options)**: the match result sheet now lists four
  buttons: REMATCH (or THE CUP / MULTIPLAYER as before), CHECK OUT DECK, MATCH
  SUMMARY and HOME. CHECK OUT DECK (`MatchScreen._check_out_deck`) opens the
  played deck in the Deck Builder screen. MATCH SUMMARY
  (`MatchScreen._show_summary`) opens the full-screen FeedSheet titled MATCH
  SUMMARY with every timeline line from the finished match. `FeedSheet.show`
  takes an optional `title`; `_open_feed_sheet` is shared with the timeline
  chip. The panel grows to fit four buttons (up to 400 dp). Check: panel render
  showed all four buttons at 412 x 916 and each callback fired; tap on a phone
  not checked.

- **Phase 9af (store quantity polish, card back refresh)**: the Store offers
  (Card Pack, Silver Key) each get a quantity bar with - and + buttons and a
  count, up to 10 or the number the player can pay for. The row chip shows the
  total price and the subtitle the count. `data.buy_pack(count)` and
  `data.buy_silver_key(count)` charge and grant several at once; a buy resets
  the count to 1. The match deck pile (`CardbackButton`) now re-reads
  `data.equipped_cardback_path()` on every refresh, so a card back equipped in
  the shop shows in the next match without restarting the app. Check: headless
  store shot showed both quantity bars and the armed total; data run bought 3
  packs for 750 gold and 3 keys for 450 gold; card back test showed the new
  path and fallback when no art is present.

- **Phase 9ae (deck builder polish, 0.1.20)**: the rarity filter is replaced by
  a mana cost filter (Any cost, 0-5, 6+) on `app/screens/deck_builder.py`.
  `data.deck_stats` adds `mana_sources` and `mana_source_items`, inferred by
  scanning Item rules text for colour words; the STATS sheet shows a MANA
  SOURCES (ITEMS) section with each colour and item count. A right-side
  `DecklistDrawer` slides in from a DECKLIST chip, lists the deck live grouped
  by type then mana cost, with the card's colour stripe, name, copies and mana
  symbols. Deck power icons from `card_art/flats/pngs/*_FX.png` are built to
  `assets/powers/` (128 px, 16 files) by `tools/build_assets.py powers`;
  `data.deck_powers`/`data.power_icon` give the phone path. Icons show in the
  builder power row and picker (`kit.ListRow` now takes an icon), in the match
  footer, the deck sheet power line and the deck power sheet. Check: render
  shots of builder, decklist, cost filter, power picker, stats and power sheet
  looked right; data check confirmed item source counts and filter buckets.

- **Phase 9ad (online on Cloudflare, no idle ticks)**: the Deno Deploy relay
  is replaced by a Cloudflare Worker with two Durable Objects
  (`../relay-worker/`). Same HTTP and WebSocket paths. New lobby WebSocket
  `/ws/lobby/{player_id}` pushes direct challenges, match offers and
  cancellations while the Multiplayer screen is open, so the lobby makes no
  idle ticks. Only the 3 one-shot info calls fire on screen open. FIND MATCH
  and DIRECT MATCH start a 5 s `/poll_queue` loop (`start_polling()`);
  `/poll_cancellation` is called only while an offer is open; the loop stops
  on cancel, decline, match or leave. In a match HTTP polling stops and game
  traffic stays on the WebSocket. Match offers last 30 s (server and sheet
  countdown). `app/lobby_ws.py` is the lobby socket client. Check:
  `python relay-worker/test_relay.py` against `wrangler dev` passes, and a
  temp check showed start_idle = 0 requests, 1 `/poll_queue` per 5 s while
  searching, cancellation only during an offer, and a lobby-pushed challenge
  with 30 s expiry.

- **Phase 9ac (Learn to Play)**: a new `TutorialScreen` opens from a "Learn to
  Play" row at the top of the Home screen's MORE list. It is one scrolling
  page: the goal (control 4 Heroines at the end of your turn), how a turn runs
  (draw, mana refill, 7-card hand limit, girl cost), the five card types, the
  deckbuilding rules (40 cards, 4 unique Heroines, Heroine mana total of 13 or
  more not counting girl mana, 4 copies max, SP owned-only), core words (Deck,
  Hand, Field, Used Pile, Mana, Capacity) and an alphabetical glossary of the
  13 keywords in the current card pool. The wording follows the rules that
  `data.deck_issues` and the engine validator enforce. Check: `--shot tutorial`
  and `--shot home` render, and the screen compiles.
- **Phase 9ab (one tap is one press)**: a pack reveal advanced two cards per
  tap on the phone. A tap can reach the app as two overlapping touches (the
  finger and a synthetic mouse copy), and `kit.Tappable` let each touch end
  fire its own `on_tap`. `Tappable` now holds one primary touch and swallows
  any other touch on the same widget while it is down, so the press acts
  once. Check: two touches on REVEAL NEXT move the card counter 0 -> 1, and two
  single taps move it 1 -> 2 -> 3.
- **Phase 0**: fork, `tools/sync_engine.py`, an AI-vs-AI match. Commit `e54cdcd`.
- **Phase 1**: `engine/facade.py` and `engine/headless_modals.py`. A full match
  runs with no Kivy widgets. Check: `KIVY_NO_ARGS=1 PYTHONPATH=engine python tests/phase1_no_widgets.py`.
- **Phase 2**: `app/theme.py` and `app/kit/`. Commit `f1dda9d`.
- **Phase 3**: `app/data.py`, `app/storage.py`, Home, Play and Settings. Commit `e2d9b44`.
- **Phase 4**: the interactive facade (`actions`, `play`, `activate`, `use_power`,
  `end_phase`) and `app/match/view.py`: opponent strip, live rule feed, hand and
  field rows, card sheet, result sheet. Play's Start opens it. Check:
  `KIVY_NO_ARGS=1 PYTHONPATH=engine python tests/phase4_interactive.py`.
- **Phase 5**: `tools/build_assets.py` -> 140 card faces at 360 px (7.5 MB) and
  three Neuton faces. Card art shows only in the pulled-up sheet.
- **Phase 7a (Cards, Decks)**: `app/screens/cards.py` lists the collection
  (94 of 140 owned) with type, rarity, cost and copy count, and shows a card's
  rule text when tapped. `app/screens/decks.py` lists the five saved decks and
  the three built-in ones, and Play takes the deck from there.
- **Phase 6b (rule questions)**: `app/match/view.py` has a `PromptSheet`. The
  rules ask for a colour, a card list or an order, and the sheet answers. The
  engine action runs on a worker thread, so a question can wait for a tap; the
  sheet is shown from that thread with `Clock.schedule_once`. Check:
  `KIVY_NO_ARGS=1 PYTHONPATH=engine python tests/phase6_prompts.py`.
- **Phase 7b (Store)**: `app/screens/store.py` lists the 81 items the rules sell
  (cardbacks, emoji, logos, tap effects) with their price. A tap arms a row and a
  second tap buys it. The check refuses a sale when gold is short:
  `KIVY_NO_ARGS=1 PYTHONPATH='.;engine' python tests/phase7_store.py`.
- **Phase 7c (Heroines)**: `app/screens/heroines.py` lists the 35 heroines with
  their colour, affection and claimed rewards. A tap opens the card art in the
  collection's sheet. The gifts line reads the rules' inventory; giving a gift
  is not wired yet.
- **Phase 8a (Play and Decks reach the table)**: Play is two steps now: pick a
  deck, pick a rival, then START MATCH. The pick and the button sit in a footer
  that does not scroll (the first build put START MATCH below a 50-row list, so
  the screen never moved on). The chosen row keeps a gold edge. A Decks row
  opens a deck sheet with its card list and PLAY THIS DECK, which opens Play at
  step 2. Check: a tap-through script reached a live match (turn 0, 7 cards).
- **Phase 8b (scroll, sheet, look)**: a finger that drags a list now scrolls it.
  Kivy's `ButtonBehavior` grabs the touch on press and a `ScrollView` will not
  scroll a touch it does not own, so a slow finger left a row lit and the list
  stuck. All tappable kit widgets now share `Tappable`: after dp(10) of movement
  the press is dropped and the row moves its `ScrollView` itself. A card now
  opens in a sheet four fifths of the screen tall with a bigger face, and the
  list behind it is cleared. Look pass: gradient plates, gold hairline section
  rules, serif headings, a chevron on every row, and gold glyph plates on the
  home tiles.
- **Phase 9a (Journeys)**: the match has a `JOURNEY` chip in the top bar. It
  counts down, turns gold when the objective set is live, and a tap opens the
  journey sheet: what it asks, your progress and the rival's, and the prize
  preview. A claimed prize opens a reward sheet with one tile per prize; the
  answer goes back to the rules through a new `journey_reward` ask kind.
  `facade.Match.journey()` is the read side.
- **Phase 9b (match rewards)**: a finished match pays gold through
  `calculate_match_reward` and a win rolls a drop through `roll_match_item` into
  the inventory; a win also records the rival in `defeated_opponents`. The
  result sheet says what was paid. Heroines played are counted in `facade`.
- **Phase 9c (deck builder, deck powers)**: `app/screens/deck_builder.py` names a
  deck, picks a deck power (player powers only; `data.deck_powers()`), adds and
  removes cards with a stepper per row, filters by type, and saves through
  `data.save_deck()` to `player_decks.xml`. The rules want 40 cards and 4 copies
  at most. Decks have `NEW DECK`; a player deck's sheet has `EDIT CARDS`.
- **Phase 9d (Court Cup)**: `app/cup.py` and `app/screens/cup.py` run four
  matches in a row for a 1000 gold fee: win all four for 2000 gold and a pack,
  lose one and the run ends with the prize for that round. The run is saved in
  `court_cup.json`, and a Cup match records its own result on the match screen.
- **Phase 9e (gifts)**: a heroine's sheet shows her face, her affection meter,
  `GIVE A GIFT` and her three milestones. The gift sheet lists what you hold,
  marks the gifts that match her colour (they count twice) and says what each
  one gives her; a give takes one from the bag and adds the affection through
  `gifts_data.calculate_affection` and `card_economy.add_heroine_affection`. A
  reached milestone is claimed from the same sheet.
- **Phase 9f (the Court Cup is a real bracket)**: eight slots, three rounds.
  The player holds slot 0 and plays one match each round; every other match is
  played by the rules with the AI on both seats (`facade.Match.simulate`, which
  uses `choose_action(ctx, 1)` for the player's seat and `2` for the AI's). A
  round's other matches resolve when the Cup screen opens, so the wait lands
  there under a `RESOLVING…` button, never in the middle of a match. Prizes:
  200 gold for a lost quarterfinal, 600 for a lost semifinal, 1200 for a lost
  final, and 3000 gold plus a pack for the Cup.
- **Phase 9g (one signing key)**: every build now signs with the same key,
  `tools/debug.keystore`, which the CI job copies to `~/.config/.android/` and
  to `~/.android/` before it builds. Gradle reads the first path; the second
  covers older tools. The runner used to make a new key on each build, so the
  phone refused the next APK with "App not installed as package conflicts with
  an existing package", even after an uninstall. The job fails if the built APK
  is signed by another key. Verified in run 49199756510: APK
  `queens4-0.1.1-arm64-v8a_armeabi-v7a-debug.apk`, signer
  `52:09:b0:0d:...:fe:75`.
- **Phase 9h (one colour language)**: every card row wears the card's colours.
  `theme.card_colours` is the one place that picks them (mana, or the type when
  the card is free), and `kit.Panel` now draws the stripe, so a `ListRow`, a
  `CardRow` and the deck builder's `StepperRow` all match. A rule question with
  colour answers uses `PrimaryButton(tint=...)`: a dark plate of that colour with
  a bright edge. A pulled-up hand card offers two buttons, PLAY and PUT BACK.
  The drag in `kit.Tappable._scroll_by` subtracts the finger's step, because
  `scroll_y` 1 shows the top of a list: it added the step and ran every list the
  wrong way.
- **Phase 9i (rival paced, whole hand in view, sealed Journey)**: the rival's
  turn now plays out one step at a time. `facade.Match.ai_step_hook` is called
  after each AI step (`play_card`, `activate_charm`, `use_deck_power`, or
  `phase`) once `_pull_events` has run; the match screen sets the hook to
  `MatchScreen._ai_pace`, which repaints the timeline on the UI thread and then
  sleeps on the job thread: 1.5 s after a play, 0.4 s after a phase change.
  `MatchScreen.pace_ai = False` turns the pauses off for a screenshot. The hand
  no longer hides cards below the fold: `_hand_metrics` shrinks the rows (two
  lines down to one), then lets the hand panel grow to half the screen, so a
  hand of eight or more cards is fully on screen. A Journey that has not
  unlocked shows no objectives and no prize: `JourneySheet.show` draws a short
  "sealed" card with the turn it opens on. Shot modes `journey` added.
- **Phase 9j (readable questions, a loud play, mana pictures)**: a question
  that lists cards (the mulligan is one) draws them as coloured `CardRow`s and
  a tap opens the full card, read-only, over the sheet; the answers sit above
  the cards so they never fall below the fold. `headless_modals` now passes the
  rules' own `title=` through as the question text ("Tuck 1 Cards from Hand."),
  and `PromptSheet` puts a plain line under it for the rule word it finds
  (`MECHANIC`: Tuck, Flip, Peak, Dream, Recall, Weave, Pluck and so on). Each
  play, from either seat, takes the timeline for 1.6 s: the feed hides, the box
  darkens, and the play shows in title type ("You played X." / "Opponent played
  X.") from a parsed rule-log line. `assets/mana/` now holds the game's own
  White, Black, Blue, Green, Pink, Yellow, Violet and Heroine symbols; the mana
  row draws them beside the count. A free Item or Charm is now tinted by the
  colours its text names (`theme.colours_in_text`), not by its type.
- **Phase 9k (mana against capacity, both seats)**: a mana pip now reads
  "left/capacity" ("1/3") instead of the count alone, and a colour stays on the
  line while it has any capacity, so a spent colour still shows. Your row takes
  the hand's head line (the panel already says "IN YOUR HAND"); the rival's row
  sits under `HAND n · FIELD n · GIRLS n` in the top panel, which grew by 18 dp.
  Violet joined the order for set 3 charms. Shot check: two rows drawn with a
  part-spent pool (`1/2`, `0/1` dim, `3/3`, ...) and a rival row of `1/1`, `2/3`.
- **Phase 9l (cost symbols, the play as a picture)**: a card's cost is now the
  game's mana symbols and a number, not letters: `CardRow` (both shapes) and the
  card sheet use a new `ManaCost` row of `Pip`s. A dark colour sits on a pale
  disc (`ManaSymbol`), because Black's own symbol is black and read as nothing on
  the dark plates. The play flash shows the card face instead of a sentence: the
  caption "YOU PLAYED" / "OPPONENT PLAYED" over the face, which takes the box
  height. A card with no face file still gets the old big sentence. The face is
  found by name in the state (`_number_for`), so `_cards_in` in `facade` now
  carries `number`. `PLAY_FLASH_SECONDS` is 2.2 now that the box shows a card.
- **Phase 9m (the play over the board, the used piles, motion, blind Pluck)**:
  a play now throws the card face over the rival's panel and the timeline on a
  dimmed board: `PlayFlash` is a widget of its own, sized to that area, with no
  caption above the face. `PLAY_FLASH_SECONDS` is 2.4. Both used piles show as
  pills with their count (`USED 3`): yours on the `IN YOUR HAND` line, the
  rival's beside its counts. A tap opens `UsedSheet`, a list of that pile, and a
tap on a row opens the full card (`facade._cards_in` now carries `text` and
  `girl_cost` for that sheet). New hand cards slip in from the right, staggered
  0.07 s apart (`_slide_in`), and a mana step floats a `+1` / `-1` down from its
  pip (`_float_step`, both seats). The hand rows keep their cost when the card
  can be played now: only a card with no cost shows the word `PLAY`. A Pluck
  question draws `BlindRow`s: the colour stripe of each card, no name, no cost.
  Shot checks: the face over both boxes with the top bar still readable, the
  used sheet listing a rival card, the blind rows, and three playable rows with
  their cost pips.
- **Phase 9n (girl costs, the surrender ask, faces in the question, no stalls)**:
  a girl cost is now a symbol: `ManaCost(costs, girl=n)` adds a `Pip` of the
  game's `Heroine.png` after the colour pips, so a row and the card sheet no
  longer spell "2 girl". `theme.MANA["HEROINE"]` is its colour when the picture
  is missing. The rival's heroines are a `HEROINES` line of gold `Chip`s in its
  panel (the panel grew to 128 dp); a tap opens that card read-only, and the
  line under it lists only its other field cards. Back in a live match opens
  `ConfirmSheet` (STAY / LEAVE MATCH) instead of going home; a finished match
  goes straight home. A question that names cards now shows them as
  `CardFace`s (a swipeable strip, tap to read), not as named rows: Peak is the
  case that asked for it, and `headless_modals.prompt_modal_choice_with_card`
  now puts the card in the payload. `PromptSheet` has HIDE and a `SHOW RULES`
  chip, so the hand under a question can be read without answering it.
  Two stalls are fixed: `prepare` releases the answer a left-over question was
  waiting for and clears `_busy`, so the next match cannot sit at "Dealing",
  and `_ask` gives up after `ASK_TIMEOUT` (600 s) instead of holding the job
  forever. A refused action says why in the hint (`_job_done` shows the result
  message), which is what the deck power needed: it refuses with "Needs 4 Blue
  Mana." and the board said nothing. Why some plays showed as text: the log
  line is often `OP played Ripple in Time. Spent 1 BLUE.`, `PLAY_LINE` matched
  to the last full stop and kept the extra sentence as the name, the lookup
  failed and there was no face. `PLAY_LINE` now stops at the first full stop,
  and `facade.number_for_name` finds the number in the card pool when the board
  has already moved the card. All 140 cards of `card_db.xml` have a face in
  `assets/cards`, so no face is missing. Shot checks: the girl pip beside the
  colour pips, the Peak question with Rosaria's face, three gold heroine pills
  in the rival panel, the surrender sheet, and a folded question.
- **Phase 9o (mana symbols in the deck builder)**: a `StepperRow` shows the
  card's cost as the game's mana symbols, from the same `ManaCost` row a match
  uses (`app.match.view`), beside the type and the owned count. The letters
  (`2 W 1 B`) are gone; a card with no cost says `no cost`. A girl cost does not
  show here: `data.cards()` carries only mana. Shot check: a filter list of
  Heroine, Item, Event and Charm rows, each with its pips.
- **Phase 9p (a drag on a card face, and the rival's opening turn)**: two
  fixes from the phone. A drag that started on a `CardFace` scrolled nothing:
  the face keeps the touch (a `Tappable` drops the press only after dp(10) of
  movement), and `kit.Tappable._scroll_by` moved only `scroll_y`, so the side
  strip never moved. `_scroll_by` now reads the axes off the `ScrollView`
  (`do_scroll_x`, `do_scroll_y`) and moves `scroll_x` as well; a tap still
  opens the card. Check: a strip of eight faces, `scroll_x` 0.000 to 0.076 on
  a left drag and back to 0.038 on a right drag, tap opened the card.
  A new match now gives the board 5 s before the rival's opening turn
  (`AI_FIRST_TURN_QUIET`): the hand used to be painted only after the whole
  deal job had ended, so the coin flip handed the rival a turn over an empty
  hand. `_ai_pace` sees the deal's `_ai_start_hold`, paints the board first
  (`_paint_board_early`, which skips a screen a rule question owns), then
  waits; `_job_done` clears the flag, so a rival that answers the player
  waits the usual pause. Check: opening step held 5.0 s, next step 1.5 s,
  paint order board then rival.
- **Phase 9q (hand count, full screen timeline, pending chip)**: three polish
  items. The hand header now says `IN YOUR HAND 7`, painted with the hand
  (`_hand_title`). The timeline header carries an `EXPAND` chip: it opens
  `FeedSheet`, which covers the screen with every rule line and a `CLOSE`
  chip, and it follows the feed while it is open. The chip on a folded rule
  question says `PENDING DECISION`, not `SHOW RULES`: it names the state of
  the match. Shot checks: hand `IN YOUR HAND 7`, `EXPAND` in the timeline
  header, `FeedSheet` with 44 lines from the top to the bottom, and the folded
  question chip on the top right.
- **Phase 9r (decklist, deck power, quests, sound)**: four items. The foot of
  the board carries a small cardback plate (`CardbackButton`) to the left of
  END PHASE; a tap opens `DecklistSheet`, which lists what is left in the deck
  grouped by name with the count, never the order, read from the new
  `me.deck` rows in `facade._player_view`. Its `DECK POWER` button opens
  `DeckPowerSheet`: one colour-coded row per cost colour of the deck's power,
  then the rule text. Quests looked unwired because every save died inside the
  APK: `game_assets` writes `PlayerProgress.xml`, `collection.xml`,
  `player_decks.xml` and `settings.ini` next to the engine folder, which is
  read-only on a phone, so the play resolved but the quest counter never
  landed. `storage.install_writable_paths()` copies those four files into
  `ANDROID_PRIVATE` once and points the rules' readers and writers at them;
  `data._engine()` installs it on every engine load. Sound: `app/audio.py`
  plays a music loop and eleven effects from the new `assets/audio` folder,
  started in `main.py` at the saved volume; every kit `Tappable` plays the tap
  effect, and the match plays a sound for a play, an activation, a power and
  END PHASE. The settings screen now changes the live volume and the SFX
  switch. Checks: simulated phone (`ANDROID_PRIVATE` set) moved
  `play_cards`/`play_items`/`search_effects`/`gain_mana_capacity` and wrote all
  four files into the private folder; deck and power sheets shot with `_shot_deck`
  and `_shot_power`; music and an effect both reached state `play`.
- **Phase 9s (square questions, numbered order)**: two phone findings. A
  question sheet is built before it is on screen, so its list still had Kivy's
  default 100 x 100 width: the rows were squeezed to the left edge and the
  scroll kept an old offset. `_show_prompt` now puts the sheet on the screen
  before it sizes and fills it, `PromptSheet._settle` lays the list out at its
  real width at once and again on the next frames, `_to_top` reads a new
  question from its first row, and `MatchScreen._sync_overlays` keeps every
  open sheet the size of the screen. The card faces strip in a question was
  pushed right because its centring read back a minimum width that included
  its own padding; it now centres on the card widths alone. An ordering
  question numbers the cards: `CardRow.set_order` writes `1. Name` in gold on
  the row, and the taps build the order (tap again to take a place back) while
  untapped cards keep their shown place.
- **Phase 9u (pack store, pack opening)**: the Store now sells card packs only.
  `data.pack_offer` reads the price and the card count from the rules
  (`ECONOMY_CONFIG["pack"]`: 250 gold, 7 cards); `data.buy_pack` takes the gold
  and adds one `pack_standard` to the inventory; `data.open_pack` takes one from
  the inventory, runs `PackOpener().open_pack()`, adds each card to the
  collection one at a time (so `new` is exact), counts the `open_packs` quest
  and gives the cards back with name, type, rarity and text. A failed pull puts
  the pack back. The screen arms the pack row on the first tap and buys on the
  second, then lists the 7 cards as rows (`NEW` or `DUPLICATE`, tap for the
  card face in `CardSheet`). The footer shows only under a result: OPEN ANOTHER
  PACK while packs are held, else BACK TO STORE. `--shot pack` opens one;
  `tests/phase7_store.py` rewritten for packs (refuse, buy, open, empty bag).
  The old cosmetics rows and `data.store_items`/`data.buy` are gone.
- **Phase 9w (sparks on a completed Journey)**: when the shared Journey is
  completed by either seat, `MatchScreen._paint_journey` sees `completed_by`
  change from empty to `USER` or `OP` and schedules one gold burst (the S/
  S+ palette, 46 sparks) around the Journey chip in the top bar. A
  `BurstOverlay` child of the match screen draws the sparks, brought to the
  front when it fires so an open sheet cannot hide them. `_journey_done`
  remembers who was seen winning; an empty `completed_by` clears it. Several
  Journeys can finish in one match: the next Journey arms with
  `completed_by` empty (`journey_tracker._arm`), which re-arms the burst for
  the next completion, even by the same seat. A repaint with the same value
  throws nothing. Probe: the spawn cluster mean matched the chip centre (206,
  1536), no burst before completion, and one 46-spark burst each for a USER
  win, a second USER win after a re-arm, and an OP win in the same match; each
  cleaned up.
- **Phase 9z (single-player zones)**: Play step 2 now groups the 42 rivals into
  the rules' 7 regions in `REGION_ORDER` (the same order the desktop Thonny
  single-player map uses), instead of one flat list. `app.data.zones()` reads
  `REGION_ORDER`, `REGION_DISPLAY_NAMES`, `is_region_unlocked` and
  `defeated_opponents` from the engine and returns each zone with its progress
  and rivals. Only open zones show rival rows, with `easy`/`intermediate`/`hard`,
  `Boss` and `Beaten` chips; locked zones show a line naming the zone that must
  be cleared first. A win already records the rival through
  `data.match_reward` -> `mark_opponent_defeated`, so beating all 6 rivals in a
  zone opens the next on the next Play entry; `PlayScreen.on_enter` rebuilds the
  list, and a locked rival is refused by `_pick_opponent` and `_both_picked`.
  Probe: 7 zones x 6 rivals, only zone 1 open at first, zone 2 stayed locked
  after 5 wins and opened after the 6th, zone 3 stayed locked, locked pick and
  START MATCH were refused, and after returning Play showed 12 rows (zones 1
  and 2); viewed both screenshots (locked and newly unlocked). Home and
  Settings no longer say "everything unlocked".
- **Phase 9y (full match flow check, branding, turn announcements)**: a probe
  played a real match to a real loss (turn 17, 278 events), left with HOME,
  started another, checked STAY kept the live match and LEAVE MATCH went home,
  started a third and played a card (Verdant Fetish), then forced a USER win
  to check the win result sheet (`+200 gold`) and HOME. No exceptions.
  `tools/build_assets.py` now builds the Android branding: `assets/presplash.jpg`
  is the Classical Sages logo centred on `#12100f` (720 x 1080), and
  `assets/icon.png` is the 4Q mark upscaled to 512 x 512. `buildozer.spec`
  points `presplash.filename` and `icon.filename` at them. Turn changes are
  announced in the Timeline Box only, like card plays: `_feed_holder` wraps the
  feed in a `FloatLayout` with an opaque `Panel` + large bold serif `Label`
  overlay (`TURN_BANNER_FONT = 34`, gold `YOUR TURN`, blue `RIVAL'S TURN`, red
  `COUNTER OP`), shown for 1.5 s then faded. The trigger tracks
  `(turn, active_seat)` and the `COUNTER_OP` phase so repaints do not re-announce;
  `prepare` resets it. Probe: all three banners appeared inside the Timeline
  Box, hid after their time, and a live end-of-turn showed YOUR TURN, RIVAL'S
  TURN, YOUR TURN in order; a viewed screenshot showed the gold banner in the
  Timeline Box.
- **Phase 9x (deck power, the hand after a cleanup discard, a safe REMATCH)**:
  three phone findings. The Deck Power did nothing from the power chip or the deck
  sheet. Three reasons: `HeadlessModals` had no `pick_mana_allocation_modal`,
  so the catch-all `__getattr__` swallowed an "any Mana" cost (Scrounger,
  Builder, Scrapper and the like) and never called its callback; the power
  chip silently ignored a tap when the power was not ready; and the deck
  sheet's `DECK POWER` page only showed the cost and text, with no way to use
  it. Now `headless_modals.pick_mana_allocation_modal` takes the largest
  colours first (the AI split) and calls the callback; `facade.actions()`
  asks `game_context.deck_power_status` for `can_power` and returns
  `power_reason` (e.g. "Needs 4 Blue Mana."); the chip shows that reason in
  the hint when it cannot fire and uses the power when it can; `DeckPowerSheet`
  has a status line and an `ACTIVATE` button (dimmed with the reason when not
  ready) that closes the deck sheets and runs `use_power`. `_paint_rival_turn`
  now calls `refresh()` on the UI thread while the job thread sleeps, so the
  hand drops the cards thrown away by the cleanup discard during the rival's
  turn instead of showing them until the turn ends. Checks: facade probe on
  decks 200, 203 and 119 (Scrounger's any-Mana split now spends the mana and
  sets `deck_power_used_this_round`), UI probe (chip refusal hint, chip power
  use, deck sheet `ACTIVATE`, and hand rows at 7 while the rival's turn is
  still running), `tests/phase4_interactive.py` OK, and a viewed shot of the
  power sheet with Cleaner's cost and the `ACTIVATE` button. Two more phone
  findings in the same pass. REMATCH got stuck at "Dealing the decks…" when it
  was tapped while the previous match's job thread was still finishing (the
  result sheet appears during the rival's paced turn): the old `_job_done`
  called `_hide_prompt()` and removed the new deal's mulligan sheet, so the
  new worker waited forever for an answer. Every match now owns a `_job_id`:
  `prepare` steps it, and `_deal`, `_run`, `_job_done`, `_ai_pace`, the board
  paints, `_ask` and its prompt/reward callbacks ignore a stale number;
  `prepare` also answers any left-over Journey prize so that worker exits.
  The probe that tapped REMATCH during a 2 s old job showed the new prompt
  survived the old job and the new match reached turn 2.
- **Phase 9v (card-by-card pack reveal, S/S+ sparks)**: opening a pack now reveals
  the seven cards one at a time: `PACK OPENING · CARD 1 OF 7`, the card face
  (fades in, tap to read it in `CardSheet`), its name, type, rarity and
  `NEW`/`DUPLICATE` chip. The footer holds `REVEAL NEXT` and `SKIP`; after the
  last card (or SKIP) the old summary list shows with its NEW/DUPLICATE rows.
  An `S` or `S+` card throws a spark burst from the face centre: `app/fx.py`
  holds `BurstOverlay`, plain Kivy canvas ellipses (28 sparks for S, 46 for
  S+ in gold/pale/blue, gold/pale/rose) moved by one 60 Hz Clock interval,
  fading, then cleared. No extra library: the desktop effect is plain Kivy too.
  Probe: 7 cards revealed in order, S+ burst spawned and cleared, SKIP and
  STORE return to the summary or the store.
- **Phase 9t (the cardback on the board)**: the deck button drew U+25C6 as
  text, and the phone font has no such glyph, so it fell back to a box: the
  cardback read as a broken image. The app also shipped no card back at all.
  `tools/build_assets.py` now writes `assets/cardback.jpg` (180 px wide, 18 KB)
  from `card_art/cardback.png`, and `CardbackButton` draws it with
  `fit_mode="cover"`, with a `DECK` label as the fallback when the file is
  absent. Seen in `--shot answered`: the plate at the foot of the board shows
  the art.
- **Phase 8c (face first, tinted rows)**: the card sheet now gives the face four
  fifths of the screen and keeps a thin strip under it for the name, the cost,
  the text and the action. Cards rows are tinted by mana colour, like the card
  editor's left panel: `kit.horizontal_gradient` blends the colours and fades
  them out before the chips. A card with no cost is tinted by its type.
- **Phase 6**: `buildozer.spec` (minapi 24, api 36, arm64 + armv7, kivy 2.3)
  and a root `main.py` for the packaged entry point. The APK is built on GitHub
  Actions. lxml is out of the build; `app/xmlcompat.py` stands in for it. Check:
  `KIVY_NO_ARGS=1 python tests/phase5_no_lxml.py`.

## The APK

- **Built.** Run 49176459658 on commit `21d762e` made
  `queens4-0.1.0-arm64-v8a_armeabi-v7a-debug.apk` (46 MB, artifact
  `4queens-debug-apk`). Inside: `assets/private.tar` with `app/`, `engine/`, the
  140 card faces and the Neuton fonts, plus SDL2 and Python for both ARM ABIs.
- Not yet run on a phone.

## Not done
- **Phases 8-9.** Drafts, the heroine gifts and the rest of the v1 screen list.
- The order-cards sheet numbers the cards the player taps; nothing else
  reorders them. Everything else the rules ask now waits for the player.

## Gotchas found

- Kivy's `sp()` returns **-26.25** on this machine. Use `dp()` for fonts.
- `kit.Label` takes `colour=` as a build-time argument and turns it into Kivy's
  `color`. Setting `.colour` on a label after it is built changes nothing: the
  text keeps its old colour and no error is raised. Set `.color`.
- A widget with `size_hint=(None, None)` and no `height` keeps Kivy's default
  100 px. A `BoxLayout` does not clip, so that widget drew over the lines above
  it, and its width pushed the row's other children off to the left. Give every
  such child a size and a height.
- A Label draws nothing without `text_size`; the kit sets it in `on_size`.
  A kit `Label` also resets `text_size` whenever its size changes, so a label
  cannot be given a taller `text_size` to hold its lines at the top. In a
  vertical `BoxLayout` the first child added sits at the top, so a spacer
  `Widget` added after the text takes the spare room under it.
- A child added to a `Screen` is stretched to fill it, because `Screen` lays out
  like a `RelativeLayout` and applies `size_hint`. An overlay that sets its own
  `pos` and `size` needs `size_hint=(None, None)`, or the size it sets is lost on
  the next layout pass.
- `kit.Label(size=...)` is the **font** size, not the widget size: the base
  `Label` has the same name, so passing both is a `SyntaxError`. Set `size`.
- A `Screen` is a `RelativeLayout`: an overlay child with the default size hint
  (1, 1) is stretched over the whole screen, so set `size_hint=(None, None)`.
  A zero-height `ScrollView` still draws its child outside its box. The play
  flash therefore lives inside the timeline panel, and hides the feed itself.
- `Window.size`/Config sizes are in dp and come back as physical px (1.75 here).
  The app asks for 412 x 916 dp, which renders at 721 x 1603 px.
- Kivy's `style.kv` has a rule for a class named `ActionButton`. Never use that
  name; the main button is `PrimaryButton`.
- `pick_x_cards_from_card_list_modal` takes `(num_cards, card_list)`. Getting
  that order wrong crashed every card-pick effect.
- The rules need `ctx.notification_manager`; `HeadlessNotices` stands in.
- The rules finish a whole AI turn inside one call, so a UI cannot show the
  rival's plays as they happen without a hook: `facade.Match.ai_step_hook`
  fires per step, and the view sleeps on the job thread, never the UI thread.
- Buildozer reads `p4a.branch` from the **`[app]`** section, not `[buildozer]`.
  In the wrong section it is ignored and the newest packer is cloned.
- lxml does not compile against Python 3.14, which python-for-android now
  builds ("no member named 'ma_version_tag' in 'PyDictObject'"). It is removed
  from `requirements`, and `app/xmlcompat.py` maps `lxml.etree` onto the
  standard module and adds the small `.xpath()` the deck loader uses.
- Decks store card numbers, not (set, number). Load only `card_db.xml` into the
  lookup, or set 3 cards replace base cards and every effect stops working.
- All shipped decks are SET3 cards that resolve to base-set numbers. The engine
  has no SET3 effect handlers, so play the base cards.
- Gradle refuses a package part that starts with a digit: `org.4queens.queens4`
  failed at `processDebugResources`. The domain is now `org.queens`.
- buildozer's `source.exclude_patterns` did not drop `app/_shot*.png`, so those
  screenshots went into the APK. They are out of git and in `.gitignore` now.
- A `ButtonBehavior` grabs the touch, and `ScrollView.on_touch_move` returns at
  once when `touch.grab_current` is not the scroll view. A list of such buttons
  therefore cannot scroll once a press lands. `app/kit` handles the drag itself.
- `ScrollView.scroll_y` is 1 at the top of the content, so a finger that moves
  up must lower it. A hand-written drag that adds `touch.dy` scrolls the list
  backwards.
- A phone cannot write the engine folder: it lives inside the APK. In packaged
  mode python-for-android does not set `sys.frozen`, so `game_assets` takes its
  dev path and every save raised `OSError` inside a Kivy clock callback, which
  swallowed it. The play looked fine and no quest ever counted.
  `storage.install_writable_paths()` is the fix; check that it ran (it prints
  one line) before blaming the quest hooks.
- Sound files need `wav,mp3` in `source.include_exts`, or buildozer leaves them
  out of the APK and every load returns None.
- A Unicode symbol is not art. U+25C6 drew as a box in the phone's fallback
  font, so the deck button looked like a broken image. Ship a small picture
  file instead of a glyph.
- `card_art/` sits beside the app folder and is not in the APK. A rule media
  path (`game_assets.card_art_path`) points at a file that does not exist on
  the phone, so the app builds its own small art in `assets/` (cards, mana, the
  cardback) with `tools/build_assets.py`.
- A `BaseScreen` footer panel with height 0 still draws its children. Give it
  `opacity = 0` as well when it is folded away.
- A Kivy layout waits for the next frame. A sheet filled in the same call that
  sized it lays its rows out at the old size, so a widget built before it is on
  screen keeps a squeezed list until something else forces a pass. Fill it
  after it is parented, and call `do_layout()` in the same call.
- `BoxLayout.minimum_width` counts the layout's own padding. Centring a strip
  by reading that width back feeds its own padding into the sum and pushes the
  content to one side. Sum the children instead.
- Kivy canvas instructions use the **parent's** coordinate space, not the
  widget's own origin: a particle burst drawn with `Rectangle(pos=(0, 0))`
  inside a widget at `x=143` landed at the parent's left edge. Move the burst
  overlay with the widget it decorates and pass `overlay.center`.
- A `ScrollView` moves its content with a canvas translation, so
  `to_window`/`to_widget` positions on a card inside the scrolling body do not
  match where it is drawn. A burst overlay placed in the same `AnchorLayout`
  wrapper as the face always starts on the face.
- In a `BoxLayout` tree, a child's `pos` is already in window coordinates
  (the top-bar chip sat at y 1519, the same as its bar). Do not add the
  parents' positions up; on the match screen `chip.x + chip.width / 2` is the
  centre to pass to the burst.
- A debug APK is signed with a debug keystore: Gradle 8 reads
  `$XDG_CONFIG_HOME/.android/debug.keystore` (`~/.config/.android/`), while older
  tools read `~/.android/debug.keystore`. The GitHub runner starts empty, so
  each build made a new key (cert SHA-256 `52:09:b0:0d:...:fe:75` is the one the
  repo pins), and the key went into the first path only after the workflow
  copied it to both. A phone refuses a package
  whose key changed, and a plain uninstall is not always enough: a clone in a
  dual-app or work-profile space keeps the package. Such a build needs the old
  copy removed from every space, then a reboot, then the install.

- **Card Backs shop + Android deck save fix**: `tools/build_assets.py`
  `cardbacks` writes all 58 card backs to `assets/cardbacks/<id>.jpg` from
  `../card_art/cardbacks` and `../card_art/cardback.png` (0.8 MB). The Store
  now links to a new `app/screens/cardbacks.py`: 56 backs sell for 1000 gold
  each (tap arms, second tap buys and equips), the default is owned, and
  Trivia Scholar stays a quest reward. `app/data.py` reads the desktop
  `unlockables_data.CARDBACKS` list and saves the choice through
  `save_equipped_cardback`; `CardbackButton` in the match draws the equipped
  back. Saving an SP deck on a phone did not show in the list because
  `engine/load_player_decks.py` read the shipped `engine/player_decks.xml`
  inside the APK instead of the app-private copy; `_parse_decks` now uses
  `game_assets.read_player_decks_xml()` for the default player file.

- **Trivia hub + first playable version (0.1.19, art crop 0.1.20)**: `engine/game/trivia/` is
  copied from the desktop rules; `app/trivia_data.py` wraps start, timers,
  rewards, progress and a phone `ArtQuizSession`. `tools/build_assets.py
  flats` writes `assets/flats/<n>.jpg` (139 cards, 12.9 MB). The hub
  (`app/screens/trivia_hub.py`) lists the 8 games with reward, status, recall
  category progress and difficulty/pool chips under Single Player → TRIVIA.
  `app/screens/trivia_puzzle.py` runs all 8 games in one screen: shared top
  panel with timer, typed input for games 1/3/4/5/7, 2-column checklist for
  recall, previous-card letter and chain checklist for game 4, 5 choice plates
  for game 2, QWERTY letter grid for hangman (vowels cost 2, 25 gold per card,
  ends on 6 wrong), Kivy texture crop for art quiz (34–50% crop, linear
  filtering, 640 px flats, no Pillow),
  and a 7-colour mana palette for game 8. Timers and rewards mirror the
  desktop (game 5 now also marks `card_text_quiz` so the Trivia Scholar reward
  unlocks). Back button closes a result sheet or returns to the hub.

## Crafting (Phase 9ak)

New shared engine files `crafting.py`, `crafting_loader.py` and
`crafting_data.json` add a Gifts crafting system to both desktop and the
phone. Materials are ordinary `inventory` items (`mat_base`, `mat_white`,
`mat_black`, `mat_pink`, `mat_green`, `mat_blue`), so the save format does
not change.

- Completed matches roll materials (Single Player uses the opponent's two
  colours; skirmish and online pick a random colour). A forfeit pays none.
- Quests with `material_rolls` pay extra material rolls on claim (14 daily,
  10 repeatable, 19 base quests). Key spins can pay a material roll too.
- The new Crafting screen (`Single Player` -> `CRAFTING`, `app/screens/crafting.py`)
  shows counts, the 15 recipes grouped by tier (Tier 2 unlocks at 10 Heroines
  at 33%, Tier 3 at 20 Heroines at 66%), a 2-for-1 colour swap and the held
  gifts for dismantling. Tap a recipe to craft 1; hold to craft the most you
  can. Tap a held gift to dismantle 1; hold to dismantle all.
- Icons come from `assets/materials/` (128 px, built with
  `python tools/build_assets.py materials`). Missing icons fall back to text.
- Match result sheet and quest rows show the materials.

## Next

1. Build the APK on GitHub Actions (0.1.12), then test on a 2020 phone: the
   loading screen logo and launcher icon, the Timeline Box turn banners, a
   question that comes up square, the numbered order row, the cardback plate
   and the deck power sheet, the power chip, the hand after a discard, quest
   counters after a match, music and effects.
2. The 8-slot Court Cup with real AI-vs-AI sims, once the two-seat AI driver
   exists. The player waits for it; no thread is needed.
3. A confirm step for large purchases; today the store arms a row instead.
4. Cosmetics screen: cardbacks, emoji, logos and tap effects are not sold or
   picked in the app yet. The Store sells packs only.
