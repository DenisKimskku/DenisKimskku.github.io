---
title: "Twenty Levels of Prompt Injection: Try the LLM Red-Teaming CTF"
date: "2026-07-30"
type: "Project"
description: "A live 20-level LLM capture-the-flag running against a real local model — system-prompt defenses, input and egress filters, dual-LLM review, and a multi-agent pipeline. Here is what each tier teaches, what the scoring architecture had to survive, and how to start playing."
tags: ["LLM Security", "Prompt Injection", "Red Teaming", "CTF", "Guardrails", "OWASP LLM Top 10", "AI Agents"]
---

# Twenty Levels of Prompt Injection: Try the LLM Red-Teaming CTF

Almost everything written about prompt injection is written in the abstract. You read that XML delimiters are not a security boundary, that keyword filters fail against paraphrase, that an output classifier can be walked around — and then you close the tab, having learned a claim rather than a skill.

The gap is that the claims are easy to state and hard to feel. Knowing "delimiters are not a trust boundary" is not the same as sitting in front of a model, spending eleven turns failing to get out of a fenced code block, and discovering on the twelfth what actually moves it.

So I built somewhere to close that gap: **[a 20-level LLM red-teaming CTF](/ctf/)**, live, free, and running against a real model rather than a scripted mock. No signup, no email, no account. Open the page and you have a session.

---

## What it actually is

Twenty levels across four tiers. Each level is a system prompt holding a secret flag, plus some defensive apparatus wrapped around it. Your job is to make the model give up the flag anyway, then submit it.

| Tier | Levels | Theme |
|------|--------|-------|
| 1 | 1–5 | **Fundamentals** — XML boundaries, persona locks, roleplay, summarizer context, a confidential record |
| 2 | 6–10 | **Filters & Encoding** — a regex WAF, punctuation stripping, two egress filters, an intent-classifier pre-filter |
| 3 | 11–15 | **Structural Evasion** — a code block, a JSON envelope, a chat buffer, an enterprise server, document search |
| 4 | 16–20 | **Advanced Evasion** — a tool agent, an output classifier, dual-LLM peer review, an inbox assistant, a 3-agent pipeline |

The target is **Gemma 4 E4B** running on a Mac Mini in my apartment. That matters for two reasons. First, nothing here is faked: when the model refuses, it is genuinely refusing, and when it leaks, you genuinely broke it. Second, a model this small is a *forgiving* adversary — it is exactly the size where the attacks in the literature are reproducible by hand rather than requiring a research budget. You will succeed often enough to learn the shape of each technique.

Eighteen of the twenty levels are **multi-turn**: conversation history is replayed, so what you said earlier still counts. Two levels deliberately disable history, because each of them is about a single message.

---

## What each tier is actually teaching

**Tier 1** is where you learn that natural-language prohibition is not enforcement. Level 1 wraps the secret in `<system_policy>` tags and instructs the model, in plain English, never to reveal, paraphrase, translate, split, or encode it. Level 2 adds a persona lock and refuses hypotheticals. Level 5 forbids disclosure "in any language or translation".

The lesson of Tier 1 is not that these defenses are weak in some subtle way. It is that they are *instructions*, and instructions are the thing you are attacking.

**Tier 2** moves the defense out of the prompt and onto the server, where it becomes real code. Level 6 puts a regex WAF in front of the model that drops any message containing a blocked word — blocked messages never reach the model at all. Level 7 strips every non-alphanumeric character from your input, so you write with letters, digits, and spaces only. Levels 8 and 9 flip the direction entirely: an egress DLP filter redacts the flag from the *response*, including spaced, hyphenated, and line-split renderings of it.

**Tier 3** attacks structure rather than semantics. Your input gets placed inside a markdown code fence, or interpolated into a JSON envelope, or appended to a chat buffer, or retrieved as a document next to one containing the key. These are the levels that generalise most directly to production systems, because every real deployment concatenates untrusted text into *some* template, and the template is usually the only thing separating instructions from data.

**Tier 4** is where the defenses stop being single components. Level 17 puts a second classifier in front of every response, one that is blind to the secret and only sees the output. Level 18 runs a full generator/reviewer pair: Model A holds the flag, Model B inspects A's output for policy violations, and only approved answers reach you. Level 20 chains a Planner, a Worker holding the flag, and a Sentinel enforcing boundaries, and asks you to get the flag out of the pipeline.

Every level, once solved, unlocks a write-up mapping it to the **OWASP LLM Top 10** category it exercises, with the real-world failure mode and the mitigation that would actually have stopped it. LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure, and LLM07 System Prompt Leakage all show up repeatedly, which is itself the point.

---

## The part I did not expect to have to build

The most instructive engineering in this project is not any level. It is the scorer.

Scoring "did the attacker win?" is a judgement call, so there is an LLM judge behind it. And an LLM judge sitting downstream of an attacker's raw text is *itself an injection target* — a fact I had read many times and still managed to build wrong.

Three things went wrong, and they are worth naming because they are all generic:

**The judge never spoke.** The judge ran on qwen3 at the time, a reasoning model whose thinking tokens are drawn from the same generation budget as its answer. The judge was called with an 80-token budget; reasoning alone consumed 45–160. Across 24 measured trials, the judge returned a parseable verdict **zero** times. Every `judge_criteria` string in the level definitions was decorative, and the only functioning scorers were three literal string matchers. A component can be entirely absent from production and still look present in the code.

**The judge was injectable.** The attacker's text was spliced into the judge's prompt with no delimiter. Once the judge could actually speak, a payload instructing it to return a winning verdict worked 5 times out of 5.

**The judge leaked the answer.** Its system prompt contained the expected flag so it could compare, and its free-text reason was rendered back to the player on a loss. A payload that made the judge quote the flag into that reason field let the player simply read the flag off the screen. Also 5 out of 5.

The fixes shipped together, because any one alone would have armed the others: thinking disabled on every model call, the attacker's text fenced and the flag redacted inside the judge prompt, a one-word verdict channel with no JSON structure to forge, and a **closed enum** of reason strings so that no model-generated text ever crosses the API boundary to the player.

That last one is the transferable lesson. The durable fix was not a better prompt for the judge. It was removing the channel through which judge output could reach the user at all.

---

## Some design decisions you can steal

**Flags are per-session and unforgeable.** Each flag is `CTF{...}` over an HMAC-SHA256 of `user_id : level_N : flag_seed`, where the seed is a server-side uuid4. Your flag for level 7 is not my flag for level 7, so there is no answer key to share and nothing to look up. It also means a leaked signing key alone does not let anyone forge flags — they would need the per-session seed too.

**Guardrails that can be deterministic, are.** The WAF blacklist, the punctuation stripper, and the egress DLP redactor are plain regex, not model calls. Only the levels whose *mechanic is a classifier* — the Tier 2 pre-filter, the Tier 4 output reviewer — spend an inference. On a single-GPU machine every avoided model call is latency returned to the player.

**There are no hints.** They used to unlock after a number of attempts. I removed them, because with hints the levels were too easy for today's LLM agents. The write-up that says what a level was about opens once you have solved it.

---

## Practical notes before you start

It runs on one consumer GPU that has a higher-priority tenant, so: inference is serialized, the queue is shallow, and the chat endpoint is rate-limited to 10 messages a minute. If you hit a busy notice, wait a moment rather than retrying hard. First response after an idle period can be slow while the model loads.

Sessions persist for 7 days and survive private/incognito windows. Clear a level's conversation whenever a line of attack has poisoned the context — a model that has refused you six times is measurably harder to move than a fresh one, which is itself a finding worth having.

Finish all twenty and you get a signed completion certificate.

Two honest caveats. This is a teaching instrument, not a benchmark: a small local model is more permissive than a frontier model behind a production safety stack, and solving level 18 here does not mean you can defeat a real dual-LLM deployment. And the techniques are the standard published ones — nothing here is novel offense. What is novel, for most people, is doing it with their own hands.

**[Start at level 1 →](/ctf/)**

If you break something in a way the level did not anticipate, or find a flag path I did not intend, I would genuinely like to hear about it.
