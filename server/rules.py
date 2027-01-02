"""Authoritative game rules. No networking here, so it can be tested directly."""
import json
import random
from pathlib import Path

DATA = json.loads((Path(__file__).parent / "cards.json").read_text(encoding="utf-8"))


class RuleError(Exception):
    pass


LOOK_KEYS = ("skin", "face", "hair", "hair_colour", "beard", "hat", "hat_colour",
             "robe", "robe_colour", "staff", "pet", "colour")


def clean_look(raw):
    """Keep only known keys with small whole numbers; clients do the rest."""
    if not isinstance(raw, dict):
        return {}
    return {k: raw[k] for k in LOOK_KEYS if type(raw.get(k)) is int and 0 <= raw[k] < 64}


def clean_born(raw):
    """[year, month] or None. Only the age and birth month curses use it."""
    if isinstance(raw, list) and len(raw) == 2 and all(type(n) is int for n in raw) \
            and 1900 <= raw[0] <= 2100 and 1 <= raw[1] <= 12:
        return raw
    return None


class Player:
    def __init__(self, pid, name):
        self.pid, self.name = pid, name
        self.connected = True
        self.look = {}         # chosen in the client, only passed along
        self.born = None       # [year, month], never sent to anyone else
        self.reset()

    def reset(self):
        self.health = DATA["max_health"]
        self.mana = 0
        self.debt = 0          # mana owed: drink it or take it as damage
        self.hand = []
        self.artefacts = []
        self.effects = []      # spells lying in front of you: Freeze, Force Field, ...
        self.bills = []        # choices to make before the game goes on
        self.used = set()      # artefacts already used this turn
        self.peek = 0          # uid of a card seen on top of the draw pile
        self.alive = True
        self.team = self.pid


class Game:
    def __init__(self, data=DATA, rng=None):
        self.data = data
        self.defs = data["cards"]
        self.rng = rng or random.Random()
        self.players = []
        self.phase = "lobby"   # lobby | playing | over
        self.log = []
        self._next_uid = 0
        self._fx_n = 0
        self._pend_n = 0
        self.house = {"supply": data["mana_pool"], "react": 10, "return_mana": True, "teams": False}
        self._clear()

    def _clear(self):
        self.deck, self.discard_pile = [], []
        self.event = None
        self.pending = None    # the spell being cast, while others may react
        self.queue = []        # redirected damage waiting to be dealt
        self.rules = []        # Curses of Rules in play
        self.react = 10        # seconds that bystanders get to jump in
        self.turn = 0
        self.exchanges = 0
        self.supply = 0
        self.return_mana = True
        self.winner = ""
        self.fx = []           # recent happenings, for the client to animate

    # ---- lobby --------------------------------------------------------
    def add_player(self, name):
        if self.phase != "lobby":
            raise RuleError("A game is already running.")
        if len(self.players) >= 8:
            raise RuleError("The lobby is full.")
        pid = max((p.pid for p in self.players), default=0) + 1
        self.players.append(Player(pid, name))
        return pid

    def remove_player(self, pid):
        self.players = [p for p in self.players if p.pid != pid]

    @property
    def host(self):
        """Whoever has been here longest. A host who drops out of a match and returns gets it back."""
        return next((p.pid for p in self.players if p.connected), 0)

    def set_house(self, pid, msg):
        """The house rules as the host has them, so that everyone in the lobby can see them."""
        if pid != self.host:
            raise RuleError("Only the host can do that.")
        if self.phase != "lobby":
            raise RuleError("A game is already running.")
        new = {**self.house, **{k: msg[k] for k in self.house if k in msg}}
        self.house = {"supply": max(0, min(999, int(new["supply"]))),
                      "react": max(0, min(30, int(new["react"]))),
                      "return_mana": bool(new["return_mana"]), "teams": bool(new["teams"])}

    def start(self, supply=None, return_mana=True, teams=False, react=10):
        n = len(self.players)
        if self.phase != "lobby":
            raise RuleError("A game is already running.")
        if n < 2:
            raise RuleError("You need at least 2 wizards.")
        if teams and (n < 4 or n % 2):
            raise RuleError("Teams need an even number of 4 or more.")
        self._clear()
        self.supply = max(0, int(supply if supply is not None else self.data["mana_pool"]))
        self.return_mana = bool(return_mana)
        self.react = max(0, min(30, int(react)))
        for i, p in enumerate(self.players):
            p.reset()
            if teams:
                p.team = i % (n // 2) + 1
        for cid, d in self.defs.items():
            for _ in range(d["copies"]):
                self._next_uid += 1
                self.deck.append({"uid": self._next_uid, "id": cid})
        self.rng.shuffle(self.deck)
        self.phase = "playing"
        self.log = []
        for p in self.players:
            events = []
            while len(p.hand) < self.data["starting_hand"]:
                card = self._pop()
                if card is None:
                    break
                (events if self._def(card)["type"] == "event" else p.hand).append(card)
            self.discard_pile += events
        self.turn = self.rng.randrange(n)
        self._say(f"{self.current.name} goes first.")
        self._begin_turn()

    def to_lobby(self):
        if self.phase != "over":
            raise RuleError("The game is not over yet.")
        self.players = [p for p in self.players if p.connected]
        for p in self.players:
            p.reset()
        self._clear()
        self.phase = "lobby"
        self.log = []

    # ---- helpers ------------------------------------------------------
    @property
    def current(self):
        return self.players[self.turn]

    def player(self, pid):
        for p in self.players:
            if p.pid == pid:
                return p
        raise RuleError("No such wizard.")

    def _living(self, pid):
        p = self.player(pid)
        if not p.alive:
            raise RuleError("That wizard is already out.")
        return p

    def _alive(self):
        return [p for p in self.players if p.alive]

    def _after(self, p):
        """Everyone else still in the game, clockwise from p."""
        i = self.players.index(p)
        return [q for q in self.players[i + 1:] + self.players[:i] if q.alive]

    def _def(self, card):
        return self.defs[card["id"]]

    def _event(self, key):
        return self._def(self.event).get(key) if self.event else None

    def _worn(self, p, key, value=None):
        """The first equipped artefact with this property."""
        for card in p.artefacts:
            have = self._def(card).get(key)
            if have and (value is None or have == value):
                return card
        return None

    def _effect(self, p, key):
        return next((c for c in p.effects if self._def(c).get(key)), None)

    def _say(self, msg):
        self.log = (self.log + [msg])[-40:]

    def _fx(self, kind, **info):
        self._fx_n += 1
        self.fx = (self.fx + [{"n": self._fx_n, "k": kind, **info}])[-60:]

    def _note(self, p, text, tone):
        self._fx("note", pid=p.pid, text=text, tone=tone)

    def _toss(self, card):
        self.discard_pile.append({"uid": card["uid"], "id": card["id"]})

    def _toss_from(self, pile, card):
        pile.remove(card)
        self._toss(card)

    def _top_discard(self):
        """Events can't be held in a hand, so Magic Capture looks past them."""
        return next((c for c in reversed(self.discard_pile) if self._def(c)["type"] != "event"), None)

    def _refill(self):
        if not self.deck and self.discard_pile:
            self._say(f"The draw pile ran out: {len(self.discard_pile)} discarded cards are shuffled back in.")
            self._fx("shuffle", amount=len(self.discard_pile))
            self.deck, self.discard_pile = self.discard_pile, []
            self.rng.shuffle(self.deck)

    def _pop(self):
        self._refill()
        return self.deck.pop() if self.deck else None

    def hand_limit(self, p):
        return self.data["starting_hand"] + (self._event("hand_limit") or 0) \
            + sum(self._def(c).get("hand_limit", 0) for c in p.artefacts)

    def cost(self, d):
        storm = d.get("element") and self._event("storm") == d["element"]
        return d.get("cost", 0) + (1 if storm else 0)

    # ---- drawing and events -------------------------------------------
    def _draw_one(self, p):
        """Draw one non-event card, resolving any events on the way."""
        # Bounded so that a pile made only of events cannot loop forever.
        for _ in range(len(self.deck) + len(self.discard_pile) + 1):
            card = self._pop()
            if card is None:
                return
            if self._def(card)["type"] != "event":
                p.hand.append(card)
                return
            if self.event:
                self._toss(self.event)
            self.event = card
            self._fx("event", card=card["id"])
            self._say(f"EVENT: {self._def(card)['name']}! {self._def(card)['text']}")
            self._run_event(self._def(card))

    def _run_event(self, d):
        """The part of an event that happens at once. Lasting ones are looked up."""
        alive = self._alive()
        for p in alive:
            if d.get("visit"):
                p.bills.append({"k": "visit", "amount": d["visit"]})
            if d.get("transmute") and p.health > d["transmute"]:
                p.bills.append({"k": "transmute", "amount": d["transmute"]})
            if d.get("heal"):
                self._heal(p, d["heal"])
        if d.get("warp"):
            low = min(p.mana - p.debt for p in alive)
            poorest = [p for p in alive if p.mana - p.debt == low]
            for p in alive:
                if p in poorest:
                    self._lose_mana(p, d["warp"])
                else:
                    self._gain_mana(p, d["warp"])

    def _fill_hand(self, p):
        while len(p.hand) < self.hand_limit(p):
            before = len(p.hand)
            self._draw_one(p)
            if len(p.hand) == before:
                break

    # ---- turns --------------------------------------------------------
    def _begin_turn(self):
        self.exchanges = 0
        p = self.current
        p.used = set()
        for card in p.effects:
            if self._def(card).get("blind"):
                card["on"] = True
        self._say(f"{p.name}'s turn.")
        self._fx("turn", pid=p.pid)
        self._fill_hand(p)

    def _end_blind(self, p, every=False):
        for card in p.effects[:]:
            if self._def(card).get("blind") and (every or card.get("on")):
                self._toss_from(p.effects, card)

    def _advance(self):
        self._end_blind(self.current)
        while self._alive():
            self.turn = (self.turn + 1) % len(self.players)
            p = self.current
            for q in self.players:     # Force Fields last until their caster's turn
                for card in q.effects[:]:
                    if self._def(card).get("field") and card["by"] == p.pid:
                        self._toss_from(q.effects, card)
            if not p.alive:
                continue
            ice = self._effect(p, "freeze")
            if not ice:
                break
            self._toss_from(p.effects, ice)
            self._end_blind(p, every=True)
            self._say(f"{p.name} is frozen and misses a turn.")
            self._note(p, "FROZEN", "ice")
        self._begin_turn()

    # ---- mana, health and cards ---------------------------------------
    def _spend(self, p, amount):
        p.mana -= amount
        if self.return_mana:
            self.supply += amount

    def _gain_mana(self, p, amount):
        """Mana from the supply. It pays off a debt first."""
        amount = min(amount, self.supply)
        self.supply -= amount
        paid = min(p.debt, amount)
        p.debt -= paid
        if self.return_mana:
            self.supply += paid
        p.mana += amount - paid

    def _lose_mana(self, p, amount, sure=False):
        if not p.alive or amount <= 0:
            return
        if not sure and self._worn(p, "cap"):
            p.bills.append({"k": "mana", "amount": amount})
            return
        paid = min(p.mana, amount)
        self._fx("drain", pid=p.pid, amount=amount)
        self._spend(p, paid)
        p.debt += amount - paid
        if p.debt:
            self._say(f"{p.name} is {p.debt} mana short: drink or bleed.")

    def _heal(self, p, amount):
        if not p.alive:
            return
        healed = min(amount, self.data["max_health"] - p.health)
        p.health += healed
        self._fx("heal", pid=p.pid, amount=healed)

    def _hurt(self, p, amount, element, by, wish=False):
        """Damage from a card. The victim may still have a way out of it."""
        if not p.alive:
            return
        hit = {"k": "health", "amount": amount, "element": element, "by": by, "wish": wish}
        if amount > 0 and (self._worn(p, "cap") or self._event("focus")):
            p.bills.append(hit)
        else:
            self._land(p, hit)

    def _land(self, p, hit):
        amount = hit["amount"]
        attacker = next((q for q in self.players if q.pid == hit["by"]), None)
        if hit["wish"] and amount >= p.health and attacker and attacker.alive:
            self._say(f"{p.name}'s Last Wish strikes back!")
            self._note(p, "LAST WISH", "hex")
            self._hurt(attacker, amount, "curse", p.pid)
        self._say(f"{p.name} takes {amount} damage.")
        self._fx("hit", pid=p.pid, caster=hit["by"], amount=amount, element=hit["element"])
        self._damage(p, amount)
        if amount > 0 and self._event("leak"):
            self._lose_mana(p, amount)

    def _damage(self, p, amount):
        p.health = max(0, p.health - amount)
        if p.health == 0:
            self._eliminate(p, "was reduced to 0 health")

    def _eliminate(self, p, why):
        if not p.alive:
            return
        p.alive = False
        self._fx("out", pid=p.pid)
        self._say(f"{p.name} {why}.")
        for pile in (p.hand, p.artefacts, p.effects):
            while pile:
                self._toss_from(pile, pile[0])
        self._spend(p, p.mana)
        p.debt = 0
        p.bills = []
        for q in self.players:
            q.bills = [b for b in q.bills if b.get("from") != p.pid]
        if self.pending:
            for group in ("waiting", "watching"):
                self.pending[group].discard(p.pid)

    def _force_discard(self, p, count):
        """The victim picks. With an empty hand they lose 1 mana per card instead."""
        if p.alive and count:
            p.bills.append({"k": "discard", "amount": count})
            self._check_bills(p)

    def _check_bills(self, p):
        """Drop choices that cannot be made any more."""
        while p.bills:
            b = p.bills[0]
            if b["k"] == "discard" and not p.hand:
                p.bills.pop(0)
                self._lose_mana(p, b["amount"])
            elif b["k"] == "steal" and not self.player(b["from"]).hand:
                p.bills.pop(0)
            elif b["k"] == "transmute" and (p.health <= b["amount"] or self.supply <= 0):
                p.bills.pop(0)
            else:
                return

    def _take(self, p, uid):
        for card in p.hand:
            if card["uid"] == uid:
                return card
        raise RuleError("That card is not in your hand.")

    def _busy(self):
        return [p.pid for p in self.players if p.alive and (p.debt or p.bills)]

    def _settle(self):
        """Run after every action: resolve spells, check the winner, move turns."""
        if self.phase != "playing":
            return
        while True:
            for p in self.players:
                self._check_bills(p)
            if self.pending:
                for group in ("waiting", "watching"):
                    self.pending[group] = {pid for pid in self.pending[group]
                                           if self._can_react(self.player(pid))}
                if self.pending["waiting"] or self.pending["watching"]:
                    break
                self._resolve()
            elif self.queue and not self._busy():
                self._open_redirect(self.queue.pop(0))
            else:
                break
        alive = self._alive()
        if len({p.team for p in alive}) <= 1:
            self.phase = "over"
            if self.pending and self.pending["card"]:
                self._toss(self.pending["card"])
            self.pending, self.queue = None, []
            team = alive[0].team if alive else None
            self.winner = " & ".join(p.name for p in self.players if p.team == team) or "Nobody"
            for p in self.players:
                p.debt, p.bills = 0, []
            self._say(f"{self.winner} wins!")
            self._fx("win", pids=[p.pid for p in self.players if p.team == team])
        elif not self.current.alive and not self.pending and not self.queue:
            self._advance()
            self._settle()

    # ---- casting ------------------------------------------------------
    def _shielded(self, p, d):
        """Can this card not touch p at all?"""
        if d["type"] == "curse":
            return bool(self._worn(p, "curse_proof"))
        return bool(self._effect(p, "field"))

    def _cursed(self, d, caster):
        """Who a curse hits right now."""
        def age(p):
            return p.born[0] * 12 + p.born[1]
        test = {
            "older": lambda q: q.born and caster.born and age(q) < age(caster),
            "younger": lambda q: q.born and caster.born and age(q) > age(caster),
            "richer": lambda q: q is not caster and q.mana >= caster.mana,
            "even": lambda q: q.born and q.born[1] % 2 == 0,
            "odd": lambda q: q.born and q.born[1] % 2 == 1,
        }[d["who"]]
        return [q for q in [caster] + self._after(caster)
                if q.alive and test(q) and not self._shielded(q, d)]

    def _resisted(self, q, amount, element):
        return max(0, amount - (1 if self._worn(q, "resist", element) else 0))

    def _missing(self, p, d, card):
        """The kinds of card p would have to burn for d but does not have."""
        hand = [self._def(c) for c in p.hand if c is not card]
        short = [need for need in d.get("discard", [])
                 if not any(need in (h.get("element"), h["type"]) for h in hand)]
        scrolls = sum(1 for c in p.artefacts if self._def(c).get("wild"))
        return short if len(short) > scrolls else []

    def _can_chain(self, p, d):
        pend = self.pending
        return bool(pend and d.get("chain") and pend["card"] and pend["targets"] == [p.pid]
                    and self._def(pend["card"]).get("chain"))

    def _blocker(self, p, card):
        """Why p can't play this card now, or "". Mana is left out: you can always drink."""
        d, pend = self._def(card), self.pending
        in_reach = [q for q in self._alive() if not self._effect(q, "field")]
        if self._can_chain(p, d):
            return "" if any(q is not p for q in in_reach) else "There is nobody to pass it on to."
        if d["type"] == "defensive":
            if d.get("capture"):
                if not self._top_discard():
                    return "The discard pile is empty."
            elif d.get("annihilate"):
                if not (pend or self.event or self.rules
                        or any(q.artefacts or q.effects for q in self.players)):
                    return "There is nothing on the table to destroy."
            elif not pend or not any(pend["damage"].values()):
                return "There is no spell damage to defend against."
            elif d.get("last_wish") and pend["damage"].get(p.pid, 0) < p.health:
                return "This spell would not kill you."
            elif d.get("redirect") and not in_reach:
                return "There is nobody to redirect it to."
        else:
            if p is not self.current:
                return "It is not your turn."
            if pend or self.queue or self._busy():
                return "Wait until everyone has decided."
            if d["type"] == "offensive" and self._effect(p, "blind"):
                return "You are blinded: no attacks this turn."
            if d.get("unique") and any(a["id"] == card["id"] for a in p.artefacts):
                return f"You already have a {d['name']}."
            if d.get("target") in ("any", "two", "other") and not any(
                    q is not p or d["target"] != "other" for q in in_reach):
                return "There is nobody you can aim at."
        short = self._missing(p, d, card)
        if short:
            return f"Can't cover the cost: you need another {' and '.join(short)} card."
        return ""

    def _can_react(self, p):
        """Does p hold anything that could answer the spell on the table?"""
        pend = self.pending
        spell = self._def(pend["card"]) if pend["card"] else {}
        if spell.get("type") == "supporting" and spell.get("heal"):
            return False                      # heals just happen
        if spell.get("type") == "curse":      # only those it can hit are asked
            if self._shielded(p, spell) or (spell.get("who")
                                            and p not in self._cursed(spell, self.player(pend["caster"]))):
                return False
        for card in p.hand:
            d = self._def(card)
            chain = self._can_chain(p, d)
            if not chain and (d["type"] != "defensive" or d.get("capture")):
                continue      # Magic Capture works any time and answers nothing
            if not chain and p.mana + self.supply < d["cost"]:
                continue
            if not self._blocker(p, card):
                return True
        return False

    def _open(self, card, name, element, caster, targets, power, damage, **more):
        """Put a spell on the table and let people react to it."""
        self._pend_n += 1
        damage = {pid: n for pid, n in damage.items() if n > 0}
        waiting = {pid for pid in damage if pid != caster or not self.react}
        watching = {p.pid for p in self._alive()
                    if p.pid not in waiting and (p.pid != caster or p.pid in damage)}
        self.pending = {
            "n": self._pend_n, "card": card, "name": name, "element": element,
            "caster": caster,
            "targets": targets,        # everyone the spell touches
            "power": power,            # what Lightning passes on
            "damage": damage,          # pid -> health still to be lost
            "waiting": waiting,        # must answer
            "watching": watching if self.react else set(),   # may answer before time runs out
            "wishes": set(), "mirrors": [], **more}

    def _open_redirect(self, r):
        q = self.player(r["to"])
        if q.alive:
            self._open(None, "Redirected spell", r["element"], r["by"], [q.pid], r["amount"],
                       {q.pid: self._resisted(q, r["amount"], r["element"])})

    def expire(self, n):
        """Called by the server once the bystanders' time is up."""
        if self.phase == "playing" and self.pending and self.pending["n"] == n:
            self.pending["watching"].clear()
            self._settle()

    def _cast(self, p, card, d, chosen, text):
        element = d.get("element")
        targets, damage = [], {}
        if d["type"] == "curse":
            targets = [q.pid for q in self._cursed(d, p)] if d["target"] == "curse" else []
        else:
            boost = 0
            if element:
                boost = bool(self._worn(p, "boost", element)) + (self._event("storm") == element)
            near = []
            if d["target"] == "others":
                hit = self._after(p)
            elif d["target"] == "all":
                hit = self._after(p) + [p]
            else:
                hit = chosen
                if d.get("splash"):
                    ring = self._after(chosen[0])
                    near = [q for q in dict.fromkeys(ring[:1] + ring[-1:])]
            for group, base in ((hit, d.get("damage", 0)), (near, d.get("splash", 0))):
                for q in group:
                    if not self._shielded(q, d):
                        targets.append(q.pid)
                        damage[q.pid] = self._resisted(q, base + boost, element) if base else 0
            if d.get("recoil") and not self._shielded(p, d):
                damage[p.pid] = damage.get(p.pid, 0) + self._resisted(p, d["recoil"], element)
        self._open(card, d["name"], element, p.pid, targets,
                   (d.get("damage", 0) + boost) if d["type"] != "curse" else 0, damage, text=text)

    def _resolve(self):
        spell, self.pending = self.pending, None
        caster = self.player(spell["caster"])
        self.queue += spell["mirrors"]
        card = spell["card"]
        d = self._def(card) if card else {"type": "offensive"}
        if not d.get("rule"):
            self._fx("strike", pid=caster.pid, card=card["id"] if card else "",
                     element="heal" if d.get("heal") else "curse" if d["type"] == "curse" else spell["element"] or "",
                     targets=list(dict.fromkeys(spell["targets"] + list(spell["damage"]))))
        if d["type"] == "curse":
            return self._resolve_curse(card, d, caster, spell)
        for pid in dict.fromkeys(spell["targets"] + list(spell["damage"])):
            hurt = spell["damage"].get(pid, 0)
            if hurt or d.get("damage") or not card:
                self._hurt(self.player(pid), hurt, spell["element"], caster.pid, pid in spell["wishes"])
        kept = False
        for pid in spell["targets"]:
            p = self.player(pid)
            if not p.alive:
                continue
            if d.get("heal"):
                self._heal(p, d["heal"])
            self._lose_mana(p, d.get("lose_mana", 0))
            self._force_discard(p, d.get("discard_cards", 0))
            for key, word, tone in (("freeze", "FROZEN", "ice"), ("blind", "BLINDED", "volt"),
                                    ("field", "FORCE FIELD", "mana")):
                if d.get(key):
                    p.effects.append({**card, "by": caster.pid})
                    self._note(p, word, tone)
                    kept = True
            if p is caster or not caster.alive:
                continue
            if d.get("swap"):
                p.hand, caster.hand = caster.hand, p.hand
                self._note(p, "SWAPPED", "hex")
                self._say(f"{caster.name} and {p.name} swap hands.")
            elif d.get("steal") == "pick" and p.hand:
                caster.bills.append({"k": "steal", "amount": 1, "from": p.pid})
            elif d.get("steal") == "random" and p.hand:
                self._steal(caster, p, self.rng.choice(p.hand))
        if d.get("heal_self") and not self._shielded(caster, d):
            self._heal(caster, d["heal_self"])
        if card and not kept:
            self._toss(card)

    def _resolve_curse(self, card, d, caster, spell):
        if d.get("rule"):
            self.rules.append({**card, "by": caster.pid, "text": spell["text"]})
            self._say(f"New rule: {spell['text']}")
            return
        victims = self._cursed(d, caster)
        if not victims:
            self._say("The curse finds nobody.")
        for q in victims:
            if d.get("damage"):
                self._hurt(q, d["damage"], "curse", caster.pid)
            self._lose_mana(q, d.get("lose_mana", 0))
        self._toss(card)

    def _steal(self, thief, victim, card):
        victim.hand.remove(card)
        thief.hand.append(card)
        self._say(f"{thief.name} steals a card from {victim.name}.")
        self._note(victim, "STOLEN", "hex")

    def _require_turn(self, p):
        if p is not self.current:
            raise RuleError("It is not your turn.")
        if self.pending or self.queue:
            raise RuleError("Waiting for a reaction.")
        if self._busy():
            raise RuleError("Someone still has a choice to make.")

    # ---- actions ------------------------------------------------------
    def act(self, pid, msg):
        if self.phase != "playing":
            raise RuleError("No game is running.")
        p = self.player(pid)
        kind = msg.get("t")
        if kind == "tap_out":
            # You may tap out yourself, or remove someone who has disconnected.
            victim = self.player(msg.get("pid", pid))
            if victim is not p and victim.connected:
                raise RuleError("Only they can tap out.")
            self._eliminate(victim, "had Too Much Mana")
        elif not p.alive:
            raise RuleError("You are out of the game.")
        elif kind == "drink":
            self._drink(p)
        elif kind == "take_damage":
            if not p.debt:
                raise RuleError("You owe nothing.")
            amount, p.debt = p.debt, 0
            self._fx("bleed", pid=p.pid, amount=amount)
            self._damage(p, amount)
        elif kind == "answer":
            self._answer(p, msg)
        elif kind == "pass":
            self._pass(p)
        elif kind == "hold":
            if self.pending and p.pid in self.pending["watching"]:
                self.pending["watching"].remove(p.pid)
                self.pending["waiting"].add(p.pid)
        elif kind == "play":
            self._play(p, msg)
        elif kind == "report":
            self._report(p, msg)
        elif kind == "discard":
            self._require_turn(p)
            self._toss_from(p.hand, self._take(p, msg.get("card")))
            self._say(f"{p.name} discards a card.")
        elif kind == "exchange":
            self._require_turn(p)
            card = self._take(p, msg.get("card"))
            cost = self.exchanges + 1
            if p.mana < cost:
                raise RuleError(f"Exchanging costs {cost} mana.")
            self._spend(p, cost)
            self.exchanges += 1
            self._swap_out(p, card)
            self._say(f"{p.name} exchanges a card ({cost} mana).")
        elif kind == "use":
            self._use(p, msg)
        elif kind == "end":
            self._require_turn(p)
            self._advance()
        else:
            raise RuleError("Unknown action.")
        self._settle()

    def _swap_out(self, p, card):
        p.hand.remove(card)
        self._draw_one(p)
        self._toss(card)   # after drawing, so it can't come straight back

    def _drink(self, p):
        if self.supply <= 0:
            raise RuleError("The mana supply is empty.")
        elixir = self._effect(p, "sips")
        self._fx("drink", pid=p.pid, amount=2 if elixir else 1)
        self._gain_mana(p, 2 if elixir else 1)
        if elixir:
            elixir["left"] -= 1
            if elixir["left"] <= 0:
                self._toss_from(p.effects, elixir)
        if p.bills and p.bills[0]["k"] == "visit":
            p.bills.pop(0)

    def _answer(self, p, msg):
        """Settle the first open choice."""
        if not p.bills:
            raise RuleError("There is nothing to decide.")
        b, how = p.bills[0], msg.get("how")
        kind = b["k"]
        if kind == "discard":
            card = self._take(p, msg.get("card"))
            self._toss_from(p.hand, card)
            self._say(f"{p.name} has to discard a card.")
            b["amount"] -= 1
            if b["amount"] <= 0:
                p.bills.remove(b)
            return
        if kind == "steal":
            victim = self.player(b["from"])
            card = self._take(victim, msg.get("card"))
            p.bills.remove(b)
            self._steal(p, victim, card)
            return
        if kind == "transmute" and how == "trade":
            if self.supply <= 0 or p.health <= b["amount"]:
                raise RuleError("You can't trade right now.")
            p.bills.remove(b)      # one trade each
            self._fx("bleed", pid=p.pid, amount=b["amount"])
            self._damage(p, b["amount"])
            self._gain_mana(p, 1)
            return
        if how == "cap" and kind in ("health", "mana"):
            cap = self._worn(p, "cap")
            if not cap:
                raise RuleError("You have no Magic Cap.")
            p.bills.remove(b)
            self._toss_from(p.artefacts, cap)
            self._say(f"{p.name} loses a Magic Cap instead.")
            self._note(p, "MAGIC CAP", "mana")
            return
        if how == "mana" and kind == "health":
            if not self._event("focus"):
                raise RuleError("Mana Focus is over.")
            p.bills.remove(b)
            self._lose_mana(p, b["amount"])
            return
        if how != "take":
            raise RuleError("That is not a choice here.")
        p.bills.remove(b)
        if kind == "health":
            self._land(p, b)
        elif kind == "mana":
            self._lose_mana(p, b["amount"], sure=True)
        elif kind == "visit":
            self._lose_mana(p, b["amount"])

    def _report(self, p, msg):
        """A Curse of Rules is judged by the players, not by the game."""
        rule = next((r for r in self.rules if r["uid"] == msg.get("rule")), None)
        if not rule:
            raise RuleError("That rule is gone.")
        victim = self._living(msg.get("pid"))
        if self._shielded(victim, self._def(rule)):
            raise RuleError(f"{victim.name} is immune to curses.")
        self._say(f"{victim.name} broke a rule, says {p.name}: {rule['text']}")
        self._note(victim, "RULE BROKEN", "hex")
        self._lose_mana(victim, self._def(rule)["rule"])

    def _use(self, p, msg):
        """Artefacts with a once per turn action."""
        self._require_turn(p)
        item = next((c for c in p.artefacts if c["uid"] == msg.get("item")), None)
        if not item or not (self._def(item).get("glove") or self._def(item).get("peek")):
            raise RuleError("You can't use that.")
        if item["uid"] in p.used:
            raise RuleError("Only once per turn.")
        if self._def(item).get("glove"):
            card = self._take(p, msg.get("card"))
            p.used.add(item["uid"])
            self._swap_out(p, card)
        else:
            self._refill()
            if not self.deck:
                raise RuleError("There are no cards left to look at.")
            p.used.add(item["uid"])
            p.peek = self.deck[-1]["uid"]
        self._say(f"{p.name} uses {self._def(item)['name']}.")

    def _fuel(self, p, d, card, uids):
        """The cards given up to pay for d, checked but not yet discarded."""
        needs = d.get("discard", [])
        uids = uids if isinstance(uids, list) else []
        if len(uids) != len(needs) or len(set(uids)) != len(uids):
            raise RuleError(f"{d['name']} needs {len(needs)} other card(s) discarded.")
        found = []
        for need, uid in zip(needs, uids):
            scroll = next((c for c in p.artefacts if c["uid"] == uid and self._def(c).get("wild")), None)
            if scroll:
                found.append((p.artefacts, scroll))
                continue
            fuel = self._take(p, uid)
            fd = self._def(fuel)
            if fuel is card or need not in (fd.get("element"), fd["type"]):
                raise RuleError(f"That is not another {need} card.")
            found.append((p.hand, fuel))
        return found

    def _pay(self, p, card, d, fuel):
        self._spend(p, self.cost(d))
        p.hand.remove(card)
        for pile, c in fuel:
            self._toss_from(pile, c)

    def _play(self, p, msg):
        card = self._take(p, msg.get("card"))
        d = self._def(card)
        picks = msg.get("targets")
        picks = picks if isinstance(picks, list) else []
        if d["type"] == "defensive":
            return self._react(p, card, d, picks, msg)
        if d.get("chain") and self.pending and p.pid in self.pending["waiting"]:
            return self._chain(p, card, d, picks)
        self._require_turn(p)
        why = self._blocker(p, card)
        if why:
            raise RuleError(why)
        if p.mana < self.cost(d):
            raise RuleError(f"You need {self.cost(d)} mana.")

        chosen = []
        aim = d.get("target")
        if aim in ("any", "other", "two"):
            most = min(2, len(self._alive())) if aim == "two" else 1
            if not 1 <= len(picks) <= most or len(set(picks)) != len(picks):
                raise RuleError("Pick a wizard to aim at.")
            chosen = [self._living(pid) for pid in picks]
            for q in chosen:
                if aim == "other" and q is p:
                    raise RuleError("Pick someone else.")
                if self._shielded(q, d):
                    raise RuleError(f"{q.name} is behind a Force Field.")
        text = " ".join(str(msg.get("text", "")).split())[:60]
        if d.get("rule") and not text:
            raise RuleError("Write down your rule first.")

        self._pay(p, card, d, self._fuel(p, d, card, msg.get("fodder")))
        self._say(f"{p.name} plays {d['name']}" +
                  (" on " + " and ".join(q.name for q in chosen) if chosen else "") + ".")
        self._fx("play", pid=p.pid, card=card["id"])
        if d["type"] == "artefact":
            p.artefacts.append(card)
        elif d.get("sips"):
            p.effects.append({**card, "by": p.pid, "left": d["sips"]})
        elif d.get("redraw"):
            while p.hand:
                self._toss_from(p.hand, p.hand[0])
            self._toss(card)
            self._fill_hand(p)
        else:
            self._cast(p, card, d, chosen, text)

    # ---- reactions ----------------------------------------------------
    def _pass(self, p):
        for group in ("waiting", "watching"):
            if self.pending and p.pid in self.pending[group]:
                self.pending[group].remove(p.pid)
                return
        raise RuleError("Nothing to react to.")

    def _chain(self, p, card, d, picks):
        """Answer Lightning with Lightning: 1 more damage, on to someone else. No mana cost."""
        pend = self.pending
        if not pend["card"] or not self._def(pend["card"]).get("chain") or pend["targets"] != [p.pid]:
            raise RuleError("You can only pass on Lightning aimed at you.")
        q = self._living(picks[0] if picks else None)
        if q is p:
            raise RuleError("Pick someone else.")
        if self._shielded(q, d):
            raise RuleError(f"{q.name} is behind a Force Field.")
        self._toss_from(p.hand, card)
        power = pend["power"] + d["chain"]
        self._say(f"{p.name} passes the Lightning on to {q.name}!")
        self._fx("play", pid=p.pid, card=card["id"])
        self._note(p, "REDIRECTED", "volt")
        self._open(pend["card"], pend["name"], pend["element"], p.pid, [q.pid], power,
                   {q.pid: self._resisted(q, power, pend["element"])}, text="")
        self.pending["mirrors"] = pend["mirrors"]

    def _react(self, p, card, d, picks, msg):
        """Defensive cards. Capture and Annihilation also work outside a reaction."""
        pend = self.pending
        if p.mana < d["cost"]:
            raise RuleError(f"You need {d['cost']} mana. Drink up!")
        guard = None
        if not (d.get("capture") or d.get("annihilate")):
            if not pend or p.pid not in pend["waiting"] | pend["watching"]:
                raise RuleError("There is no spell to defend against.")
            guard = p if d.get("last_wish") else self._living(msg.get("guard"))
            if not pend["damage"].get(guard.pid):
                raise RuleError(f"{guard.name} is not about to take spell damage.")
            if d.get("last_wish") and pend["damage"][p.pid] < p.health:
                raise RuleError("That spell would not kill you.")
        goal = None
        if d.get("redirect"):
            goal = self._living(picks[0] if picks else None)
            if self._effect(goal, "field"):
                raise RuleError(f"{goal.name} is behind a Force Field.")
        doomed = self._find(msg.get("aim")) if d.get("annihilate") else None
        if d.get("capture") and not self._top_discard():
            raise RuleError("The discard pile is empty.")
        fuel = self._fuel(p, d, card, msg.get("fodder"))
        if doomed and any(c["uid"] == doomed[1] for _, c in fuel):
            raise RuleError("You can't burn the card you are destroying.")

        prize = self._top_discard() if d.get("capture") else None   # before our own cards land on it
        if prize:
            self.discard_pile.remove(prize)
        self._pay(p, card, d, fuel)
        self._toss(card)
        self._fx("play", pid=p.pid, card=card["id"])
        if prize:
            p.hand.append(prize)
            self._say(f"{p.name} captures {self._def(prize)['name']}.")
        elif doomed:
            self._say(f"{p.name} annihilates {doomed[0]}!")
            doomed[2]()
        elif d.get("last_wish"):
            pend["wishes"].add(p.pid)
            self._say(f"{p.name} makes a Last Wish.")
        else:
            taken = min(d.get("prevent") or d["redirect"], pend["damage"][guard.pid])
            pend["damage"][guard.pid] -= taken
            pend["power"] = max(0, pend["power"] - taken)
            self._fx("shield", pid=guard.pid)
            who = "" if guard is p else f" for {guard.name}"
            if goal:
                pend["mirrors"].append({"to": goal.pid, "by": p.pid, "amount": taken,
                                        "element": pend["element"]})
                self._say(f"{p.name} mirrors {taken} damage{who} to {goal.name}.")
            else:
                self._say(f"{p.name} raises {d['name']}{who}.")
            if not pend["damage"][guard.pid]:
                pend["waiting"].discard(guard.pid)

    def _find(self, aim):
        """A card in play: (name, uid, how to remove it)."""
        if aim == "spell" and self.pending:
            card = self.pending["card"]

            def fizzle():
                self.pending = None
                if card:
                    self._toss(card)
                self._fx("fizzle")
            return self.pending["name"], card["uid"] if card else 0, fizzle
        if self.event and self.event["uid"] == aim:
            def calm():
                self._toss(self.event)
                self.event = None
            return self._def(self.event)["name"], aim, calm
        for pile in [self.rules] + [x for p in self.players for x in (p.artefacts, p.effects)]:
            for card in pile:
                if card["uid"] == aim:
                    return self._def(card)["name"], aim, lambda p=pile, c=card: self._toss_from(p, c)
        raise RuleError("Pick a card that is in play.")

    # ---- views --------------------------------------------------------
    def _bill_view(self, p):
        if not p.bills:
            return None
        b = p.bills[0]
        return {"k": b["k"], "amount": b["amount"],
                "cap": b["k"] in ("health", "mana") and bool(self._worn(p, "cap")),
                "focus": b["k"] == "health" and bool(self._event("focus"))}

    def view(self, pid):
        """What one player is allowed to see."""
        def mine(card):
            return {"uid": card["uid"], "id": card["id"],
                    "why": self._blocker(me, card) if self.phase == "playing" and me.alive else ""}
        me = next((p for p in self.players if p.pid == pid), None)
        pend = None
        if self.pending:
            q = self.pending
            pend = {"n": q["n"], "name": q["name"], "card": q["card"]["id"] if q["card"] else "",
                    "caster": q["caster"], "targets": q["targets"],
                    "damage": [{"pid": k, "amount": v} for k, v in q["damage"].items() if v],
                    "waiting": sorted(q["waiting"]), "watching": sorted(q["watching"])}
        offer = []
        if me and me.bills and me.bills[0]["k"] == "steal":
            offer = self.player(me.bills[0]["from"]).hand
        top = self.deck[-1] if self.deck else None
        teams = len({q.team for q in self.players}) < len(self.players)

        def shown(card):
            return {"uid": card["uid"], "id": card["id"]}
        return {
            "t": "state", "phase": self.phase, "you": pid, "host": self.host, "house": self.house,
            "turn": self.current.pid if self.phase == "playing" else 0,
            "supply": self.supply, "deck": len(self.deck), "react": self.react,
            "event": self.event, "pending": pend, "winner": self.winner,
            "exchange_cost": self.exchanges + 1,
            "hand": [mine(c) for c in me.hand] if me else [],
            "bill": self._bill_view(me) if me else None,
            "offer": offer,
            "peek": top["id"] if me and me.alive and top and me.peek == top["uid"] else "",
            "rules": [{**shown(r), "text": r["text"], "by": r["by"]} for r in self.rules],
            "busy": self._busy(),
            "log": self.log[-12:],
            "fx": self.fx, "fx_n": self._fx_n,
            "players": [{
                "pid": p.pid, "name": p.name, "look": p.look, "health": p.health, "mana": p.mana,
                "debt": p.debt, "cards": len(p.hand), "alive": p.alive,
                "team": p.team if teams else 0,
                "connected": p.connected,
                "artefacts": [{**shown(a), "used": a["uid"] in p.used} for a in p.artefacts],
                "effects": [shown(e) for e in p.effects],
                "limit": self.hand_limit(p),
            } for p in self.players],
        }
