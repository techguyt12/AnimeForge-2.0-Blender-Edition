"""Final review of the rendered Starlight cut, separate from screenplay approval."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from . import fingerprint, read, prose, obj, MIN_SCORE
from .package import verify_film_plan, artifacts


def file_hash(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def final_questions(package, plan_path, movie_path):
    plan=read(plan_path)
    a,_=verify_film_plan(package,plan)
    t=artifacts(a["lock"],a["draft"])["timeline.json"]
    questions={}
    def add(key,where,start,end,question):
        questions[key]=dict(where=where,start_frame=start,end_frame=end,
                            question=question,verdict="pending",evidence="",fix="")
    for i,b in enumerate(t["beats"]):
        start,end=b["start_frame"],b["end_frame"]
        add(f"B{i+1}",f"beats[{i}]",start,end,
            "Watch this beat. Do the setting, camera, background, visible event and sound match the approved direction?")
        for j,m in enumerate(b["motions"]):
            add(f"B{i+1}.M{j+1}",f"beats[{i}].motions[{j}]",start+m["start"],start+m["end"],
                f"Watch {m['actor']}: does the observed motion or hold match the directed path, expression, gaze, contact and settling?")
        for j,l in enumerate(b["dialogue"]):
            add(f"B{i+1}.L{j+1}",f"beats[{i}].dialogue[{j}]",start+l["start"],start+l["end"],
                f"Listen to {l['speaker']}: are the words, character voice, emotion, timing and lip movement right?")
    add("ending","story.ending",t["beats"][-1]["start_frame"],t["frames"],
        "Does the final reaction earn the locked ending and leave the intended audience feeling?")
    if "cinematic" in plan:
        from ..cinematic import creative_questions
        for j,(i,question) in enumerate(creative_questions(plan)):
            start=round(plan["shots"][i]["at"]*t["fps"])
            end=round(plan["shots"][i+1]["at"]*t["fps"]) if i+1<len(plan["shots"]) else t["frames"]
            add(f"C{j+1}",f"shots[{i}]",start,end,question)
    return dict(schema=1,approval_sha256=a["approval_sha256"],plan_sha256=fingerprint(plan),
                movie_sha256=file_hash(movie_path),fps=t["fps"],reviewer="",answers=questions)


def check_observations(template,supplied):
    bound=(isinstance(supplied,dict) and prose(supplied.get("reviewer")) and
           all(supplied.get(k)==template[k] for k in
               ("schema","approval_sha256","plan_sha256","movie_sha256","fps")))
    given=obj(obj(supplied).get("answers")) if bound else {}
    rows=[]
    for key,q in template["answers"].items():
        answer=obj(given.get(key))
        verdict=answer.get("verdict")
        valid=(verdict in ("pass","fail") and answer.get("where")==q["where"]
               and prose(answer.get("evidence")) and len(answer["evidence"].strip())>=20
               and (verdict=="pass" or prose(answer.get("fix"))))
        rows.append(dict(id=key,**dict(q,verdict=verdict if valid else "pending",
                       evidence=answer["evidence"] if valid else "",
                       fix=(answer.get("fix","") if valid else "Watch or listen to this exact range."))))
    passed=sum(r["verdict"]=="pass" for r in rows)
    percent=round(100*passed/len(rows),2)
    return dict(ok=bound and set(given)==set(template["answers"]) and passed==len(rows),
                percent=percent,passed=passed,total=len(rows),bound=bound,questions=rows)


def verify_technical(package, plan_path, movie_path):
    from ..cinema_api import unpack
    from ..soundtrack import mix
    from ..quality import evaluate, verify
    plan=read(plan_path)
    a,_=verify_film_plan(package,plan)
    if plan.get("artwork")!="starlight":
        raise ValueError("Final film verification currently supports Starlight masters only")
    expected=artifacts(a["lock"],a["draft"])["dialogue.json"]
    if not isinstance(plan.get("assets"),dict):
        raise ValueError("Use a self-contained .afilm with all WAV assets")
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        unpack(plan,root)
        actual=sorted((c for c in plan["audio"] if c.get("bus")=="dialogue"),key=lambda c:c["at"])
        for i,(e,v) in enumerate(zip(expected,actual),1):
            with wave.open(str(root/v["file"]),"rb") as w:
                end=v["at"]+w.getnframes()/w.getframerate()
            if end > e["until"]+1e-6:
                raise ValueError(f"Film dialogue {i} exceeds its approved slot; retime and review again")
        wav=root/"mix.wav"
        shapes={}
        mouths=mix(plan,root,wav,shapes)
        checks=evaluate(plan,root,wav,mouths,shapes)
        if checks.fixes:
            return checks.report("preflight",round(plan["fps"]*plan["duration"]))
        movie=root/"candidate.mp4"
        shutil.copyfile(movie_path,movie)
        return verify(checks,plan,wav,movie)


def final_review(package,plan_path,movie_path,observations):
    q=final_questions(package,plan_path,movie_path)
    creative=check_observations(q,observations)
    try:
        technical=verify_technical(package,plan_path,movie_path)
    except (OSError,ValueError,RuntimeError,TypeError,KeyError,ImportError,wave.Error,EOFError,subprocess.SubprocessError) as exc:
        technical=dict(ok=False,passed=0,total=1,percent=0,fixes=[str(exc)])
    unchanged=(q["movie_sha256"]==file_hash(movie_path) and q["plan_sha256"]==fingerprint(read(plan_path)))
    passed=creative["passed"]+technical["passed"]+int(unchanged)
    total=creative["total"]+technical["total"]+1
    percent=round(100*passed/total,2)
    return dict(schema=1,stage="final-film",ok=creative["ok"] and technical["ok"] and unchanged
                and percent>=MIN_SCORE,threshold=MIN_SCORE,percent=percent,passed=passed,total=total,
                approval_sha256=q["approval_sha256"],movie_sha256=q["movie_sha256"],
                plan_sha256=q["plan_sha256"],unchanged=unchanged,creative=creative,technical=technical)


def publish(package, plan_path, movie_path, observations, dest):
    """Release a fresh, reviewed candidate only after rerunning both gates."""
    report=final_review(package,plan_path,movie_path,observations)
    if not report["ok"]:
        raise ValueError(f"Master reviewer blocked final release ({report['percent']}%).")
    from . import write
    dest=Path(dest)
    if dest.exists():
        raise FileExistsError("Use a fresh release directory")
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder=Path(tmp)/"release"
        folder.mkdir()
        shutil.copyfile(movie_path,folder/"movie.mp4")
        plan=read(plan_path)
        if (file_hash(folder/"movie.mp4")!=report["movie_sha256"] or
                fingerprint(plan)!=report["plan_sha256"]):
            raise ValueError("Candidate changed during release; review it again")
        write(folder/"scene.afilm",plan)
        write(folder/"final-review.json",report)
        write(folder/"observations.json",observations)
        shutil.copytree(package,folder/"story")
        a,_=verify_film_plan(folder/"story",plan)
        if a["approval_sha256"]!=report["approval_sha256"]:
            raise ValueError("Screenplay package changed during release")
        folder.rename(dest)
    return report
