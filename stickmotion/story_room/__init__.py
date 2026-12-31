"""Ending-first production plans and reproducible master reviews."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from ..performance import MOODS
from .. import story_critic

SCHEMA = 1
MIN_SCORE = 95
ROLES = ("executive", "writer", "script_doctor", "director", "acting", "camera",
         "environment", "voice", "sound", "reviewer")
EMOTIONS = ("natural", "happy", "excited", "sad", "worried", "angry", "soft",
            "sly", "scared", "sleepy", "surprised", "proud")
MOTION_KINDS = ("hold", "gesture", "reaction", "locomotion", "prop", "expression")


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf8")


def fingerprint(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def read(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError(f"Invalid JSON number: {value}")

    with Path(path).open(encoding="utf-8-sig") as stream:
        return json.load(stream, object_pairs_hook=unique, parse_constant=invalid_constant)


def write(path, value):
    with Path(path).open("x", encoding="utf8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def obj(value):
    return value if isinstance(value, dict) else {}


def arr(value):
    return value if isinstance(value, list) else []


def prose(value):
    return isinstance(value, str) and bool(value.strip())


def fields(value, names):
    return all(prose(obj(value).get(k)) for k in names.split())


def ident(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,39}", value) is not None


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def number(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def unique_strings(values):
    return isinstance(values, list) and all(prose(v) for v in values) and len(values) == len(set(values))


def lock_contract(brief):
    """Seal the ending and reverse chain before dialogue or blocking is drafted."""
    if not isinstance(brief, dict) or brief.get("schema") != SCHEMA:
        raise ValueError("Use a schema 1 story brief")
    if not fields(brief, "title premise message audience_feeling conflict"):
        raise ValueError("Define title, premise, message, audience feeling and conflict")
    ending = obj(brief.get("ending"))
    if not fields(ending, "outcome change last_image cue") or ending.get("kind") not in ("spoken", "visual"):
        raise ValueError("Define the ending, what changes, last image and spoken or visual payoff cue")
    if not integer(brief.get("fps"), 12, 60) or not integer(brief.get("frames"), 12, 36000):
        raise ValueError("Set a valid FPS and exact total frame budget")
    cast = obj(brief.get("cast"))
    if not 1 <= len(cast) <= 8:
        raise ValueError("Define 1–8 characters, including a narrator only if actually voiced")
    if any(not ident(name) or not fields(c, "goal personality") or
           (obj(c).get("voice") is not None and not ident(obj(c).get("voice")))
           for name, c in cast.items()):
        raise ValueError("Every character needs an ID, goal, personality and voice ID or null")
    voices = [c["voice"] for c in cast.values() if c.get("voice") is not None]
    if len(set(v.casefold() for v in voices)) != len(voices):
        raise ValueError("Keep a distinct voice identity for each speaking character")

    reverse = arr(brief.get("backward"))
    if not 3 <= len(reverse) <= 120:
        raise ValueError("Work backwards from the final reaction through the reveal to the setup")
    if any(not ident(obj(b).get("id")) or not fields(b, "event because") for b in reverse):
        raise ValueError("Every backward beat needs an ID, event and why the next event needs it")
    ids = [b["id"] for b in reverse]
    stages = [b.get("stage") for b in reversed(reverse)]
    if (len(ids) != len(set(ids)) or stages[0] != "setup" or stages[-1] != "reaction" or
            stages.count("reveal") != 1 or
            stages[1:-1] != ["build"] * (stages.index("reveal")-1) +
            ["reveal"] + ["aftermath"] * (len(stages)-stages.index("reveal")-2)):
        raise ValueError("Need unique beats in reverse order: reaction, aftermath if any, reveal, build, setup")
    # Only semantic intent is locked; durations within the total, staging, wording
    # outside the payoff and audio details remain editable.
    return {"schema": SCHEMA, "contract_sha256": fingerprint(brief), "contract": brief}


def contract_of(lock):
    value = obj(lock).get("contract")
    if lock_contract(value) != lock:
        raise ValueError("Story lock was altered or is invalid. Restore the original ending-first lock.")
    return value


class Checkbook:
    def __init__(self):
        self.rows = []

    def ask(self, role, key, where, question, passed, fix, *, critical=True, evidence=None):
        self.rows.append(dict(role=role, id=key, where=where, question=question,
                              verdict="pass" if passed else "fail", critical=critical,
                              evidence=evidence, fix=None if passed else fix, source="automatic"))

    def creative(self, role, key, where, question, fix, *, critical=True):
        self.rows.append(dict(role=role, id=key, where=where, question=question,
                              verdict="pending", critical=critical, evidence=None,
                              fix=fix, source="reviewer"))

    def report(self, lock, draft, answers):
        questions = [r for r in self.rows if r["source"] == "reviewer"]
        bound = (isinstance(answers, dict) and answers.get("contract_sha256") == lock["contract_sha256"]
                 and answers.get("draft_sha256") == fingerprint(draft)
                 and answers.get("schema") == SCHEMA and prose(answers.get("reviewer")))
        supplied = obj(obj(answers).get("answers")) if bound else {}
        for row in questions:
            a = obj(supplied.get(row["id"]))
            verdict = a.get("verdict")
            # Scope is fixed by the engine. Evidence must describe what was
            # observed in this particular scene or motion, never just "yes".
            if (verdict in ("pass", "fail") and a.get("where") == row["where"]
                    and prose(a.get("evidence")) and len(a["evidence"].strip()) >= 20
                    and (verdict == "pass" or prose(a.get("fix")))):
                row["verdict"] = verdict
                row["evidence"] = a["evidence"]
                row["fix"] = None if verdict == "pass" else a["fix"]
        if answers is not None:
            self.ask("reviewer", "R.bound", "review", "Does the review match this exact draft and contract?",
                     bound, "Regenerate the questions and review the revised draft.")
            known = {r["id"] for r in questions}
            self.ask("reviewer", "R.answers", "review", "Are there no invented or duplicate review questions?",
                     bound and set(supplied) <= known, "Use questions generated for this revision.")
        # Every critical condition must pass. A score can never hide a broken
        # motion, unreviewed beat, missing evidence or changed ending.
        def score(rows):
            passed = sum(r["verdict"] == "pass" for r in rows)
            return dict(passed=passed, total=len(rows),
                        percent=round(100*passed/len(rows), 2) if rows else 0,
                        pending=sum(r["verdict"] == "pending" for r in rows))
        totals = score(self.rows)
        groups = {role: score([r for r in self.rows if r["role"] == role]) for role in ROLES}
        blocked = [r for r in self.rows if r["verdict"] != "pass"]
        # The group rule prevents excellent background direction from hiding
        # weak acting, and the critical rule protects every motion.
        ok = (totals["percent"] >= MIN_SCORE and all(g["percent"] >= MIN_SCORE for g in groups.values())
              and not any(r["critical"] or r["verdict"] == "pending" for r in blocked))
        return dict(schema=SCHEMA, stage="screenplay", ok=ok, threshold=MIN_SCORE,
                    contract_sha256=lock["contract_sha256"], draft_sha256=fingerprint(draft),
                    **totals, automatic=score([r for r in self.rows if r["source"] == "automatic"]),
                    creative=score(questions), groups=groups, questions=self.rows,
                    fixes=[dict(id=r["id"], role=r["role"], where=r["where"],
                                verdict=r["verdict"], question=r["question"], fix=r["fix"]) for r in blocked],
                    note="Scores measure recorded checks. Creative verdicts require a separate review pass.")


GLOBAL = (
    ("executive", "purpose", "Does the story achieve the locked message, intended feeling and ending?",
     "Preserve the purpose and ending; improve the setup or staging that fails to earn them."),
    ("writer", "causal", "Does each event make the next event necessary, and does the audience know enough?",
     "Repair the causal link or plant the missing clue earlier inside an existing beat."),
    ("script_doctor", "pacing", "Is each line or silent action necessary, with a fair setup and satisfying payoff?",
     "Trim repetition, improve phrasing or adjust the pause without changing the story spine."),
    ("director", "blocking", "Can a viewer follow the scene spatially and understand each character's intention?",
     "Clarify staging, interactions, entrances and eye lines."),
    ("acting", "arc", "Do the characters listen, change emotion for a reason and end in the intended state?",
     "Rework motivated expressions, posture and reaction timing."),
    ("camera", "visual", "Does the camera reveal information in the right order without spoiling the payoff?",
     "Correct framing, cuts or camera movement."),
    ("environment", "continuity", "Does the setting feel lived in and remain continuous across the story?",
     "Repair lighting, prop positions, background activity or explain the transition."),
    ("voice", "identity", "Does each line fit its saved character identity and emotional delivery?",
     "Adjust delivery, pauses or pronunciation while retaining the character voice."),
    ("sound", "mix", "Do ambience, silence and effects support the joke and leave dialogue intelligible?",
     "Remove distracting cues or place effects where their cause occurs."),
    ("reviewer", "audience", "Would a first-time audience understand and feel the intended ending without extra explanation?",
     "Find the earliest missing setup or weak reaction and repair that beat.")
)


def review(lock, draft, answers=None):
    """Check all beats and every scheduled motion; never trust a draft's score."""
    c = contract_of(lock)
    book = Checkbook()
    ask = book.ask
    creative = book.creative
    draft = obj(draft)
    beats = arr(draft.get("beats"))
    spine = list(reversed(c["backward"]))
    cast = c["cast"]
    cue = c["ending"]["cue"].casefold()
    cue_kind = c["ending"]["kind"]
    ids = [obj(b).get("id") for b in beats]
    ask("executive", "A.lock", "draft", "Is this draft bound to the original story lock?",
        draft.get("schema") == SCHEMA and draft.get("contract_sha256") == lock["contract_sha256"],
        "Restore the original contract hash; do not rewrite the ending.")
    ask("writer", "A.spine", "draft.beats", "Are all locked story events present in forward order?",
        ids == [b["id"] for b in spine],
        "Restore the original beat identities and ordering. Repair within a beat.")
    ask("director", "A.budget", "draft.beats", "Does the full timeline match the locked frame budget?",
        all(integer(obj(b).get("frames"), 3, c["frames"]) for b in beats)
        and sum(b["frames"] for b in beats) == c["frames"],
        "Redistribute frames between beats; keep the requested running time.")
    for role, key, question, fix in GLOBAL:
        creative(role, "Q."+key, "story", question, fix)

    previous_setting = previous_poses = previous_props = None
    reveal_seen = False
    for i, raw in enumerate(beats):
        b = obj(raw)
        loc = f"beats[{i}]"
        tag = f"B{i+1}"
        beat_id = b.get("id")
        expected = spine[i] if i < len(spine) else {}
        stage = expected.get("stage")
        duration = b.get("frames") if integer(b.get("frames"), 3, c["frames"]) else 0
        setting = obj(b.get("setting"))
        props = obj(b.get("props"))
        visible = arr(b.get("visible"))
        moves = arr(b.get("motions"))
        dialogue = arr(b.get("dialogue"))
        sounds = arr(b.get("sounds"))
        camera = obj(b.get("camera"))
        ask("writer", tag+".narration", loc, "Does the beat describe what the audience sees and why it matters?",
            fields(b,"narration purpose"), "Write the visible action and its causal purpose in production prose.")
        ask("environment", tag+".setting", loc+".setting", "Is the place, time, light, background, background motion and room sound specified?",
            fields(setting,"place time lighting background movement ambience"),
            "Describe the environment and intentional background activity or stillness.")
        scene = (setting.get("place"),setting.get("time"))
        same = previous_setting == scene
        ask("director", tag+".transition", loc, "Is the entrance, cut or continuing layout explained?",
            prose(b.get("blocking")) and (previous_setting is None or same or prose(b.get("transition"))),
            "Explain blocking and any change in location or time.")
        conflicts = story_critic.conflicts(str(b.get("narration","")),
                                           {k:obj(p).get("after") for k,p in props.items()})
        if conflicts:
            ask("writer",tag+".semantic",loc+".narration","Does the action match the final prop states?",
                False," ".join(conflicts))
        prop_ok = all(ident(k) and fields(p,"before after") for k,p in props.items())
        ask("environment", tag+".props", loc+".props", "Are visible prop states clear and continuous?",
            isinstance(b.get("props"),dict) and prop_ok and
            (not same or all(k in props and obj(props[k]).get("before")==v for k,v in (previous_props or {}).items())),
            "Carry every existing prop's previous state into this beat, or declare a scene transition.")
        valid_visible = unique_strings(b.get("visible")) and bool(visible) and all(n in cast for n in visible if isinstance(n,str))
        ask("director", tag+".visible", loc+".visible", "Are all visible characters known and uniquely listed?",
            valid_visible, "List the actual on-screen cast from the lock.")

        focus_ok = camera.get("focus") in visible or camera.get("focus") in list(props) or camera.get("focus") == "environment"
        ask("camera", tag+".camera", loc+".camera", "Is the framing, movement, focus and story reason specified?",
            fields(camera,"framing movement focus reason") and focus_ok,
            "Choose a visible subject or prop and explain the shot's purpose.")
        ask("script_doctor", tag+".dialogue-list", loc+".dialogue", "Is speech explicitly separated from production narration?",
            isinstance(b.get("dialogue"),list), "Use a dialogue list; use [] for a silent beat.")
        spoken = []
        previous_end = 0
        for j, raw_line in enumerate(dialogue):
            line = obj(raw_line)
            lp=f"{loc}.dialogue[{j}]"
            key=f"{tag}.L{j+1}"
            who = line.get("speaker")
            actor = cast.get(who, {}) if isinstance(who,str) else {}
            voice = actor.get("voice")
            text = line.get("text")
            spoken.append(text if prose(text) else "")
            timing = (integer(line.get("start"),0,duration) and integer(line.get("end"),1,duration)
                      and previous_end <= line["start"] < line["end"])
            ask("voice", key+".voice", lp, "Does this line use the locked character voice, emotion and performance direction?",
                bool(voice) and line.get("voice")==voice and fields(line,"text delivery")
                and line.get("emotion") in EMOTIONS and number(line.get("pace",1),.7,1.35)
                and (who in visible or prose(line.get("offscreen_reason"))),
                "Restore the cast voice ID, emotion, pace and spoken words; explain off-screen speech.")
            ask("voice", key+".timing", lp, "Is speech inside its beat and free of dialogue overlap?",
                timing, "Retime the line using its real WAV length and leave space for the reply.")
            creative("voice", key+".delivery", lp,
                     "Does this exact line sound like this character, express the right emotion and leave room to react?",
                     "Adjust the words outside the locked cue, acting direction or timing without changing the voice.")
            if timing:
                previous_end=line["end"]
                seconds=(line["end"]-line["start"])/c["fps"]
                ask("script_doctor", key+".room", lp, "Could the text plausibly fit the allocated time?",
                    len(str(text).split()) <= max(1,seconds*4.2),
                    "Give the line more time or shorten it; final timing needs recorded audio.")
        combined = " ".join(spoken) if cue_kind=="spoken" else str(b.get("narration",""))
        present = cue in combined.casefold()
        ask("writer", tag+".payoff", loc, "Is the locked payoff withheld until its reveal and present at the reveal?",
            (present if stage=="reveal" else not present if not reveal_seen else True),
            "Restore the exact payoff cue at the reveal and remove earlier spoilers.")
        reveal_seen = reveal_seen or stage=="reveal"
        if stage=="reaction":
            ask("script_doctor", tag+".reaction", loc, "Is there a clear final reaction with time to register it?",
                not dialogue and duration >= math.ceil(.5*c["fps"]),
                "Keep the final reaction silent and hold it for at least half a second.")

        if stage=="reveal":
            # Include the next silent reaction in the landing window.
            following=obj(beats[i+1]) if i+1<len(beats) else {}
            gap=duration-previous_end
            if following and not following.get("dialogue") and integer(following.get("frames"),1,c["frames"]):
                gap+=following["frames"]
            if gap < math.ceil(c["fps"]*.5):
                ask("script_doctor",tag+".emotion",loc,"Is there space to register the reveal?",
                    False,"Leave half a second for the reveal or the next silent reaction.")

        # Every visible actor must have a complete, non-overlapping performance
        # track, even while another character speaks.
        ask("acting", tag+".motion-list", loc+".motions", "Are motion directions explicitly present?",
            isinstance(b.get("motions"),list) and bool(moves), "Describe each actor's action or motivated hold.")
        tracks={n:[] for n in visible if isinstance(n,str)}
        targets=set()
        for j, raw_move in enumerate(moves):
            m=obj(raw_move)
            p=f"{loc}.motions[{j}]"
            key=f"{tag}.M{j+1}"
            actor=m.get("actor")
            target=m.get("target")

            known_actor=isinstance(actor,str) and actor in tracks and actor in cast
            if known_actor:
                tracks[actor].append(m)
            target_ok=target in visible or target in list(props) or target in ("self","environment")
            ask("acting",key+".intent",p,"Is the performer, target, trigger, purpose, pose, path, gaze and expression clear?",
                known_actor and target_ok and m.get("kind") in MOTION_KINDS and
                m.get("expression") in MOODS and fields(m,"trigger purpose from to path gaze contact settle"),
                "Specify the action, its motivation, start/end pose, eye line, contact and settling.")
            times=[m.get(k) for k in ("start","peak","settled","end")]
            valid_times=all(integer(t,0,duration) for t in times)
            if valid_times:
                a,h,s,z=times
                valid_times=a<h<s<=z and z>a and (m.get("kind")!="hold" or m.get("from")==m.get("to"))
            if (known_actor and valid_times and isinstance(target,str) and
                    m.get("kind")!="hold" and prose(m.get("contact"))):
                targets.add(target)
            ask("acting",key+".phases",p,"Do anticipation, main action and settling fit the beat?",
                valid_times, "Give the motion ordered frame phases inside the beat. Holds keep the same pose.")
            creative("acting",key+".observed",p,
                     "Does this particular movement or hold have a believable trigger, physical path, gaze, weight and reaction?",
                     "Correct anticipation, balance, contact, eye line or settle for this movement.")
        current_poses={}
        for actor, track in tracks.items():
            ok = bool(track) and all(integer(m.get("start"),0,duration) and integer(m.get("end"),1,duration) for m in track)
            if ok:
                ordered=sorted(track,key=lambda m:m["start"])
                ok=(ordered[0]["start"]==0 and ordered[-1]["end"]==duration and
                    all(x["end"]==y["start"] and x.get("to")==y.get("from") for x,y in zip(ordered,ordered[1:])) and
                    (not same or actor not in (previous_poses or {}) or
                     previous_poses[actor]==ordered[0].get("from")))
                current_poses[actor]=ordered[-1].get("to")
            ask("acting",tag+".track."+actor,loc+".motions",
                f"Is {actor}'s complete performance track continuous, including listening and holds?",
                ok,"Fill gaps or overlaps and match the previous pose exactly.")
        ask("environment",tag+".contact",loc+".props","Does each changed prop have a planned interaction?",
            prop_ok and all(p["before"]==p["after"] or k in targets for k,p in props.items()),
            "Direct the actor who changes the prop and name it as their motion target.")

        sound_ok=bool(sounds) and all(fields(s,"description reason") and
                   obj(s).get("kind") in ("ambience","effect","silence","music") and
                   integer(obj(s).get("at"),0,max(0,duration-1)) for s in sounds)
        ask("sound",tag+".cues",loc+".sounds","Are sound cues or intentional silence timed and motivated?",
            isinstance(b.get("sounds"),list) and sound_ok,
            "Provide timed sound/ambience or silence with a dramatic reason.")
        creative("director",tag+".staging",loc,"Does the written narration, shot and acting deliver the locked beat without adding a different event?",
                 "Revise only this beat's direction while retaining its locked event.")
        previous_setting=scene
        previous_poses=current_poses
        previous_props={k:obj(p).get("after") for k,p in props.items()}

    return book.report(lock,draft,answers)


def questions(lock,draft):
    report=review(lock,draft)
    return dict(schema=SCHEMA, contract_sha256=report["contract_sha256"],
                draft_sha256=report["draft_sha256"], reviewer="",
                answers={r["id"]:dict(role=r["role"],where=r["where"],question=r["question"],
                                      verdict="pending",evidence="",fix="")
                         for r in report["questions"] if r["source"]=="reviewer"})
