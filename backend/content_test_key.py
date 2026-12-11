"""Answer keys and reviewer rubrics for the content writing test.

Kept on the server on purpose: the questions live in frontend/content-test-config.js, which anyone can
read in the browser, so the keys and rubrics must not be there. Used by routes/content_test.py to put
points and "what a 3 looks like" next to each answer in the emailed Excel sheet.
Taken from the MMGA Proof screening test.
"""
import difflib

TARGET = "Vada pav at Ghatkopar station tastes better after a bad day."

# multiple-choice points, by option id (the options are shuffled on screen, the ids are not)
A_KEY = {
    "A1": {"a": 0, "b": 2, "c": 3, "d": 0},
    "A2": {"a": 0, "b": 1, "c": 3, "d": 0},
    "A3": {"a": 1, "b": 3, "c": 0, "d": 0},
    "A4": {"a": 1, "b": 3, "c": 0, "d": 0},
    "A5": {"a": 3, "b": 0, "c": 3, "d": 1},
}
C4_PICK = {"A": 0, "B": 2}      # the reason is scored by a person, 0 or 1
# "Your eye" A/B questions: the better image (frontend/taste/, made by scripts/make_taste_images.py).
# Counted and shown on its own, deliberately NOT part of the score or the pass mark.
T_KEY = {"T1": "q7m2", "T2": "b5t6", "T3": "n2w8", "T4": "z6j5", "T5": "m8v2",
         "T7": "v6c2", "T8": "e4n7", "T9": "r2y8", "T10": "g8h2",
         # designer test "Craft" pairs (same content, two layouts; something small is off in the other one)
         "E1": "e2p7", "E2": "k4t3", "E3": "c4g3", "E4": "u6c1", "E5": "w7f6", "E6": "k1g4"}
# Graded image questions: {question id: {image file: marks}} (4 options = 3,2,1,0; 3 options = 2,1,0).
# An id here overrides T_KEY: the pick earns that image's marks. Filled in from the reviewer's marking.
T_MARKS = {
    "T7": {"v6c2": 3, "s9w4": 2, "l3k5": 1, "x1d8": 0},
    "T5": {"m8v2": 3, "j9q6": 2, "t4g9": 1, "e7b2": 0},
    "V3": {"n2x2": 2, "d5t3": 1, "s7f7": 0},
    "V5": {"t2f5": 2, "i3p4": 1, "c1i2": 0},
    "E1": {"e2p7": 1, "f7a4": 0},
    "E2": {"l5l9": 1, "k4t3": 0},
    "E3": {"c4g3": 1, "m7s6": 0},
    "E4": {"u6c1": 1, "e3r5": 0},
    "E5": {"w7f6": 1, "b5g8": 0},
    "E6": {"k1g4": 1, "b1l8": 0},
}

# Ranking questions: the owner's correct order, most important first. 1 mark for an item in its place,
# half a mark when it is one place off, nothing otherwise (an item left unplaced earns nothing).
RANK_KEY = {
    "D1": ["Understanding the brief and objective", "Research and references", "Concept / creative idea",
           "Timeline and deadline", "Brand alignment", "Visual aesthetics and design direction",
           "Tools and software selection", "Execution, review and refinement"],
}


def rank_points(qid, order):
    key = RANK_KEY[qid]
    got = [str(x).strip().lower() for x in (order or [])]
    pts = 0.0
    for i, item in enumerate(key):
        if item.lower() in got:
            d = abs(got.index(item.lower()) - i)
            pts += 1.0 if d == 0 else 0.5 if d == 1 else 0.0
    return pts


SCALE = "0 missing, generic or blames others. 1 fine, anyone could have written it. 2 specific and theirs. 3 specific and surprising."

RUBRIC = {
    "Q0": "Not scored. Used for typing speed.",
    "P1": "Not scored. Money expectations, for HR.",
    "P2": "Not scored.",
    "A6": "Not scored. Look at what they put first (e.g. 'Being right' first: ask about coachability).",
    "B1": '3: specific, recent, explains why it is funny. 0: "memes", generic.',
    "B2": '3: a real, named ad plus a sharp, opinionated reason. 0: vague, or "all ads are annoying".',
    "B3": "3: funny and self aware, not fishing for compliments. 0: humblebrag.",
    "B4": '3: owns part of the decision, specific, calm about the employer. 0: blame language ("toxic", "they didn\'t value me") with no specifics.',
    "B5": '3: a real flaw plus what they do about it. 0: "I\'m a perfectionist" or "I work too hard".',
    "B6": '3: first person ("I"), concrete actions, told someone early. 0: someone else\'s mistake, or no action.',
    "B7": '3: specific, honest, shows a direction and self awareness. 0: generic ("grow in a reputed organisation").',
    "B8": "3: names something specific MMGA made or stands for and ties it to who they are. 0: could be pasted into any agency application.",
    "B9": "3: sharp or funny, sounds like a person, readable in 3 seconds at 60 km/h. 0: bland, empty or a list of hashtags.",
    "T1": "Pick = 1 point (automatic). Good reason: location, timings, what they sell, a clear link; no off-brand tiles.",
    "T2": "Pick = 1 point (automatic). Good reason: says the product and price, one button, nothing competing.",
    "T3": "Pick = 1 point (automatic). Good reason: specific, readable at a glance, makes you want the answer.",
    "T4": "Pick = 1 point (automatic). Good reason: one offer, one deadline, readable in two seconds.",
    "T5": "Pick = 1 point (automatic). Good reason: calm colour, space, no shouting; fits 'premium, quiet'.",
    "T7": "Pick = 1 point (automatic). Good reason: one idea, says the service and area, readable at speed.",
    "T8": "Pick = 1 point (automatic). Good reason: owns it, fixes it now, clear next step with a time, no blaming or jokes.",
    "T9": "Pick = 1 point (automatic). Good reason: personal, refers to his class, one easy yes, no pressure or price dump.",
    "T10": "Pick = 1 point (automatic). Good reason: speaks to the reader, a specific surprise, a reason to swipe.",
    "T6": "3: two high-impact fixes with how: name/bio say grooming and the area; booking or price link instead of linktree; highlights that answer prices, services, location; grid shows before/after, reviews, offer, not only cute faces. 1: one real fix. 0: 'make it nicer'.",
    "C1": "3: three genuinely different angles, at least one you would stop scrolling for, star on the strongest. 1: rewordings of one idea. 0: corporate lines.",
    "C2": '3: a real tension or insight (e.g. "the fan you never notice until it squeaks at 2 AM") plus a line built on it. 0: feature list.',
    "C4": "Pick B = 2 points (automatic). Score the REASON 0 or 1: 1 if it names specificity, tension or truth.",
    "C5": "3: respectful, confident, offers value beyond money (product, repost, long term deal, story add on), names a clear number. 0: begging or bullying.",
    "C6": '3: sensible split with a reason, a specific offline idea that also creates content (not "put up flyers"), an online idea that fits the audience. 0: generic.',
    "C7": "3: lock scripts, then shot list, then location/talent/props confirmed, then call sheet with timings, then backup plan (order and completeness). 0: vague.",
    "C8": "3: the change shows an eye (light, texture, colour, props) and fits the brief. 0: vague or no change.",
    "C9": '3: ideas fit an agency voice (culture, process, work), references show taste, twist not copy. 0: "5 tips for marketing".',
    "C10": '3: ambitious but defensible number, moves are specific, repeatable and fit an agency voice. 0: "post consistently, use hashtags, collaborate".',
    # communication designer test (/mmga-design): read by a person, nothing here is scored automatically
    "D1": "Order: understanding the brief and objective, research and references, concept / creative idea, timeline and deadline, brand alignment, visual aesthetics and design direction, tools and software selection, execution/review/refinement. Judge the reasoning too: good answers say it changes by project (e.g. deadline-heavy or brand-led work) and name a real make-or-break (clarity of idea / knowing the objective); weak answers put aesthetics first with no reason or say 'all are important'.",
    "V0": "Not scored. Read for taste: specific reasons (a scene, a frame, a performance, a moment) show how they look and listen; 'it is nice' or 'everyone likes it' shows nothing. Use it as a conversation starter in the interview.",
    "V1": "3: three real brands with a specific reason (system, colour, type, consistency, tone), not just 'looks clean' or 'I like it'. Mix of well known and unexpected shows taste. 0: generic reasons.",
    "V2": "3: keeps what works (the idea, the feeling), changes composition, colour, type, story or context for the brand, mentions not copying. 1: only recolours. 0: would recreate it as is.",
    "L1": "Not scored. Open the Banner sheet: their banner next to the finished one. Look for: one clear focal point (the title), hero and villain facing in towards the middle with the title between them, the green panel anchoring the bottom centre with price/dates/age/cities inside it and the QR beside it, logos small in the top corners, even margins, nothing clipped, sensible layering (hero and villain behind the panel and title). Weak: pieces left in the starting pile, overlapping text, stretched pieces, tiny QR, no hierarchy. A bold different idea is fine if it is clean.",
    "L2": "Not scored. They made the key image with AI from the Omotec 'Hop to the new spot' brief and pasted a link plus their prompt. Open the link. Look for: the brief's ingredients all present (child leaping across shopfronts, big orange location pins, toy-brick planes, sunset skyline, orange and blue brand colours), clear empty room left for the headline, a prompt with subject, mood, lighting, composition and what to avoid, and a sensible next fix (hands, text artefacts, consistency) instead of just re-rolling.",
 "M1": "3: sorts by deadline and effort, locks the brief first, builds one system or template, schedules a review before sending, keeps a buffer. 0: 'work fast' or 'stay late'.",
    "M2": "3: asks the client or lead, researches the brand and competitors, builds a quick mood board and confirms it before designing. 0: starts designing from guesses.",
    "M3": "3: flags it, tries to bring the idea inside the guidelines, shows the lead both versions and lets the brand decide. 1: drops the idea quietly. 0: ships it anyway.",
    "I1": "Look for: real tools (Midjourney, Firefly, DALL-E, Leonardo, Flux, ComfyUI, Photoshop generative fill); a structured prompt (subject, setting, camera/lens, lighting, style, mood, aspect ratio); control through reference images, seeds, negative prompts, inpainting, upscaling and finishing in Photoshop. 0: 'type futuristic city'.",
    "I2": "3: changes the prompt in a structured way, uses reference images or a different model, edits or composites parts instead of restarting, knows when to stop. 0: keeps regenerating the same prompt.",
    "I3": "3: fixed style prompt or style reference/seed, locked palette and layout system, changes only the concept per piece, same model and settings, final pass in a design tool. 0: ten independent prompts.",
    "S1": "3: breaks the reference down, recreates the core idea, simplifies or finds another way (stock, 3D, AI, photo), tells the lead early. 0: spends the whole day stuck, or copies badly.",
    "S2": "3: asks the lead which matters more, checks effort and impact, plans the day and communicates openly. 0: silently drops one, or promises both.",
    "V3": "No right pick (not automatic). Good: a pick tied to the brief (premium, a Rs 2,500 gift) with a specific reason about restraint, product, type or space; names another brand the louder or softer posts would suit; the change is small and precise, not 'make it better'.",
    "V4": "Three picks (not automatic). Good: three shots that tell one story in a sequence (build-up, tension, release) and a one-line story that matches the picks. Weak: three similar frames, or a story that has nothing to do with the picks.",
    "V5": "No right pick (not automatic). Good: reasoning about gift feel, shelf and thumbnail impact, price point, and the audience (25 to 35, online). Weak: 'it looks nice'.",
    "V6": "3: a named, real thing and a specific design reason (hierarchy, type, spacing, consistency) that shows a trained eye. 0: 'it's boring' or taste with no reason.",
    "V7": "3: three real, specific saves with a reason that names what they noticed (craft, idea, type, colour, system). Check the links open. 0: generic or the same brand three times.",
    "E1": "Pick = 1 point (automatic). The right one has no single stranded word on the last line of the heading (the other leaves 'coffee.' alone). Good flaw answers name the orphan/widow.",
    "E2": "Pick = 1 point (automatic), per the owner's marking (the first version of this key had the other layout as right). Check what separates the two: left aligned vs justified, which opens uneven gaps ('rivers') in a narrow column.",
    "E3": "Pick = 1 point (automatic). The other wordmark is horizontally stretched (distorted letterforms). Good answers say stretched, squashed or distorted type.",
    "E4": "Pick = 1 point (automatic). The right one uses proper curly quotes, an en dash and a middle dot; the other has straight quotes and a hyphen with spaces.",
    "E5": "Pick = 1 point (automatic). The right one lines up its image, heading, text and button on one left edge; the other has small left-edge differences a developer would have to guess.",
    "E6": "Pick = 1 point (automatic). The right one has comfortable line spacing and a controlled line length; the other is tight and runs too wide.",
    "S3": "3: asks sharp questions, writes the brief back, builds quick rough options and confirms the direction before polishing. 0: guesses and delivers a polished wrong design.",
}


def auto_points(qid, fields):
    """Points a question earns without a human, or None when a person has to score it."""
    f = fields or {}
    if qid in A_KEY:
        c = f.get("choice")
        return A_KEY[qid].get(str(c), 0) if c is not None else 0
    if qid == "C4":
        c = f.get("choice")
        return C4_PICK.get(str(c), 0) if c is not None else 0
    if qid in RANK_KEY:
        return rank_points(qid, f.get("order"))
    if qid in T_MARKS:
        return T_MARKS[qid].get(f.get("pick"), 0)
    if qid in T_KEY:
        return 1 if f.get("pick") == T_KEY[qid] else 0
    return None


def eye_score(by_id):
    """(marks earned, marks possible) on the image questions; None for tests taken without them."""
    asked = [i for i in list(T_MARKS) + list(RANK_KEY) + [k for k in T_KEY if k not in T_MARKS] if i in by_id]
    if not asked:
        return None
    top = lambda i: len(RANK_KEY[i]) if i in RANK_KEY else max(T_MARKS[i].values()) if i in T_MARKS else 1
    return sum(auto_points(i, (by_id.get(i) or {}).get("fields")) for i in asked), sum(top(i) for i in asked)


def image_rows(qs):
    """One row per image question that was asked: what they picked, the best pick, the marks. For the reviewer's answer key."""
    out = []
    for q in qs or []:
        qid, f = q.get("id"), q.get("fields") or {}
        if qid not in T_MARKS and qid not in T_KEY and qid not in RANK_KEY and not (q.get("ab") and "pick" in f):
            continue
        pick = f.get("pick") or ""
        if qid in RANK_KEY:
            pick = " > ".join(f.get("order") or [])
            best, top = " > ".join(RANK_KEY[qid]), len(RANK_KEY[qid])
        elif qid in T_MARKS:
            best, top = max(T_MARKS[qid], key=T_MARKS[qid].get), max(T_MARKS[qid].values())
        elif qid in T_KEY:
            best, top = T_KEY[qid], 1
        else:
            best, top = "", None
        row = {"id": qid, "label": q.get("label") or qid, "pick": pick, "best": best, "max": top,
               "marks": auto_points(qid, f) if top is not None else None,
               "marks_by_image": T_MARKS.get(qid) or ({T_KEY[qid]: 1} if qid in T_KEY else {})}
        if qid in RANK_KEY:
            row["rank"] = True
            row["pick_list"] = [str(x) for x in (f.get("order") or [])]
            row["best_list"] = list(RANK_KEY[qid])
        out.append(row)
    return out


B_IDS = ["B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B9"]
REV = B_IDS + ["C1", "C2", "C4", "C5", "C6", "C7", "C8", "C9", "C10"]     # scored 0-3 by a person or the AI (C4 reason is 0-1)
PASS_MARK = 60


def _words(s):
    return len((s or "").split())


def estimate_scores(answers):
    """Last-resort scores from answer length only (the live site does the same when its AI is down)."""
    out = {}
    for i in REV:
        w = _words((answers or {}).get(i))
        out[i] = {"s": (1 if w > 3 else 0) if i == "C4" else (0 if w < 3 else 1 if w < 12 else 2),
                  "why": "Estimated from length. Reviewer to confirm."}
    return out


def ai_scores(questions, answers):
    """Ask the cheap model to score each reviewer question 0-3 with its rubric. Returns {id:{s,why}} or raises."""
    import json
    import re
    import llm_openrouter as lo
    if not lo.enabled():
        raise RuntimeError("no AI model configured")
    items = [{"id": i, "question": (questions.get(i) or {}).get("label", i), "rubric": RUBRIC.get(i, ""),
              "answer": (answers or {}).get(i) or "(no answer)"} for i in REV]
    prompt = ("You are scoring a hiring screening test for MMGA, a creative and marketing agency in Mumbai, for a "
              "Creative Producer / Campaign Lead role. Be strict and fair. Score each answer 0 to 3 using its rubric and "
              "these anchors: 0 = missing, generic, corporate, or blames others. 1 = fine, but anyone could have written it. "
              "2 = specific, sound, clearly theirs. 3 = specific and surprising, you would remember it tomorrow. "
              "For C4 score only 0 or 1. An empty answer is 0. Typos do not matter.\n\n"
              'Return ONLY a JSON array, no prose: [{"id":"B1","score":2,"why":"max 14 words, plain English"}]\n\n'
              + json.dumps(items, ensure_ascii=False))
    resp = lo.create(system="You score hiring tests. Reply with JSON only.", tools=[],
                     messages=[{"role": "user", "content": prompt}], max_tokens=3000)
    txt = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
    arr = json.loads(re.search(r"\[[\s\S]*\]", txt).group(0))
    out = {}
    for r in arr:
        if isinstance(r, dict) and r.get("id") in REV:
            top = 1 if r["id"] == "C4" else 3
            try:
                out[r["id"]] = {"s": max(0, min(top, int(round(float(r.get("score") or 0))))), "why": str(r.get("why") or "")[:140]}
            except (TypeError, ValueError):
                pass
    if not out:
        raise ValueError("no scores in the AI reply")
    return out


def compute(scores, by_id):
    """The screening result, same formulas as the MMGA Proof test (attitude 35%, personality 25%, skill 40%)."""
    S = lambda i: (scores.get(i) or {}).get("s", 0)
    auto = {i: (auto_points(i, (by_id.get(i) or {}).get("fields")) or 0) for i in A_KEY}
    c4auto = auto_points("C4", (by_id.get("C4") or {}).get("fields")) or 0
    att = sum(auto.values()) / 15
    pers = sum(S(i) for i in B_IDS) / (len(B_IDS) * 3)
    c4 = c4auto + S("C4")
    script = (S("C1") + c4) / 6
    ideas = (S("C2") + S("C6") + S("C9") + S("C10")) / 12
    execu = (S("C5") + S("C7") + S("C8")) / 9
    skill = 0.45 * script + 0.35 * ideas + 0.20 * execu
    score = round(100 * (0.35 * att + 0.25 * pers + 0.40 * skill))
    gate = (S("C1") + c4) / 2 < 2
    if att < 0.6:
        verdict, reason, ok = "Do not advance", "Attitude is below 60%. Hard stop, whatever the total.", False
    elif gate:
        verdict, reason, ok = "Do not advance", "Script gate: C1 and C4 average below 2.", False
    elif score >= PASS_MARK:
        verdict, reason, ok = "Advance to Stage 2", "Above the pass mark. Book the live sprint.", True
    elif score >= PASS_MARK - 10 and skill >= 0.75:
        verdict, reason, ok = "Advance to Stage 2", "Borderline total, but skill is strong enough.", True
    else:
        verdict, reason, ok = "Do not advance", f"Below the pass mark of {PASS_MARK}.", False
    return {"score": score, "att": round(att, 3), "pers": round(pers, 3), "script": round(script, 3), "ideas": round(ideas, 3),
            "exec": round(execu, 3), "skill": round(skill, 3), "gate": gate, "verdict": verdict, "reason": reason, "advance": ok,
            "scores": scores}


def score_submission(answers, meta):
    """Full result for one stored test: AI scores when a model is configured, else length estimates. Never raises."""
    qs = (meta or {}).get("questions") or []
    by_id = {q.get("id"): q for q in qs}
    source = "ai"
    try:
        scores = ai_scores(by_id, answers)
    except Exception:
        scores, source = {}, "estimate"
    missing = [i for i in REV if i not in scores]
    if missing:
        est = estimate_scores(answers)
        for i in missing:
            scores[i] = est[i]
        source = "estimate" if source == "estimate" else "ai+estimate"
    res = compute(scores, by_id)
    res["source"] = source
    eye = eye_score(by_id)
    if eye:
        res["eye"] = f"{eye[0]} of {eye[1]}"
    return res


def fit(result):
    """A short, candidate-facing message about what kind of fit they are, from the pillar scores."""
    r = result or {}
    att, pers = r.get("att", 0), r.get("pers", 0)
    area = {"script": r.get("script", 0), "ideas": r.get("ideas", 0), "exec": r.get("exec", 0)}
    top = max(area, key=area.get)
    if att < 0.6:
        return {"label": "A different working style",
                "text": "Your gut-check answers point to a working style that is not quite what this role needs right now. That is a fit question, not a verdict on your talent."}
    if r.get("advance") and min(area.values()) >= 0.6 and pers >= 0.5:
        return {"label": "The all-rounder",
                "text": "You are strong across script, ideas and execution, and your answers sound like a person we would enjoy working with. A rare mix."}
    base = {
        "script": ("The storyteller", "Your strength is the line and the script: sharp angles, a good ear, and a feel for what makes people stop scrolling."),
        "ideas": ("The ideas engine", "Your strength is thinking: you find the tension in a brief and turn it into campaigns and series that go beyond the obvious."),
        "exec": ("The operator", "Your strength is making it happen: budgets, shoots, negotiations and the order things must be done in. Producers like you keep a campaign alive."),
    }[top]
    extra = " We also liked how you showed up as a person." if pers >= 0.6 else ""
    if not r.get("advance"):
        return {"label": base[0], "text": base[1] + " For this particular role the overall score fell short of what we need right now." + extra}
    return {"label": base[0], "text": base[1] + extra}


def typing_speed(text, seconds_used):
    """(words per minute, accuracy %) for the typing question, or (None, None) when there is nothing to measure."""
    text = (text or "").strip()
    if not text or not seconds_used:
        return None, None
    ratio = difflib.SequenceMatcher(None, TARGET.lower(), text.lower()[: len(TARGET) + 20]).ratio()
    correct = ratio * min(len(TARGET), len(text))
    wpm = (correct / 5.0) / (max(seconds_used, 1) / 60.0)
    return round(wpm), round(ratio * 100)
