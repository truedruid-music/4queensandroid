from datetime import datetime
import os


class MatchGameLogger:
    """Persist and format an in-match action log for the current replay.

    Entries are stored as structured dicts (``{"actor", "phase", "message"}``)
    so the formatted text can be re-rendered with a perspective-aware actor
    label (e.g. seat 2 swaps ``USER`` and ``OP`` so the on-screen log reads
    from the local player's point of view). The replay file is always
    written in engine POV (seat 1) so existing replay tooling keeps working.
    """

    # Cached seat-swap table. Anything outside this map is left untouched.
    _SEAT_SWAP = {1: {"USER": "USER", "OP": "OP"},
                  2: {"USER": "OP",   "OP": "USER"}}

    def __init__(self, replay_dir=None):
        root_dir = os.path.dirname(os.path.abspath(__file__))
        self.replay_dir = replay_dir or os.path.join(root_dir, "replay")
        self.listeners = []
        self.reset()

    def reset(self):
        os.makedirs(self.replay_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.replay_path = os.path.join(self.replay_dir, f"match_log_{timestamp}.txt")
        self.entries_by_turn = {}
        self.turn_order = []
        self._persist()
        self._notify_listeners()

    def add_listener(self, listener_fn):
        if callable(listener_fn) and listener_fn not in self.listeners:
            self.listeners.append(listener_fn)

    def remove_listener(self, listener_fn):
        if listener_fn in self.listeners:
            self.listeners.remove(listener_fn)

    @staticmethod
    def _format_actor_for_seat(actor, seat):
        """Return the actor label as it should appear in the rendered text
        for the given seat. Only ``"USER"`` and ``"OP"`` are swapped; any
        other value (None, custom name, ...) is returned unchanged.
        """
        if actor is None:
            return None
        text = str(actor)
        if seat not in MatchGameLogger._SEAT_SWAP:
            return text
        return MatchGameLogger._SEAT_SWAP[seat].get(text, text)

    def log(self, message, *, turn=0, actor=None, phase=None):
        turn_key = max(0, int(turn or 0))
        # Structured storage: keep the raw pieces so we can re-render with
        # any seat later (or hand them off across the network).
        entry = {"actor": actor, "phase": phase, "message": message}
        self._append_structured(turn_key, entry)
        self._persist()
        self._notify_listeners()
        return self._format_entry(entry, turn_key, seat=1)

    def _format_entry(self, entry, turn_key, *, seat=1):
        """Render a single structured entry to a displayable line."""
        turn_stamp = "[Setup]" if turn_key <= 0 else f"[Turn {turn_key}]"
        actor_label = self._format_actor_for_seat(entry.get("actor"), seat)
        phase_label = entry.get("phase") or ""
        if phase_label:
            phase_label = str(phase_label).replace("_", " ")

        prefix_bits = []
        if actor_label:
            prefix_bits.append(actor_label)
        if phase_label:
            prefix_bits.append(phase_label)
        prefix = f"{' | '.join(prefix_bits)}: " if prefix_bits else ""
        return f"{turn_stamp} {prefix}{entry.get('message', '')}"

    def get_formatted_text(self, seat=1):
        sections = []
        for turn_key in sorted(self.turn_order):
            heading = "Setup" if turn_key <= 0 else f"Turn {turn_key}"
            sections.append(heading)
            sections.append("-" * len(heading))
            for entry in self.entries_by_turn.get(turn_key, []):
                sections.append(self._format_entry(entry, turn_key, seat=seat))
            sections.append("")
        return "\n".join(sections).strip()

    def get_replay_path(self):
        return self.replay_path

    def to_serializable(self):
        """Return a list of structured entry dicts suitable for JSON / snapshot transport.

        Each entry preserves the raw ``actor``/``phase``/``message`` pieces so
        the receiving client can re-render in its own seat. ``turn`` is kept
        as a top-level field on each dict for snapshot transport.
        """
        entries = []
        for turn_key in sorted(self.turn_order):
            for entry in self.entries_by_turn.get(turn_key, []):
                entries.append({
                    "turn": turn_key,
                    "actor": entry.get("actor"),
                    "phase": entry.get("phase"),
                    "message": entry.get("message", ""),
                })
        return entries

    def load_from_serializable(self, entries):
        """Rebuild logger state from a list of entry dicts produced by to_serializable().

        Accepts both the new structured format (``actor``/``phase``/``message``)
        and the legacy text-only format (``text``) for backward compatibility
        with replay files or older snapshots in the wild.
        """
        self.entries_by_turn = {}
        self.turn_order = []
        for entry in entries or []:
            turn_key = int(entry.get("turn", 0))
            if "message" in entry or "actor" in entry or "phase" in entry:
                # New structured format
                self._append_structured(turn_key, {
                    "actor": entry.get("actor"),
                    "phase": entry.get("phase"),
                    "message": entry.get("message", ""),
                })
            else:
                # Legacy text-only format - recover the actor token from the
                # text prefix so seat-aware rendering still works.
                text = entry.get("text", "")
                recovered_actor, recovered_phase, message = self._recover_legacy_entry(text)
                self._append_structured(turn_key, {
                    "actor": recovered_actor,
                    "phase": recovered_phase,
                    "message": message,
                })
        self._persist()
        self._notify_listeners()

    @staticmethod
    def _recover_legacy_entry(text):
        """Best-effort recovery of (actor, phase, message) from a legacy text line.

        Format: ``[Turn N] ACTOR | PHASE: message`` or ``[Setup] ACTOR: msg``
        Returns ``(None, None, text)`` if no recognizable prefix is found.
        """
        if not text:
            return None, None, ""
        stripped = text
        if stripped.startswith("["):
            rb = stripped.find("]")
            if rb != -1:
                stripped = stripped[rb + 1:].lstrip()
        if not stripped:
            return None, None, text
        if ":" not in stripped:
            return None, None, text
        head, _, message = stripped.partition(":")
        head = head.strip()
        if "|" in head:
            actor_part, _, phase_part = head.partition("|")
            return (actor_part.strip() or None, phase_part.strip() or None, message.strip())
        return (head or None, None, message.strip())

    def _append_structured(self, turn_key, entry):
        if turn_key not in self.entries_by_turn:
            self.entries_by_turn[turn_key] = []
            self.turn_order.append(turn_key)
        self.entries_by_turn[turn_key].append(entry)

    def _persist(self):
        # Replay files are always written in engine POV (seat=1) so the
        # canonical record is stable across seat changes / replays.
        with open(self.replay_path, "w", encoding="utf-8") as replay_file:
            replay_file.write(self.get_formatted_text(seat=1))

    def _notify_listeners(self):
        for listener_fn in list(self.listeners):
            try:
                listener_fn(self)
            except Exception:
                continue