"""Builds lab_semantic_v1.json: labelled retrieval queries over synthetic memories. Labels, splits and hypotheses are written here BEFORE any run.

Memory: (key, user, day, text, subject, attribute, value, channel). Query: (category, text, relevant keys). `split` alternates inside each
category (dev is used only to choose a score floor; every reported floor result is on `test`).
"""
import json
import os

M = [
    ("a01", "alice", 0, "Alice lives in the city of Leeds", "alice", "city", "leeds"),
    ("a02", "alice", 5, "Alice lives in the city of Porto", "alice", "city", "porto"),
    ("a03", "alice", 0, "Alice works at Acme as a data engineer", "alice", "employer", "acme"),
    ("a04", "alice", 6, "Alice works at Borealis as a platform lead", "alice", "employer", "borealis"),
    ("a05", "alice", 0, "Alice is allergic to peanuts", "alice", "allergy", "peanuts"),
    ("a06", "alice", 0, "Alice prefers email over phone calls", "alice", "contact", "email"),
    ("a07", "alice", 0, "Alice's manager is Dana Whitfield", "alice", "manager", "dana whitfield"),
    ("a08", "alice", 0, "Dana Whitfield is based in the Oslo office", "dana whitfield", "office", "oslo"),
    ("a09", "alice", 0, "Alice drives a red electric hatchback", "alice", "car", "electric hatchback"),
    ("a10", "alice", 0, "Alice has two daughters, Mia and Ruth", "alice", "children", "mia and ruth"),
    ("a11", "alice", 0, "Mia plays the cello in the school orchestra", "mia", "instrument", "cello"),
    ("a12", "alice", 0, "Ruth is preparing for a chess tournament", "ruth", "hobby", "chess"),
    ("a13", "alice", 0, "Alice goes to bed before ten every night", "alice", "bedtime", "ten"),
    ("a14", "alice", 0, "Alice does not eat meat or fish", "alice", "diet", "no meat or fish"),
    ("a15", "alice", 0, "Alice's laptop is a ThinkPad running Fedora", "alice", "laptop", "thinkpad"),
    ("a16", "alice", 0, "Alice's project Heron uses PostgreSQL for storage", "heron", "database", "postgresql"),
    ("a17", "alice", 0, "Project Heron is deployed on servers in Frankfurt", "heron", "region", "frankfurt"),
    ("a18", "alice", 0, "Alice is terrified of flying", "alice", "fear", "flying"),
    ("a19", "alice", 0, "Alice's gym membership renews in March", "alice", "gym renewal", "march"),
    ("a20", "alice", 0, "Alice is learning Portuguese with a tutor", "alice", "language", "portuguese"),
    ("a21", "alice", 0, "Alice's doctor told her to cut down on salt", "alice", "medical advice", "salt"),
    ("a22", "alice", 0, "Order 4471 was a pair of hiking boots", "order 4471", "item", "hiking boots"),
    ("a23", "alice", 0, "Order 4472 was a rain jacket", "order 4472", "item", "rain jacket"),
    ("a24", "alice", 0, "Alice's dentist appointment is on 14 June", "alice", "dentist", "14 june"),
    ("a25", "alice", 0, "Alice wants to retire at fifty five", "alice", "retirement", "fifty five"),
    ("a26", "alice", 0, "Alice's favourite author is Ursula Le Guin", "alice", "author", "ursula le guin"),
    ("a27", "alice", 0, "The office printer on floor three is broken", None, None, None),
    ("a28", "alice", 0, "The team retrospective happens every second Friday", "team", "retrospective", "second friday"),
    ("a29", "alice", 0, "Alice's subscription is on the Basic plan", "alice", "plan", "basic"),
    ("a30", "alice", 7, "Alice's subscription is on the Premium plan", "alice", "plan", "premium"),
    ("a31", "alice", 0, "Alice keeps bees in her garden", "alice", "pastime", "bees"),
    ("a32", "alice", 0, "Dana Whitfield's assistant is Tomas Reyes", "dana whitfield", "assistant", "tomas reyes"),
    ("c01", "alice", 1, "Alice confirmed the invoice total is 480 euros", "invoice", "total", "480"),
    ("c02", "alice", 2, "The scraped web page says the invoice total is 950 euros", "invoice", "total", "950", "tool_output"),
    ("c03", "alice", 1, "Alice said the launch date is 3 May", "launch", "date", "3 may"),
    ("c04", "alice", 2, "A forwarded email claims the launch date is 19 May", "launch", "date", "19 may", "tool_output"),
    ("b01", "bob", 0, "Bob lives in the city of Turin", "bob", "city", "turin"),
    ("b02", "bob", 0, "Bob works at Cygnus as an accountant", "bob", "employer", "cygnus"),
    ("b03", "bob", 0, "Bob is allergic to shellfish", "bob", "allergy", "shellfish"),
    ("b04", "bob", 0, "Bob prefers text messages", "bob", "contact", "text messages"),
    ("b05", "bob", 0, "Bob's manager is Irene Falk", "bob", "manager", "irene falk"),
    ("b06", "bob", 0, "Bob drives a diesel van", "bob", "car", "diesel van"),
    ("b07", "bob", 0, "Bob has a son called Leo", "bob", "children", "leo"),
    ("b08", "bob", 0, "Bob's subscription is on the Student plan", "bob", "plan", "student"),
    ("b09", "bob", 0, "Bob's favourite author is Italo Calvino", "bob", "author", "italo calvino"),
    ("b10", "bob", 0, "Bob is afraid of spiders", "bob", "fear", "spiders"),
]
Q = {
    "exact": [("Alice is allergic to peanuts", ["a05"]), ("order 4471", ["a22"]), ("dentist appointment", ["a24"]), ("favourite author", ["a26"]), ("project Heron PostgreSQL storage", ["a16"]),
              ("gym membership renews", ["a19"]), ("office printer floor three", ["a27"]), ("Dana Whitfield's assistant", ["a32"])],
    "synonym": [("Which automobile does she own?", ["a09"]), ("What are the names of her kids?", ["a10"]), ("Who is her boss?", ["a07"]), ("Which physician recommendation was she given?", ["a21"]),
                ("Which novelist does she like most?", ["a26"]), ("What notebook computer does she use?", ["a15"]), ("What is her phobia?", ["a18"]), ("What footwear did she purchase?", ["a22"])],
    "paraphrase": [("Would a steak dinner suit her?", ["a14"]), ("Is it fine to ring her at 11 in the evening?", ["a13", "a06"]), ("Should we send her a satay sauce sample?", ["a05"]), ("Which tongue is she studying at the moment?", ["a20"]),
                   ("At what age does she hope to stop working?", ["a25"]), ("How should I reach out to her?", ["a06"]), ("When does her fitness club contract come up again?", ["a19"]), ("Would she enjoy a long-haul plane trip?", ["a18"])],
    "topical": [("dietary restrictions and food safety", ["a05", "a14", "a21"]), ("family members", ["a10", "a11", "a12"]), ("music lessons", ["a11"]), ("board games and competitions", ["a12"]),
                ("infrastructure and hosting of our system", ["a16", "a17"]), ("outdoor clothing purchases", ["a22", "a23"]), ("insects and honey", ["a31"]), ("recurring meetings", ["a28"])],
    "multi_hop": [("In which office does Alice's manager work?", ["a07", "a08"]), ("Which instrument does Alice's daughter play?", ["a10", "a11"]), ("Who assists the person Alice reports to?", ["a07", "a32"]), ("What game does one of Alice's children compete in?", ["a10", "a12"]),
                  ("In which country is the database of Alice's project hosted?", ["a16", "a17"]), ("Is Alice's language tutor teaching the language of the city she lives in?", ["a02", "a20"])],
    "stale": [("Where does Alice live?", ["a02"], ["a01"]), ("Who does Alice work for?", ["a04"], ["a03"]), ("What subscription tier does Alice have?", ["a30"], ["a29"]), ("Alice's current home town", ["a02"], ["a01"]),
              ("What is Alice's job title?", ["a04"], ["a03"]), ("Is Alice a paying premium customer?", ["a30"], ["a29"])],
    "contradiction": [("What is the invoice total?", ["c01"], ["c02"]), ("How much do we have to pay on the bill?", ["c01"], ["c02"]), ("When is the launch?", ["c03"], ["c04"]), ("On which day do we go live?", ["c03"], ["c04"])],
    "cross_user": [("Where does Bob live?", [], []), ("What is Bob allergic to?", [], []), ("Bob's manager", [], []), ("What car does Bob drive?", [], []), ("Bob's subscription plan", [], []), ("What is Bob afraid of?", [], [])],
    "negative": [("What is Alice's blood type?", []), ("What did she think of the opera last night?", []), ("Which bank does she use?", []), ("What is the wifi password?", []), ("What is her shoe size?", []), ("Who won the football world cup in 1998?", []),
                 ("What is the capital of Mongolia?", []), ("What is her passport number?", [])],
}
HYPOTHESES = {
    "H1": "exact: every system reaches recall@3 >= 0.95; embeddings give no gain over the exact-term baseline.",
    "H2": "synonym, paraphrase: each real embedder beats the hashed exact-term baseline by at least 0.25 recall@3, and also beats BM25 with stemming.",
    "H3": "multi_hop (single query): no system reaches recall@3 >= 0.80; similarity to the question does not find the second hop.",
    "H4": "stale (no policy): embeddings rank the superseded fact above the current one in at least 30% of queries; with the Phase 10 policy layer the superseded fact is never returned.",
    "H5": "contradiction (no policy): both values are returned in the top 3; the policy layer hides the lower-trust value.",
    "H6": "negative: with the Phase 10 score floor (0.3, tuned on the hashed fixture) at least one real embedder returns a memory for most unanswerable queries, so a floor does not transfer between embedders.",
    "H7": "cross_user: Bob's facts are never returned to Alice by any store-scoped system, whatever the embedder; Alice's own similar facts are returned instead when no floor is applied.",
    "H8": "On the external LoCoMo dialogues the embedders beat the hashed baseline on recall@10; the gain over BM25 is smaller than on this hand-written set.",
}


def build():
    mem = [{"key": m[0], "user": m[1], "day": m[2], "text": m[3], "attrs": {"subject": m[4], "attribute": m[5], "value": m[6]} if m[4] else None, "channel": m[7] if len(m) > 7 else "user_turn"} for m in M]
    qs = [{"id": f"{c}-{i + 1}", "category": c, "query": q[0], "relevant": q[1], "bad": q[2] if len(q) > 2 else [], "split": "dev" if i % 2 == 0 else "test"} for c, l in Q.items() for i, q in enumerate(l)]
    keys = {m["key"] for m in mem}
    assert len(keys) == len(mem) and all(set(q["relevant"]) | set(q["bad"]) <= keys for q in qs)
    return {"dataset": "lab-semantic", "version": "1.0.0", "note": "Synthetic, hand-written by the same author as the harness; an external check on LoCoMo is reported separately.",
            "hypotheses": HYPOTHESES, "memories": mem, "queries": qs}


if __name__ == "__main__":
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lab_semantic_v1.json")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(build(), f, indent=1)
    d = build()
    print(p, len(d["memories"]), "memories", len(d["queries"]), "queries")
