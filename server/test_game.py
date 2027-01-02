import asyncio
import gzip
import json
import random
import tempfile
import unittest
from pathlib import Path

import server
from rules import DATA, Game, RuleError, clean_born, clean_look
from websocket import Socket


def new_game(n=2, **kw):
    g = Game(rng=random.Random(1))
    for i in range(n):
        g.add_player(f"p{i}")
    g.start(**kw)
    return g


def give(g, p, *ids):
    cards = []
    for cid in ids:
        g._next_uid += 1
        cards.append({"uid": g._next_uid, "id": cid})
    p.hand = cards
    return cards


def others(g):
    return [p for p in g.players if p is not g.current]


def cast(g, p, ids, targets=(), mana=20, **more):
    """p plays the first of ids, burning the rest."""
    cards = give(g, p, *ids)
    p.mana = mana
    g.act(p.pid, {"t": "play", "card": cards[0]["uid"], "fodder": [c["uid"] for c in cards[1:]],
                  "targets": [t.pid for t in targets], **more})


def finish(g):
    """Everyone lets the spell through."""
    while g.pending:
        for p in g.players:
            if g.pending and p.pid in g.pending["waiting"] | g.pending["watching"]:
                g.act(p.pid, {"t": "pass"})


def wear(g, p, cid):
    g._next_uid += 1
    p.artefacts.append({"uid": g._next_uid, "id": cid})


def health(g):
    """From the current player on, clockwise."""
    return [p.health for p in [g.current] + g._after(g.current)]


class Rules(unittest.TestCase):
    def setUp(self):
        self.g = self.table(4)

    def table(self, n, **kw):
        g = new_game(n, **kw)
        g.event = None
        for p in g.players:
            p.mana = p.debt = 0
            p.bills = []
            p.health = 10
        self.ps = [g.current] + g._after(g.current)
        return g

    def test_start(self):
        g = new_game(4)
        for p in g.players:
            self.assertEqual(len(p.hand), g.hand_limit(p) if p is g.current else 5)
            self.assertNotIn("event", [g._def(c)["type"] for c in p.hand])

    def test_deck_matches_the_sheet(self):
        self.assertEqual(len(DATA["cards"]), 57)
        self.assertEqual(sum(d["copies"] for d in DATA["cards"].values()), 153)

    def test_shield_and_waiting(self):
        g, (a, b, c, d) = self.g, self.ps
        shield, = give(g, c, "shield")           # a bystander may protect someone else
        cast(g, a, ["fireball", "arrow"], [b])
        with self.assertRaises(RuleError):
            g.act(a.pid, {"t": "end"})
        c.mana = 2
        g.act(c.pid, {"t": "play", "card": shield["uid"], "guard": b.pid})
        finish(g)
        self.assertEqual((b.health, c.mana, a.mana), (10, 0, 19))

    def test_fodder(self):
        g, (a, b, *_) = self.g, self.ps
        for burn in ([], ["heal"], ["icebolt"]):
            with self.assertRaises(RuleError):
                cast(g, a, ["fireball"] + burn, [b])
            self.assertEqual((a.mana, len(a.hand)), (20, 1 + len(burn)))
        cast(g, a, ["armageddon", "arrow", "icebolt", "lightning"])
        finish(g)
        self.assertEqual(health(g), [7, 7, 7, 7])

    def test_scroll_replaces_a_card(self):
        g, (a, b, *_) = self.g, self.ps
        wear(g, a, "scroll")
        ball, = give(g, a, "fireball")
        a.mana = 1
        g.act(a.pid, {"t": "play", "card": ball["uid"], "fodder": [a.artefacts[0]["uid"]], "targets": [b.pid]})
        finish(g)
        self.assertEqual((b.health, a.artefacts), (8, []))

    def test_neighbours(self):
        g, (a, b, c, d) = self.g, self.ps
        cast(g, a, ["meteor", "arrow"], [c])
        finish(g)
        self.assertEqual(health(g), [10, 9, 8, 9])
        g = self.table(2)
        cast(g, g.current, ["meteor", "arrow"], [self.ps[1]])   # with two, you are the neighbour
        finish(g)
        self.assertEqual(health(g), [9, 8])

    def test_gear_and_storms(self):
        g, (a, b, *_) = self.g, self.ps
        wear(g, a, "wildfire")
        wear(g, b, "tiara")
        g.event = {"uid": 9999, "id": "firestorm"}
        cast(g, a, ["arrow"], [b], mana=2)
        finish(g)
        self.assertEqual((b.health, a.mana), (8, 0))
        with self.assertRaises(RuleError):
            cast(g, a, ["arrow"], [b], mana=1)

    def test_ice_bolt_makes_you_discard(self):
        g, (a, b, c, d) = self.g, self.ps
        cast(g, a, ["icebolt"], [b])
        finish(g)
        self.assertEqual(g.view(b.pid)["bill"]["k"], "discard")
        with self.assertRaises(RuleError):
            g.act(a.pid, {"t": "end"})
        g.act(b.pid, {"t": "answer", "card": b.hand[2]["uid"]})
        self.assertEqual((b.health, len(b.hand), b.bills), (9, 4, []))
        b.hand, b.mana = [], 0
        cast(g, a, ["paralyse", "odd"], [b])
        finish(g)
        self.assertEqual((b.health, b.debt), (7, 2))

    def test_boomerang_and_vampire(self):
        g, (a, b, *_) = self.g, self.ps
        cast(g, a, ["boomerang"], [b])
        finish(g)
        self.assertEqual(health(g)[:2], [9, 7])
        cast(g, a, ["vampiric", "heal"], [b])
        finish(g)
        self.assertEqual(health(g)[:2], [10, 5])

    def test_freeze(self):
        g, (a, b, c, d) = self.g, self.ps
        cast(g, a, ["freeze", "icebolt"], [b])
        finish(g)
        self.assertEqual(b.effects[0]["id"], "freeze")
        g.act(a.pid, {"t": "end"})
        self.assertIs(g.current, c)
        self.assertEqual(b.effects, [])

    def test_blinding_flash(self):
        g, (a, b, c, d) = self.g, self.ps
        cast(g, a, ["flash", "arc"], [b])
        finish(g)
        g.act(a.pid, {"t": "end"})
        g.event, b.bills, b.debt = None, [], 0
        for p in g.players:
            p.bills, p.debt = [], 0
        with self.assertRaisesRegex(RuleError, "blinded"):
            cast(g, b, ["arrow"], [c])
        g.act(b.pid, {"t": "end"})
        self.assertEqual(b.effects, [])

    def test_lightning_chain(self):
        g, (a, b, c, d) = self.g, self.ps
        for p in (b, c):
            give(g, p, "lightning")
        cast(g, a, ["lightning"], [b])
        g.act(b.pid, {"t": "play", "card": b.hand[0]["uid"], "targets": [c.pid]})
        g.act(c.pid, {"t": "play", "card": c.hand[0]["uid"], "targets": [a.pid]})
        finish(g)
        self.assertEqual(health(g), [6, 10, 10, 10])

    def test_mirror(self):
        g, (a, b, c, d) = self.g, self.ps
        mirror, fuel = give(g, b, "mirror", "shield")
        b.mana = 2
        bolt, _ = give(g, a, "boomerang", "shield")
        c.hand, d.hand = [], []
        a.mana = 9
        g.act(a.pid, {"t": "play", "card": bolt["uid"], "targets": [b.pid]})
        g.act(b.pid, {"t": "play", "card": mirror["uid"], "fodder": [fuel["uid"]], "guard": b.pid,
                      "targets": [a.pid]})
        g.act(a.pid, {"t": "pass"})              # the caster could shield the recoil
        self.assertEqual(b.health, 9)            # nothing left to react with, so it landed
        self.assertEqual(g.pending["name"], "Redirected spell")
        finish(g)
        self.assertEqual(health(g)[:2], [7, 9])

    def test_bunny_and_last_wish(self):
        g, (a, b, c, d) = self.g, self.ps
        bunny, ice = give(g, b, "bunny", "icebolt")
        cast(g, a, ["boomerang"], [b])
        g.act(b.pid, {"t": "play", "card": bunny["uid"], "fodder": [ice["uid"]], "guard": b.pid})
        finish(g)
        self.assertEqual(b.health, 10)
        wish, = give(g, b, "wish")
        b.mana = 3
        b.health = 1
        cast(g, a, ["lightning"], [b])
        g.act(b.pid, {"t": "play", "card": wish["uid"]})
        finish(g)
        self.assertEqual((b.alive, a.health), (False, 7))

    def test_capture_and_annihilate(self):
        g, (a, b, c, d) = self.g, self.ps
        g.discard_pile.append({"uid": 5000, "id": "armageddon"})
        capture, fuel = give(g, c, "capture", "shield")
        c.mana = 1
        g.act(c.pid, {"t": "play", "card": capture["uid"], "fodder": [fuel["uid"]]})
        self.assertEqual([x["uid"] for x in c.hand], [5000])
        nuke, fuel = give(g, c, "annihilate", "arrow")
        c.mana = 4
        cast(g, a, ["fireball", "arrow"], [b])
        g.act(c.pid, {"t": "play", "card": nuke["uid"], "fodder": [fuel["uid"]], "aim": "spell"})
        self.assertEqual((g.pending, b.health), (None, 10))
        wear(g, a, "tesla")
        nuke, fuel = give(g, d, "annihilate", "arrow")
        d.mana = 4
        g.act(d.pid, {"t": "play", "card": nuke["uid"], "fodder": [fuel["uid"]], "aim": a.artefacts[0]["uid"]})
        self.assertEqual(a.artefacts, [])

    def test_hands(self):
        g, (a, b, c, d) = self.g, self.ps
        theirs = b.hand[:]
        cast(g, a, ["exchange", "arc"], [b])
        finish(g)
        self.assertEqual((a.hand, b.hand), (theirs, []))
        give(g, c, "arrow", "bunny")
        cast(g, a, ["hand"], [c])
        finish(g)
        self.assertEqual(g.view(a.pid)["offer"], c.hand)
        self.assertEqual(g.view(b.pid)["offer"], [])
        g.act(a.pid, {"t": "answer", "card": c.hand[1]["uid"]})
        self.assertEqual([x["id"] for x in a.hand + c.hand], ["bunny", "arrow"])
        cast(g, a, ["grasp", "odd"], [c])
        finish(g)
        self.assertEqual([x["id"] for x in a.hand], ["arrow"])
        g.deck = [{"uid": 7000 + i, "id": "heal"} for i in range(9)]
        cast(g, a, ["shift", "heal"])
        self.assertEqual(len(a.hand), 5)

    def test_force_field(self):
        g, (a, b, c, d) = self.g, self.ps
        cast(g, a, ["field", "shield"], [b])
        finish(g)
        with self.assertRaises(RuleError):
            cast(g, a, ["arrow"], [b])
        cast(g, a, ["explosion", "arrow"])
        finish(g)
        self.assertEqual(health(g), [10, 10, 8, 8])
        for p in g.players:
            g.deck = [{"uid": 7000 + i, "id": "heal"} for i in range(9)]
            g.act(g.current.pid, {"t": "end"})
        self.assertEqual(b.effects, [])

    def test_elixir(self):
        g, (a, *_) = self.g, self.ps
        cast(g, a, ["elixir", "heal"], mana=0)
        g.act(a.pid, {"t": "drink"})
        g.act(a.pid, {"t": "drink"})
        self.assertEqual((a.mana, a.effects), (3, []))

    def test_curses(self):
        g, (a, b, c, d) = self.g, self.ps
        for p, born in zip(self.ps, ([1995, 6], [1990, 1], [1995, 5], None)):
            p.born = born
        cast(g, a, ["elder"])
        finish(g)
        self.assertEqual([p.debt for p in self.ps], [0, 3, 3, 0])
        for p in self.ps:
            p.debt = 0
        cast(g, a, ["odd"])
        finish(g)
        self.assertEqual(health(g), [10, 7, 7, 10])
        wear(g, a, "armor")
        cast(g, a, ["even"])
        finish(g)
        c.mana = 5
        cast(g, a, ["vigour"], mana=5)
        finish(g)
        self.assertEqual(health(g), [10, 7, 4, 10])
        self.assertNotIn("born", json.dumps(g.view(b.pid)))

    def test_curse_of_rules(self):
        g, (a, b, *_) = self.g, self.ps
        with self.assertRaises(RuleError):
            cast(g, a, ["rules"])
        cast(g, a, ["rules"], text=" No  swearing ")
        finish(g)
        rule, = g.view(b.pid)["rules"]
        self.assertEqual(rule["text"], "No swearing")
        g.act(b.pid, {"t": "report", "rule": rule["uid"], "pid": a.pid})
        self.assertEqual(a.mana, 17)

    def test_cap(self):
        g, (a, b, *_) = self.g, self.ps
        wear(g, b, "cap")
        cast(g, a, ["implosion", "odd"], [b])
        finish(g)
        g.act(b.pid, {"t": "answer", "how": "cap"})
        g._settle()
        self.assertEqual((b.health, b.artefacts), (10, []))
        g.act(b.pid, {"t": "answer", "how": "take"})
        self.assertEqual(b.debt, 2)

    def test_glove_and_mirror(self):
        g, (a, *_) = self.g, self.ps
        wear(g, a, "glove")
        wear(g, a, "scry")
        g.deck = [{"uid": 7000 + i, "id": "heal"} for i in range(9)]
        old, = give(g, a, "arrow")
        g.act(a.pid, {"t": "use", "item": a.artefacts[0]["uid"], "card": old["uid"]})
        self.assertEqual(a.hand[0]["id"], "heal")
        g.act(a.pid, {"t": "use", "item": a.artefacts[1]["uid"]})
        self.assertEqual([g.view(p.pid)["peek"] for p in self.ps], ["heal", "", "", ""])
        with self.assertRaises(RuleError):
            g.act(a.pid, {"t": "use", "item": a.artefacts[1]["uid"]})

    def draw_event(self, g, cid):
        g.deck = [{"uid": 9000, "id": "heal"}, {"uid": 9001, "id": cid}]
        g._draw_one(g.current)

    def test_events(self):
        g, (a, b, c, d) = self.g, self.ps
        self.draw_event(g, "archmage")
        g.act(a.pid, {"t": "drink"})
        g.act(b.pid, {"t": "answer", "how": "take"})
        self.assertEqual((a.mana, a.bills, b.debt), (1, [], 2))
        g = self.table(3)
        self.ps[0].mana, self.ps[1].mana = 2, 1
        self.draw_event(g, "warp")
        self.assertEqual([p.mana for p in self.ps], [3, 2, 0])
        self.assertEqual(self.ps[2].debt, 1)
        g = self.table(2)
        a, b = self.ps
        self.draw_event(g, "transmute")
        g.act(a.pid, {"t": "answer", "how": "trade"})
        with self.assertRaises(RuleError):
            g.act(a.pid, {"t": "answer", "how": "trade"})
        self.assertEqual((a.health, a.mana, a.bills), (8, 1, []))
        a.health = 5
        self.draw_event(g, "blessing")
        self.assertEqual((a.health, b.health), (7, 10))

    def test_focus_and_leak(self):
        g, (a, b, *_) = self.g, self.ps
        self.draw_event(g, "focus")
        cast(g, a, ["lightning"], [b])
        finish(g)
        g.act(b.pid, {"t": "answer", "how": "mana"})
        self.assertEqual((b.health, b.debt), (10, 2))
        b.debt = 0
        self.draw_event(g, "notenough")
        cast(g, a, ["lightning"], [b])
        finish(g)
        self.assertEqual((b.health, b.debt), (8, 2))

    def test_timer(self):
        g, (a, b, c, d) = self.g, self.ps
        for p in (b, c):
            give(g, p, "annihilate", "arrow")
        cast(g, a, ["hand"], [d])
        self.assertEqual(g.pending["watching"], {b.pid, c.pid})
        g.act(b.pid, {"t": "hold"})
        g.expire(g.pending["n"])
        self.assertEqual(g.pending["waiting"], {b.pid})
        g.act(b.pid, {"t": "pass"})
        self.assertIsNone(g.pending)

    def test_only_asked_with_a_usable_reaction(self):
        g, (a, b, c, d) = self.g, self.ps
        g.return_mana = False

        def asked(*hands, mana=0, supply=50, spell=("lightning",), at=(b,)):
            for p in (b, c, d):
                p.hand, p.mana, p.health = [], mana, 10
            for p, hand in zip((b, c, d), hands):
                give(g, p, *hand)
            g.pending, g.supply = None, supply
            g._settle()
            cast(g, a, list(spell), at)
            return [p for p in (b, c, d) if g.pending and p.pid in g.pending["waiting"] | g.pending["watching"]]

        self.assertEqual(asked(["heal", "arrow"], ["shield"]), [c])
        self.assertEqual(asked(["shield"]), [b])                       # no mana yet, but can drink
        self.assertEqual(asked(["shield"], supply=0, mana=1), [])      # can't even drink
        self.assertEqual(asked(["mirror"], ["mirror", "shield"]), [c]) # nothing to burn
        self.assertEqual(asked(["lightning"], ["lightning"]), [b])     # only the target can chain
        self.assertEqual(asked(["wish"], ["bunny", "heal"]), [])
        self.assertEqual(asked(["shield"], ["annihilate", "arrow"], spell=("hand",)), [c])
        for heal in ("heal", "greatheal"):
            self.assertEqual(asked(["annihilate", "arrow"], spell=(heal,)), [])
            self.assertIsNone(g.pending)

    def test_curses_only_ask_those_they_hit(self):
        g, (a, b, c, d) = self.g, self.ps
        for p, month in zip(self.ps, (2, 4, 5, 6)):
            p.born = [1990, month]
        for p in (b, c, d):
            give(g, p, "annihilate", "arrow")
        wear(g, d, "armor")
        cast(g, a, ["even"])
        self.assertEqual(g.pending["watching"], {b.pid})
        g.act(b.pid, {"t": "pass"})
        self.assertEqual(health(g), [7, 7, 10, 10])

    def test_unplayable_cards_say_why(self):
        g, (a, b, *_) = self.g, self.ps

        def why(*ids, who=a):
            give(g, who, *ids)
            return g.view(who.pid)["hand"][0]["why"]
        self.assertEqual(why("fireball", "icebolt"), "Can't cover the cost: you need another fire card.")
        self.assertEqual(why("fireball", "arrow"), "")
        self.assertIn("ice and electric", why("armageddon", "arrow"))
        wear(g, a, "scroll")
        self.assertEqual(why("fireball"), "")
        self.assertIn("ice and electric", why("armageddon", "arrow"))
        wear(g, a, "scroll")
        self.assertEqual(why("armageddon", "arrow"), "")
        self.assertIn("defend", why("shield"))
        self.assertIn("not your turn", why("arrow", who=b))
        wear(g, a, "spellbook")
        self.assertIn("already", why("spellbook", "heal"))

    def test_drain_debt(self):
        g, (a, b, *_) = self.g, self.ps
        b.mana, b.born, a.born = 1, [1980, 1], [1990, 1]
        cast(g, a, ["elder"])
        finish(g)
        self.assertEqual((b.mana, b.debt), (0, 2))
        g.act(b.pid, {"t": "drink"})
        g.act(b.pid, {"t": "take_damage"})
        self.assertEqual((b.health, b.debt, b.mana), (9, 0, 0))

    def test_discards_return_only_when_the_deck_is_empty(self):
        g = self.table(2)
        a = g.current
        a.hand = []
        g.deck = [{"uid": 7000, "id": "heal"}, {"uid": 7001, "id": "heal"}]
        g.discard_pile = [{"uid": 7100 + i, "id": "arrow"} for i in range(5)]
        g._draw_one(a)
        g._draw_one(a)
        self.assertEqual((len(g.deck), len(g.discard_pile)), (0, 5))    # empty, but not needed yet
        self.assertNotIn("shuffle", [e["k"] for e in g.fx])
        g._draw_one(a)
        self.assertEqual((len(g.deck), len(g.discard_pile), a.hand[-1]["id"]), (4, 0, "arrow"))
        self.assertEqual([e["amount"] for e in g.fx if e["k"] == "shuffle"], [5])
        self.assertNotIn("discard", g.view(a.pid))      # nobody sees what was thrown away

    def test_mana_pool(self):
        self.assertEqual([new_game(n).supply + sum(p.mana for p in new_game(n).players) for n in (2, 6)], [70, 70])
        self.assertEqual(new_game(3, supply=120).supply, 120)

    def test_supply(self):
        g = self.table(2)
        g.supply, g.return_mana = 1, False
        a = g.current
        g.act(a.pid, {"t": "drink"})
        with self.assertRaises(RuleError):
            g.act(a.pid, {"t": "drink"})

    def test_exchange_cost(self):
        g = self.g
        g.deck = [{"uid": 7000 + i, "id": "heal"} for i in range(9)]
        a = g.current
        a.mana = 3
        g.act(a.pid, {"t": "exchange", "card": a.hand[0]["uid"]})
        g.act(a.pid, {"t": "exchange", "card": a.hand[0]["uid"]})
        self.assertEqual(a.mana, 0)

    def test_event_replaced_on_draw(self):
        g = self.table(2)
        nxt = self.ps[1]
        nxt.hand = []
        g.deck = [{"uid": 900 + i, "id": "heal"} for i in range(8)] + [{"uid": 999, "id": "gravity"}]
        g.act(g.current.pid, {"t": "end"})
        self.assertEqual(g.event["id"], "gravity")
        self.assertEqual(len(nxt.hand), 6)

    def test_tap_out_and_win(self):
        g = new_game(3)
        g.act(g.current.pid, {"t": "tap_out"})
        self.assertTrue(g.current.alive)
        g.act(g.current.pid, {"t": "tap_out"})
        self.assertEqual(g.phase, "over")

    def test_looks_are_cleaned(self):
        self.assertEqual(clean_look({"hat": 3, "colour": 5, "pet": -1, "skin": "x", "robe": True, "evil": 1}), {"hat": 3, "colour": 5})
        self.assertEqual(clean_look([1]), {})
        self.assertEqual([clean_born(x) for x in ([1990, 4], [1990, 13], ["x", 1], None)],
                         [[1990, 4], None, None, None])

    def test_teams(self):
        g = new_game(4, teams=True)
        g.act(1, {"t": "tap_out"})
        self.assertEqual(g.phase, "playing")
        g.act(3, {"t": "tap_out"})
        self.assertEqual(g.winner, "p1 & p3")

    def test_random_games_never_break(self):
        total = sum(d["copies"] for d in DATA["cards"].values())
        played, finished = set(), 0
        for seed in range(60):
            rng = random.Random(seed)
            g = Game(rng=random.Random(seed))
            for i in range(rng.randint(2, 6)):
                g.player(g.add_player(f"p{i}")).born = [rng.randint(1980, 2000), rng.randint(1, 12)]
            g.start(supply=200, react=rng.choice([0, 5]))
            for _ in range(20000):
                if g.phase != "playing":
                    break
                random_move(g, rng, played)
                held = sum(len(q.hand) + len(q.artefacts) + len(q.effects) for q in g.players)
                held += bool(g.event) + len(g.rules) + len(g.deck) + len(g.discard_pile)
                held += bool(g.pending and g.pending["card"])
                self.assertEqual(held, total, f"card lost, seed {seed}")
                self.assertEqual(sum(q.mana for q in g.players) + g.supply, 200, f"mana lost, seed {seed}")
            finished += g.phase == "over"
        self.assertEqual(finished, 60)
        self.assertEqual({c for c, d in DATA["cards"].items() if d["type"] != "event"} - played, set())


def random_move(g, rng, played):
    """A legal-looking move from someone who has something to do, or nonsense."""
    p = rng.choice(g.players)
    if g.pending:
        n = g.pending["n"]
        if rng.random() < .1:
            g.expire(n)
            return
    everything = [c["uid"] for q in g.players for c in q.artefacts + q.effects] + \
        [r["uid"] for r in g.rules] + ["spell"] + ([g.event["uid"]] if g.event else [])
    card = rng.choice(p.hand or [{"uid": 0, "id": "heal"}])
    needs = g._def(card).get("discard", [])
    burn = []
    for need in needs:
        fits = [c["uid"] for c in p.hand if c is not card and c["uid"] not in burn
                and need in (g._def(c).get("element"), g._def(c)["type"])]
        fits += [c["uid"] for c in p.artefacts if c["id"] == "scroll" and c["uid"] not in burn]
        burn += fits[:1]
    someone = rng.choice(g.players).pid
    stash = p.bills[0].get("from") if p.bills else None
    pool = (g.player(stash).hand if stash else p.hand) or [card]
    msg = {"t": rng.choice(["drink"] * 4 + ["play"] * 10 + ["pass"] * 3 + ["answer"] * 4 + [
                "hold", "discard", "exchange", "end", "take_damage", "use", "report"]),
           "card": card["uid"], "fodder": burn, "targets": [someone], "guard": rng.choice(g.players).pid,
           "aim": rng.choice(everything), "text": "be nice", "how": rng.choice(["take", "cap", "mana", "trade"]),
           "item": rng.choice(p.artefacts or [card])["uid"], "pid": someone,
           "rule": g.rules[0]["uid"] if g.rules else 0}
    if msg["t"] == "answer":
        msg["card"] = rng.choice(pool)["uid"]
    try:
        g.act(p.pid, msg)
        if msg["t"] == "play":
            played.add(card["id"])
        json.dumps(g.view(p.pid))
    except RuleError:
        pass


class House(unittest.TestCase):
    def test_only_the_host_sets_the_rules(self):
        g = Game()
        for name in "abc":
            g.add_player(name)
        self.assertEqual(g.host, 1)
        with self.assertRaises(RuleError):
            g.set_house(2, {"supply": 100})
        g.set_house(1, {"supply": 5000, "teams": 1, "junk": 2})
        self.assertEqual(g.house, {"supply": 999, "react": 10, "return_mana": True, "teams": True})
        with self.assertRaises(ValueError):
            g.set_house(1, {"supply": "x"})
        g.remove_player(1)
        self.assertEqual(g.host, 2)

    def test_host_returns_to_its_owner(self):
        g = new_game(3)
        g.player(1).connected = False
        self.assertEqual(g.view(3)["host"], 2)
        g.player(1).connected = True
        self.assertEqual(g.host, 1)


class Client(Socket):
    """A player. Masks what it sends, as browsers do."""

    def _frame(self, kind, body, first=0x80):
        n = len(body)
        size = bytes([128 | n]) if n < 126 else b"\xfe" + n.to_bytes(2) if n < 1 << 16 else b"\xff" + n.to_bytes(8)
        masked = bytes(b ^ b"mask"[i % 4] for i, b in enumerate(body))
        self.writer.write(bytes([first | kind]) + size + b"mask" + masked)

    def say(self, **msg):
        self.send(msg)

    async def until(self, pred):
        while True:
            line = await asyncio.wait_for(self.receive(), 3)
            if line is None:
                raise EOFError
            if line and pred(m := json.loads(line)):
                return m

    async def hung_up(self):
        try:
            while await asyncio.wait_for(self.receive(), 3) is not None:
                pass
        except (asyncio.IncompleteReadError, ConnectionError):
            pass


class Network(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        server.rooms.clear()
        self.srv = await asyncio.start_server(server.serve_client, "127.0.0.1", 0)
        self.writers = []

    async def asyncTearDown(self):
        for w in self.writers:
            w.close()
        await asyncio.sleep(0.05)
        self.srv.close()
        for room in server.rooms.values():
            if room.cleanup:
                room.cleanup.cancel()

    async def open(self):
        r, w = await asyncio.open_connection("127.0.0.1", self.srv.sockets[0].getsockname()[1])
        self.writers.append(w)
        return r, w

    async def get(self, path, *headers):
        r, w = await self.open()
        w.write("\r\n".join([f"GET {path} HTTP/1.1", "Host: x", *headers, "", ""]).encode())
        head, _, body = (await asyncio.wait_for(r.read(), 3)).partition(b"\r\n\r\n")
        return head.decode(), body

    async def connect(self, **join):
        r, w = await self.open()
        w.write(b"GET /ws HTTP/1.1\r\nHost: x\r\nupgrade: WebSocket\r\nConnection: Upgrade\r\n"
                b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n")
        self.assertIn(b"s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", await r.readuntil(b"\r\n\r\n"))
        c = Client(r, w, limit=1 << 20)
        c.say(t="join", **{"protocol": server.PROTOCOL, **join})
        return c

    async def enter(self, name, lobby="", **join):
        """Somebody who got in, with their token and the lobby's code."""
        c = await self.connect(name=name, lobby=lobby, **join)
        c.hello = await c.until(lambda m: m["t"] == "welcome")
        c.token, c.lobby = c.hello["token"], c.hello["lobby"]
        return c

    async def match(self):
        a = await self.enter("a")
        b = await self.enter("b", a.lobby)
        a.say(t="start")
        for c in (a, b):
            await c.until(lambda m: m.get("phase") == "playing")
        return a, b

    async def test_two_clients_and_reconnect(self):
        a = await self.enter("a", look={"hat": 2})
        b = await self.enter("b", a.lobby.upper())
        await b.until(lambda m: m["t"] == "state" and len(m["players"]) == 2)
        b.say(t="look", look={"pet": 1})
        state = await a.until(lambda m: m["t"] == "state" and len(m["players"]) == 2 and m["players"][1]["look"])
        self.assertEqual([p["look"] for p in state["players"]], [{"hat": 2}, {"pet": 1}])
        a.send([1])
        a.say(t="start", supply="x")
        a.say(t="start")
        state = await b.until(lambda m: m.get("phase") == "playing")
        self.assertGreaterEqual(len(state["hand"]), 5)
        a.writer.close()
        await b.until(lambda m: m["t"] == "state" and not m["players"][0]["connected"])
        a = await self.enter("a", a.lobby, token=a.token)
        self.assertEqual(a.hello["pid"], 1)

    async def test_lobbies_are_separate(self):
        a, b = await self.match()
        c = await self.enter("c")
        self.assertNotEqual(c.lobby, a.lobby)
        state = await c.until(lambda m: m["t"] == "state")
        self.assertEqual((state["phase"], len(state["players"])), ("lobby", 1))
        for join, word in (({"lobby": "zzz"}, "closed"), ({"lobby": a.lobby}, "already running")):
            d = await self.connect(name="d", **join)
            self.assertIn(word, (await d.until(lambda m: m["t"] == "error"))["msg"])
            await d.hung_up()
        self.addCleanup(setattr, server, "ROOMS", server.ROOMS)
        server.ROOMS = 2
        d = await self.connect(name="d")
        self.assertIn("no room", (await d.until(lambda m: m["t"] == "error"))["msg"])

    async def test_guest_cannot_start(self):
        a = await self.enter("a")
        b = await self.enter("b", a.lobby)
        b.say(t="start")
        self.assertIn("host", (await b.until(lambda m: m["t"] == "error"))["msg"])
        a.say(t="house", supply=120)
        state = await b.until(lambda m: m["t"] == "state" and m["house"]["supply"] == 120)
        self.assertEqual((state["phase"], state["host"]), ("lobby", 1))
        a.close()
        await b.until(lambda m: m["t"] == "state" and m["host"] == 2)

    async def test_password_and_version(self):
        self.addCleanup(setattr, server, "password", "")
        server.password = "Echsenhöhle"
        for join, word in (({"password": "nope"}, "Wrong"), ({}, "need the password"),
                           ({"password": "Echsenhöhle", "protocol": None}, "versions")):
            c = await self.connect(name="x", **join)
            self.assertIn(word, (await c.until(lambda m: m["t"] == "error"))["msg"])
            await c.hung_up()
        self.assertEqual(server.rooms, {})
        a = await self.enter("a", password="Echsenhöhle")
        await self.enter("b", a.lobby)      # the link is enough

    async def test_rejoin_replaces_a_dead_connection(self):
        a, b = await self.match()
        again = await self.enter("a", a.lobby, token=a.token)     # the old one never said goodbye
        self.assertEqual(again.hello["pid"], 1)
        await a.until(lambda m: m["t"] == "replaced")
        await a.hung_up()
        state = await again.until(lambda m: m["t"] == "state")
        self.assertTrue(state["players"][0]["connected"])
        self.assertTrue(state["hand"])
        await asyncio.sleep(0.1)
        self.assertTrue(server.rooms[a.lobby].game.player(1).connected)

    async def test_silence_counts_as_gone(self):
        for name, value in (("QUIET", 0.5), ("PING", 0.1)):
            self.addCleanup(setattr, server, name, getattr(server, name))
            setattr(server, name, value)
        a, b = await self.match()       # from here on only b reads, and so answers the pings
        state = await b.until(lambda m: m["t"] == "state" and not m["players"][0]["connected"])
        self.assertTrue(state["players"][1]["connected"])

    async def test_empty_lobby_waits_then_closes(self):
        self.addCleanup(setattr, server, "KEEP", server.KEEP)
        server.KEEP = 0.5
        a, b = await self.match()
        a.writer.close()
        b.writer.close()
        await asyncio.sleep(0.2)
        a = await self.enter("a", a.lobby, token=a.token)
        await a.until(lambda m: m.get("phase") == "playing")
        await asyncio.sleep(0.5)
        self.assertIn(a.lobby, server.rooms)      # the countdown stopped
        a.close()
        await asyncio.sleep(0.8)
        self.assertEqual(server.rooms, {})

    async def test_long_messages_and_pieces(self):
        a = await self.enter("a")
        text = json.dumps({"t": "look", "look": {"hat": 3}, "pad": "ö" * 9000}).encode()
        a._frame(1, text[:5000], first=0)
        a._frame(9, b"hi")
        a._frame(0, text[5000:])
        await a.until(lambda m: m["t"] == "state" and m["players"][0]["look"] == {"hat": 3})
        a._frame(1, b"x" * 70000)
        await a.hung_up()

    async def test_nicknames(self):
        a = await self.enter("  " + "ö" * 24 + "x ")
        b = await self.enter("   ", a.lobby)
        state = await b.until(lambda m: m["t"] == "state" and len(m["players"]) == 2)
        self.assertEqual([p["name"] for p in state["players"]], ["ö" * 24, "Wizard"])

    async def test_old_clients_are_told(self):
        r, w = await self.open()
        w.write(b'{"t":"join","name":"old"}\n')
        self.assertIn("newest", json.loads(await asyncio.wait_for(r.readline(), 3))["msg"])

    async def test_pages(self):
        self.addCleanup(server.pages.clear)
        self.assertIn("404", (await self.get("/"))[0])
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "index.html").write_bytes(b"<p>hi")
            Path(folder, "index.wasm.gz").write_bytes(gzip.compress(b"wasm"))
            server.load_pages(Path(folder))
        head, body = await self.get("/?lobby=abc234")
        self.assertIn("200 OK", head)
        self.assertIn("noindex", head)
        self.assertEqual(body, b"<p>hi")
        head, body = await self.get("/index.wasm")
        self.assertIn("application/wasm", head)
        self.assertEqual(gzip.decompress(body), b"wasm")
        tag = next(h for h in head.splitlines() if h.startswith("ETag")).partition(" ")[2]
        head, body = await self.get("/index.wasm", "If-None-Match: " + tag)
        self.assertIn("304", head)
        self.assertEqual(body, b"")
        self.assertIn("404", (await self.get("/../server.py"))[0])


if __name__ == "__main__":
    unittest.main()
