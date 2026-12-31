"""Keyframed actor controls and frame-synchronous speech shapes."""
from __future__ import annotations

import math
from .physics import number

SHAPES = ("rest", "closed", "teeth", "wide", "open", "round", "pucker", "bite", "tongue", "th", "smirk", "shout", "small", "grin")
MOODS = ("neutral", "determined", "angry", "surprised", "hurt", "smile", "laugh", "sly",
         "furious", "worried", "suspicious", "scared", "bored", "sad", "proud", "confused",
         "shocked", "focused", "tired", "disgusted", "delighted", "smug", "nervous", "relieved")
EYES = ("normal", "glare", "wide", "squint", "shut", "happy", "wink", "raised",
        "sleepy", "uneven", "dazed", "tiny", "stern", "soft", "pleading", "stare")

def speech_shapes(clip, edges, onset, rate, marks=(), *, emphasize=False):
    """Estimate mouth targets from level, voicing and spectral balance.

    Optional [seconds from clip start, shape] marks take precedence until the
    next mark. Use 'auto' to resume the acoustic estimate.
    """
    import numpy as np
    bins = np.fft.rfftfreq(2048, 1/rate)
    marks = sorted((number(t, "mouth time", 0, 120), shape) for t, shape in marks)
    if any(s not in SHAPES + ("auto",) for _, s in marks):
        raise ValueError("Unknown mouth shape")
    samples = clip.mean(axis=1)
    out = []
    current = "auto"
    index = 0
    for left, right in zip(edges, edges[1:]):
        center = max(0, min(len(samples)-1, (left+right)//2-onset))
        while index < len(marks) and center >= marks[index][0]*rate:
            current = marks[index][1]
            index += 1
        if current != "auto":
            out.append(current)
            continue
        block = samples[max(0, center-1024):center+1024]
        if np.mean(block**2) < .000016:
            out.append("rest")
            continue
        if emphasize:
            # Attenuate the fundamental before classifying vowels. Preserve the
            # original signal for silence detection, mouth opening and mixing.
            block = block[1:] - .96 * block[:-1]
        power = abs(np.fft.rfft(block*np.hanning(len(block)), n=2048))**2
        total = max(power.sum(), 1e-8)
        high = power[bins > 3600].sum()/total
        low = power[bins < 550].sum()/total
        mid = power[(bins > 1400) & (bins < 3200)].sum()/total
        out.append("teeth" if high > .24 else "closed" if low > .94 else
                   "wide" if mid > .26 else "round" if low > .57 else "open")
    return out


PHONES = {phone: shape for shape, group in {
    "closed":"M B P", "bite":"F V", "th":"TH DH", "tongue":"L",
    "round":"O AO OW OY", "pucker":"OO W UW UH R", "wide":"E EE IY EY IH Y",
    "open":"A AA AH AE AY AW", "small":"EH ER AX NG K G HH",
    "teeth":"S Z JH CH SH ZH T D N", "rest":"SIL SP", "auto":"AUTO"
}.items() for phone in group.split()}


def phone_marks(phones):
    """Accept clip-relative ARPAbet cues, including vowel stress digits."""
    result = []
    for t, token in phones:
        phone = token.upper().rstrip("012")
        if phone not in PHONES:
            raise ValueError(f"Unknown phone {token}")
        result.append([t, PHONES[phone]])
    return result


def between(keys, t, default, curve="ease"):
    """Interpolate numeric keys, including optional leading time before key 1."""
    if not keys:
        return default
    if t <= keys[0][0]:
        return keys[0][1:]
    for i, (a, b) in enumerate(zip(keys, keys[1:])):
        if a[0] <= t < b[0]:
            u = (t-a[0])/(b[0]-a[0])
            if curve == "flow":
                # Hermite tangents in seconds, damped to prevent reversals.
                left, right = keys[max(0,i-1)], keys[min(len(keys)-1,i+2)]
                out = []
                for j, (p, q) in enumerate(zip(a[1:], b[1:]), 1):
                    def tangent(x, y, z):
                        m = (y[j]-x[j])/max(1e-9,y[0]-x[0])
                        n = (z[j]-y[j])/max(1e-9,z[0]-y[0])
                        return 2*m*n/(m+n)*(b[0]-a[0]) if m*n > 0 else 0
                    out.append(p+(q-p)*u*u*(3-2*u) + u*(1-u)*(
                        (1-u)*tangent(left,a,b)-u*tangent(a,b,right)))
                return out
            if curve == "hold":
                return a[1:]
            if curve == "ease":
                u *= u*(3-2*u)
            elif curve == "attack":
                u = u**3
            elif curve == "release":
                u = 1-(1-u)**3
            elif curve == "overshoot":
                u = 1+(u-1)**2*(2.6*u-1)
            elif curve != "linear":
                raise ValueError("Unknown interpolation curve")
            return [p+(q-p)*u for p, q in zip(a[1:], b[1:])]
    return keys[-1][1:]


def held(keys, t, default):
    for at, value in reversed(keys):
        if at <= t:
            return value
    return default


def acting(track, t, voice, level):
    mood = held(track.get("faces", []), t, "neutral")
    shape = held(track.get("lips", []), t, "auto")
    if shape == "auto":
        shape = voice
    if shape not in SHAPES or mood not in MOODS:
        raise ValueError("Unknown expression or speech shape")
    blink = any(abs(t-event) < .046 for event in track.get("blinks", []))
    if track.get("eyelids"):
        from .gestures import lid
        blink = blink or lid(track, t) >= .96
    gaze = between(track.get("gaze", []), t, (0, 0))
    return mood, shape, level, blink, gaze


def body_offset(track, t):
    x, y, roll, scale = between(track.get("body", []), t, (0, 0, 0, 1))
    return (number(x, "body x", -4096, 4096), number(y, "body y", -4096, 4096),
            math.radians(number(roll, "body roll", -720, 720)),
            number(scale, "body scale", .1, 5))


def sample_joints(keys, t, follow=.5, curve="ease", arc=0, stagger=0):
    """Keep planted feet on time, anticipate at the pelvis and trail the head."""
    joints = between(keys, t, [], curve)
    if len(joints) != 21:
        raise ValueError("A pose needs ten joint pairs and head tilt")
    # Independent anticipation for the pelvis, chest and elbows. Never lead a contact.
    lead = number(stagger, "stagger", 0, .25)
    if lead and curve != "hold":
        for i, factor in ((2, 1), (0, .55), (12, .3), (16, .3)):
            joints[i:i+2] = between(keys, t+lead*factor, [], curve)[i:i+2]
    delay = number(follow, "follow through", 0, 1)*.085
    if delay:
        past = between(keys,t-delay,joints,curve)
        if not lead:
            joints[2:4] = between(keys,t+delay*.6,joints,curve)[2:4]
        joints[20] = past[20] + max(-9,min(9,(past[0]-joints[0])*.24))
        for index in (12,13,16,17):
            joints[index] += .33*(past[index]-joints[index])
    if arc and curve != "hold":
        for a,b in zip(keys,keys[1:]):
            if a[0] <= t < b[0]:
                u = (t-a[0])/(b[0]-a[0])
                for i in (14,18):
                    joints[i+1] -= min(1,math.dist(a[i+1:i+3],b[i+1:i+3])/80)*4*u*(1-u)*arc
                break
    return joints
