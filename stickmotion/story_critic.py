"""Offline evidence-based review of visible action, prop changes and dramatic timing.

The reader recognises concrete English predicates. Unknown prose remains unverified.
A match is never used to rewrite the script, the ledger or character knowledge.
"""
import re

# Each pair represents one axis. A lamp can be both illuminated and broken.
STATES = (
    (("lit", "alight", "burning", "alive", "aflame", "ablaze", "aglow", "glowing", "flickering", "on fire"),
     ("extinguished", "out", "unlit", "went out", "go out", "has gone out", "goes dark", "gone out", "dark", "dead", "snuffed out", "blown out", "quenched")),
    (("open", "opened", "unfurled"), ("closed", "shut", "folded")),
    (("intact", "whole", "unbroken"), ("broken", "smashed", "shattered", "cracked")),
    (("full", "filled"), ("empty", "emptied")),
    (("dry",), ("wet", "soaked", "drenched", "soggy")),
    (("locked",), ("unlocked",)),
    (("on", "powered on", "switched on"), ("off", "powered off", "switched off")),
)
VALUES = {word: (axis, side) for axis, pair in enumerate(STATES)
          for side, forms in enumerate(pair) for word in forms}
ALIASES = {"candle": ("flame", "wick"), "lantern": ("flame",)}
VERBS = {
    "relights": "lit", "lights": "lit", "ignites": "lit", "rekindles": "lit",
    "extinguishes": "extinguished", "snuffs out": "extinguished", "blows out": "extinguished",
    "puts out": "extinguished", "douses": "extinguished", "opens": "open",
    "unfolds": "open", "closes": "closed", "shuts": "closed", "folds": "closed",
    "breaks": "broken", "shatters": "broken", "smashes": "broken",
    "fills": "full", "empties": "empty", "locks": "locked", "unlocks": "unlocked",
    "dries": "dry", "switches on": "on", "switches off": "off",
}
CHANGES = {"goes out": "extinguished", "dies": "extinguished", "dies out": "extinguished",
           "flickers out": "extinguished", "burns out": "extinguished",
           "continues to burn": "lit", "refuses to go out": "lit", "reignites": "lit", "burns": "lit", "flickers": "lit", "glows": "lit",
           "shatters": "broken", "breaks": "broken", "opens": "open", "closes": "closed"}
UNCERTAIN = re.compile(r"\b(?:if|unless|might|could|would|should|almost|nearly|imagines?|"
                       r"wishes?|hopes?|remembers?|tries|pretends?|plans?|fears?|before)\b")
CLAUSES = re.compile(r"[.;!?\n]+|\b(?:but|then|instead|yet)\b")
ARTICLE = r"(?:(?:the|a|an|his|her|their|its|this|that)\s+)?"
NEGATION = r"(?:not |never |no longer )?"


def alternatives(values):
    return "(?:" + "|".join(re.escape(v) for v in sorted(values, key=lambda v: (-len(v), v))) + ")"


OBSERVED = alternatives({**VALUES, **CHANGES})
ACTIVE = alternatives(VERBS)


def evidence(text, key, aliases=(), single=False):
    """Find the last observed state on each axis, in action order."""
    nouns = alternatives([key.replace("_", " ").replace("-", " "), *aliases])
    named = rf"\b{nouns}\b"
    # Follow one explicit referent for one immediately adjacent clause only.
    noun = rf"(?:{named}|\bit\b)" if single else named
    subject = (noun + r"\s+(?:(?:is|was|stays|remains|looks|turns|goes|keeps|has|isn't|wasn't|"
               r"doesn't|does not|didn't|did not|continues|continues to)\s+)?(?:still |now |already |brightly |stubbornly |finally |once again ){0,2}"
               + NEGATION + rf"(?P<word>{OBSERVED})\b")
    adjective = rf"\b(?P<word>{alternatives(VALUES)})\s+{noun}"
    verb = rf"\b(?P<verb>{ACTIVE})\s+{ARTICLE}{noun}"
    split = rf"\b(?:blows|snuffs|puts)\s+{ARTICLE}{noun}\s+out\b"
    results = {}
    action = re.sub(r'"[^"]*"|“[^”]*”', "", text.casefold().replace("’", "'"))
    prior = False
    for clause in CLAUSES.split(action):
        if not clause.strip():
            continue
        follow = prior
        prior = bool(re.search(named, clause))
        if UNCERTAIN.search(clause) or re.search(r"\b(?:refuses|fails) to (?!go out)",clause):
            prior = False
            continue
        hits = []
        for pattern in (subject, adjective, verb, split):
            for match in re.finditer(pattern, clause):
                phrase = match.group()
                if not re.search(named,phrase) and not (follow or re.search(named,clause[:match.start()])):
                    continue
                if phrase.endswith(" on") and re.match(r"\s+(the|a|his|her|its|my)\b", clause[match.end():]):
                    continue
                prefix = clause[:match.start()]
                if re.search(r"\b(?:not|never|without|doesn't|does not|isn't|no longer)\s+$", prefix):
                    continue
                word = match.groupdict().get("word")
                value = CHANGES.get(word, word) if word else VERBS.get(match.groupdict().get("verb"), "extinguished")
                axis, side = VALUES[value]
                if re.search(r"\b(?:not|never|isn't|wasn't|doesn't|didn't|no longer)\b", phrase):
                    side = 1-side
                hits.append((match.end(), axis, side, phrase))
        for _, axis, side, phrase in sorted(hits):
            results[axis] = (side, phrase)
    return results


def compare(action, facts):
    """Yield (key, expected, observed, source phrase) for grounded comparisons."""
    for key, value in facts.items():
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        target = VALUES.get(value.strip().casefold())
        if target is None:
            continue
        name = key.strip().casefold()
        axis, expected = target
        aliases = [s for s in ALIASES.get(name, ()) if s not in facts and
                   sum(s in ALIASES.get(k, ()) for k in facts) == 1]
        found = evidence(action, name, aliases, single=len(facts)==1).get(axis)
        if found:
            side, phrase = found
            yield key, STATES[axis][expected][0], STATES[axis][side][0], phrase


def conflict(key, wanted, seen, phrase):
    return (f'Action “{phrase}” implies {key} is {seen}, but the recorded result is {wanted}. '
            'Align the visible action and the final state.')


def conflicts(action, facts):
    # Room props often describe several attributes, e.g. "on shelf, lamp dark".
    # Extract only explicit state clauses, leaving descriptions intact.
    checks = list(compare(action, facts))
    for key, description in facts.items():
        if not isinstance(description, str):
            continue
        if description.strip().casefold() in VALUES:
            continue
        for phrase in description.casefold().split(","):
            terms = phrase.strip().split(maxsplit=1)
            if len(terms)==2 and terms[1] in VALUES:
                checks.extend(compare(action, {terms[0]:terms[1]}))
    return [conflict(k,w,s,p) for k,w,s,p in checks if w!=s]


def check_action(beat, state, warn):
    """Mentioned facts only. Check the postcondition even on an otherwise unchanged beat."""
    facts = state["facts"]
    action = beat["action"]
    words = set(re.findall(r"[\w']+", action.casefold()))
    relevant = {k: v for k, v in facts.items() if isinstance(k, str) and
                (set(re.findall(r"\w+", k.casefold().replace("_"," "))) <= words
                 or words.intersection(ALIASES.get(k.casefold(), ())))}
    observations = list(compare(action, relevant))
    for key, wanted, seen, phrase in observations:
        if wanted != seen:
            warn("semantic", conflict(key, wanted, seen, phrase))
    checked = {k for k, *_ in observations}
    return dict(observations=[dict(prop=k, expected=w, observed=s, evidence=p)
                              for k,w,s,p in observations],
                unverified=sorted((set(beat.get("sets",{})) | set(beat.get("requires",{})))-checked))


ACTIONS = {"take", "give", "place", "touch", "hold", "release", "change", "share"}


def interactions(beat, state, before, frames, fps, where, warn):
    """An interaction is a production direction, not evidence of rendered contact."""
    events = beat.get("interactions", [])
    if not isinstance(events, list) or len(events)>40:
        raise ValueError(f"{where}: supply up to 40 interactions")
    if not events:
        return []
    visible = [beat["focus"], *beat.get("with",[])]
    owners = dict(state.get("holders", {}))
    local = {}
    cues = []
    previous = -1
    occupied = set()
    required = {"actor","prop","verb","at","before","after","contact"}
    for event in events:
        if not isinstance(event,dict) or not required <= event.keys() or event.keys()-required-{"to"}:
            raise ValueError(f"{where}: expected actor, prop, verb, at, before, after, contact and optional to")
        for field in event.keys()-{"at"}:
            v = event[field]
            if not isinstance(v,str) or not v.strip() or v!=v.strip() or len(v)>500:
                raise ValueError(f"{where}: invalid interaction {field}")
        verb, prop, actor, dest = event["verb"],event["prop"],event["actor"],event.get("to")
        at = event["at"]
        if verb not in ACTIONS or (verb in ("give","share")) != bool(dest):
            raise ValueError(f"{where}: choose a valid verb and supply to only for give or share")
        if type(at) not in (int,float) or not 0 <= at < frames/fps or round(at*fps)>=frames:
            raise ValueError(f"{where}: contact must fall inside the beat")
        frame = round(at*fps)
        valid = True
        def fail(msg):
            nonlocal valid
            warn("prop", f"{prop} at frame {frame}: {msg}")
            valid = False
        if frame < previous:
            fail("List contacts in chronological order.")
        if (prop,frame) in occupied:
            fail("Separate multiple contacts with this prop by at least one frame.")
        occupied.add((prop,frame))
        previous = frame
        if actor not in visible or dest and (dest not in visible or dest==actor):
            fail("Stage both participants in shot and use distinct actors.")
        start = local.get(prop, before.get(prop))
        if start is None:
            fail("Establish its state before contact.")
        elif start != event["before"]:
            fail(f"Start from {start}, not {event['before']}.")
        owner = owners.get(prop)
        if owner and owner!=actor and verb not in ("touch","change"):
            fail(f"{owner} holds it. Show the handoff before {actor} uses it.")
        if verb=="change" and event["before"]==event["after"]:
            fail("Describe the resulting change.")
        if verb in ("hold","touch") and event["before"]!=event["after"]:
            fail("A hold or touch alone cannot change state.")
        if verb=="give" and sum(e.get("prop")==prop and e.get("verb")=="give"
                                for e in events if isinstance(e,dict))==1:
            transfer = re.search(rf"\b(\w+) (?:gives|hands|passes) {ARTICLE}{re.escape(prop)} to (\w+)\b",
                                 beat["action"],re.IGNORECASE)
            if transfer and (transfer[1].casefold(),transfer[2].casefold()) != (actor.casefold(),dest.casefold()):
                fail(f"Check handoff direction against “{transfer[0]}”.")
        if valid:
            if verb in ("take","hold","share","give"):
                owners[prop] = dest if verb=="give" else actor
            elif verb in ("place","release"):
                owners.pop(prop,None)
            local[prop]=event["after"]
        cues.append(dict(event,frame=frame))
    for prop, result in local.items():
        if result!=state["facts"].get(prop):
            warn("prop", f"Record {prop} as {result} in sets or correct the contact.")
            if prop in state.get("holders",{}):
                owners[prop]=state["holders"][prop]
            else:
                owners.pop(prop,None)
    state["holders"]=owners
    return cues


def pacing(rows, fps):
    """Measure breathing room before a contrasting tone, including the next lead."""
    turns = []
    for previous, current in zip(rows,rows[1:]):
        if previous["tone"]==current["tone"]:
            continue
        reserve = 0
        if previous["kind"]=="loss" or previous["tone"]=="sadness":
            reserve = 1.
        elif previous["kind"]=="payoff" and previous["tone"] in ("warmth","wonder"):
            reserve = .5
        elif previous["kind"]=="punchline" and current["tone"]=="tension":
            reserve = .4
        gap = round(previous["quiet"]*fps) + current.get("voiceFrame", current["frame"])-current["frame"]
        turns.append(dict(scene=current["scene"],beat=current["beat"],frame=current["frame"],
                          previous=previous["tone"],tone=current["tone"],roomFrames=gap,
                          suggestedFrames=round(reserve*fps)))
    return turns

def timing_note(turn):
    return (f"Only {turn['roomFrames']} frames between {turn['previous']} and {turn['tone']}. "
            f"Try {turn['suggestedFrames']} frames for the reaction, or delay the next line.")


def critic_brief(script, memory=None):
    """Give a second reader action and dialogue without showing expected answers."""
    from .story_room import fingerprint
    beats = {}
    for pi, part in enumerate(script["parts"], 1):
        for si, scene in enumerate(part["scenes"], 1):
            for bi, beat in enumerate(scene["beats"], 1):
                keys = sorted(set(beat.get("sets", {})) | set(beat.get("requires", {})))
                beats[f"{pi}.{si}.{bi}"] = dict(
                    action=beat["action"], speaker=beat.get("speaker"), text=beat.get("text"),
                    observed={k: dict(value=None, evidence="") for k in keys})
    return dict(revision=fingerprint([script, memory]), reviewer="", beats=beats)


def review_observations(script, memory, submission, report):
    """Compare independently inferred outcomes, preserving all automatic findings."""
    expected = critic_brief(script, memory)
    if (not isinstance(submission, dict) or submission.get("revision")!=expected["revision"]
            or not isinstance(submission.get("reviewer"),str) or not submission["reviewer"].strip()
            or not isinstance(submission.get("beats"),dict)
            or submission["beats"].keys()!=expected["beats"].keys()):
        raise ValueError("Supply the reviewer and a complete brief for this script and memory")
    report["critic"] = dict(reviewer=submission["reviewer"],revision=expected["revision"])
    for key, original in expected["beats"].items():
        row = submission["beats"][key]
        if (not isinstance(row,dict) or any(row.get(k)!=original[k] for k in ("action","speaker","text"))
                or not isinstance(row.get("observed"),dict)
                or row["observed"].keys()!=original["observed"].keys()):
            raise ValueError(f"Restore the original action, dialogue and fact keys at {key}")
        pi, si, bi = (int(n)-1 for n in key.split("."))
        part = script["parts"][pi]
        beat = part["scenes"][si]["beats"][bi]
        facts = {**beat.get("requires",{}), **beat.get("sets",{})}
        for prop, item in row["observed"].items():
            if not isinstance(item,dict):
                raise ValueError(f"Supply an observation object for {prop} at {key}")
            value, quote = item.get("value"), item.get("evidence")
            wanted = facts[prop].strip().casefold()
            if not isinstance(value,str) or not value.strip() or value.strip().casefold()=="unknown":
                fix = f"Show the outcome for {prop} or review the unresolved action."
            elif not isinstance(quote,str) or not quote.strip() or quote not in original["action"]:
                fix = f"Quote the visible action supporting {prop} exactly."
            else:
                seen = value.strip().casefold()
                if seen==wanted or (seen in VALUES and VALUES[seen]==VALUES.get(wanted)):
                    continue
                fix = f'“{quote}” suggests {prop} is {value}. The script records {facts[prop]}.'
            report["notes"].append(dict(at=f"{part['title']} / {si+1}.{bi+1}",code="observation",fix=fix))
