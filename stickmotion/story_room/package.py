"""Checked handoffs. Story approval cannot be inherited across revisions."""
from __future__ import annotations

import math
from pathlib import Path
from tempfile import TemporaryDirectory

from . import (review, contract_of, fingerprint, read, write, SCHEMA, prose, obj)


def timestamp(frame, fps):
    ms=round(1000*frame/fps)
    return f"{ms//60000:02}:{ms//1000%60:02}.{ms%1000:03}"


def artifacts(lock,draft):
    c=contract_of(lock)
    timeline=[]
    dialogue=[]
    script=[f"# {c['title']}", "", f"**Purpose:** {c['message']}",
            f"**Ending:** {c['ending']['outcome']}", "", "## Screenplay", ""]
    cursor=0
    fps=c["fps"]
    for b,s in zip(draft["beats"],reversed(c["backward"])):
        end=cursor+b["frames"]
        timeline.append(dict(b,stage=s["stage"],event=s["event"],start_frame=cursor,end_frame=end))
        script.extend([f"### {b['id']} | {timestamp(cursor,fps)} – {timestamp(end,fps)}",
                       "",f"*{b['narration']}*","",
                       f"**Setting:** {b['setting']['place']}, {b['setting']['time']}. "
                       f"{b['setting']['lighting']} {b['setting']['background']} "
                       f"{b['setting']['movement']} Room tone: {b['setting']['ambience']}", "",
                       f"**Blocking:** {b['blocking']}", "",
                       f"**Camera:** {b['camera']['framing']}, {b['camera']['movement']}. "
                       f"Focus on {b['camera']['focus']}. {b['camera']['reason']}", ""])
        if b["props"]:
            script.extend(["**Props:**", ""])
            for name,prop in b["props"].items():
                script.append(f"- {name}: {prop['before']} → {prop['after']}.")
            script.append("")
        for m in b["motions"]:
            script.append(f"- {timestamp(cursor+m['start'],fps)}–{timestamp(cursor+m['end'],fps)} "
                          f"**{m['actor']}** ({m['expression']}, {m['kind']}): {m['path']} "
                          f"Gaze: {m['gaze'].rstrip('.')}. Contact: {m['contact'].rstrip('.')}. "
                          f"Settle: {m['settle']}")
            script.append(f"  - Trigger: {m['trigger']} Purpose: {m['purpose']} "
                          f"From: {m['from']}. To: {m['to']}.")
            script.append(f"  - Peak at {timestamp(cursor+m['peak'],fps)}; "
                          f"settled at {timestamp(cursor+m['settled'],fps)}.")
        script.append("")
        for line in b["dialogue"]:
            at=cursor+line["start"]
            until=cursor+line["end"]
            script.append(f"**{timestamp(at,fps)}–{timestamp(until,fps)} {line['speaker']}** ({line['emotion']}; "
                          f"{line['delivery']}) — {line['text']}")
            script.append("")
            row=dict(speaker=line["voice"],character=line["speaker"],text=line["text"],
                     emotion=line["emotion"],pace=line.get("pace",1),
                     at=at/fps,until=until/fps,beat=b["id"])
            if prose(line.get("spoken")):
                row["spoken"]=line["spoken"]
            dialogue.append(row)
        for sfx in b["sounds"]:
            script.append(f"- Sound {timestamp(cursor+sfx['at'],fps)}: {sfx['description']} "
                          f"({sfx['kind']}). {sfx['reason']}")
        script.append("")
        cursor=end
    return {"timeline.json":dict(schema=SCHEMA,title=c["title"],fps=fps,
                                 frames=cursor,duration=cursor/fps,beats=timeline),
            "dialogue.json":dialogue,"screenplay.md":"\n".join(script)+"\n"}


def approve(lock,draft,answers,dest):
    report=review(lock,draft,answers)
    if not report["ok"]:
        raise ValueError(f"Master reviewer blocked production ({report['percent']}%). "
                         "Run review and repair the listed questions.")
    dest=Path(dest)
    if dest.exists():
        raise FileExistsError("Use a fresh approval directory")
    handoffs=artifacts(lock,draft)
    source=dict(schema=SCHEMA,lock=lock,draft=draft,answers=answers)
    approval=dict(source,approval_sha256=fingerprint(source))
    outputs=dict(handoffs,**{"approval.json":approval,"review.json":report})
    dest.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder=Path(tmp)/"package"
        folder.mkdir()
        for name,value in outputs.items():
            if name.endswith(".md"):
                (folder/name).write_bytes(value.encode("utf8"))
            else:
                write(folder/name,value)
        folder.rename(dest)
    return report


def verify_package(folder):
    folder=Path(folder)
    a=read(folder/"approval.json")
    source={k:v for k,v in a.items() if k!="approval_sha256"}
    if a.get("approval_sha256")!=fingerprint(source) or a.get("schema")!=SCHEMA:
        raise ValueError("Approval content changed")
    report=review(a["lock"],a["draft"],a["answers"])
    if not report["ok"] or read(folder/"review.json")!=report:
        raise ValueError("Master review is missing, stale or did not pass")
    for name,value in artifacts(a["lock"],a["draft"]).items():
        equal=((folder/name).read_bytes()==value.encode("utf8")) if name.endswith(".md") else read(folder/name)==value
        if not equal:
            raise ValueError(f"{name} changed; repair and approve a new revision")
    return a,report


def verify_film_plan(folder,plan):
    """Check correspondence with the approved screenplay before renderer checks.

    Actual pose quality is assessed in the movie review, never inferred from
    matching a transcript or the textual motion descriptions.
    """
    a,report=verify_package(folder)
    c=contract_of(a["lock"])
    expected=artifacts(a["lock"],a["draft"])["dialogue.json"]
    if plan.get("fps")!=c["fps"] or not isinstance(plan.get("duration"), (int, float)) or not math.isfinite(plan["duration"]) or abs(plan["duration"]-c["frames"]/c["fps"])>1e-6:
        raise ValueError("Film timing differs from the approved story")
    actual=sorted((cue for cue in plan.get("audio",[]) if cue.get("bus")=="dialogue"),
                  key=lambda cue:cue["at"])
    if len(expected)!=len(actual):
        raise ValueError("Film dialogue count differs from the approved screenplay")
    for i,(e,v) in enumerate(zip(expected,actual),1):
        if v.get("speaker")!=e["character"] or v.get("line")!=e["text"]:
            raise ValueError(f"Film dialogue {i} differs from the approved character or words")
        if not e["at"]-1e-6 <= v["at"] < e["until"]:
            raise ValueError(f"Film dialogue {i} starts outside its approved time slot")
    seen=set()
    for beat in a["draft"]["beats"]:
        seen.update(beat["visible"])
    declared=plan.get("ensemble",plan.get("actors",list(obj(plan.get("cast")))))
    if not isinstance(declared,list) or not all(isinstance(n,str) for n in declared):
        raise ValueError("Film cast must be a list of character IDs")
    if "ensemble" in plan and "actors" in plan and plan["actors"]!=declared:
        raise ValueError("Film actors and ensemble disagree")
    if len(set(declared))!=len(declared) or set(declared)!=seen:
        raise ValueError("Film cast differs from the approved visible characters")
    return a,report
