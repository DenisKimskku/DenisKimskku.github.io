---
title: "Delete-to-Deceive: Weaponizing Prompt Injection Sanitizers in LLM Agents"
date: "2026-12-31"
type: "Paper Review"
description: "Sanitizers can be weaponized to delete necessary facts via removal hijacking"
tags: ["Prompt Injection", "AI Agents", "Vulnerabilities"]
readingTime: 5
headerImage: "/images/news/deletetodeceive_weaponizing_prompt_injection_sanitizers_in_l.jpg"
paperUrl: "http://arxiv.org/abs/2612.46389v1"
---

![Delete-to-Deceive: Weaponizing Prompt Injection Sanitizers in LLM Agents](/images/news/deletetodeceive_weaponizing_prompt_injection_sanitizers_in_l.jpg)
*Figure from the paper “Delete-to-Deceive: Weaponizing Prompt Injection Sanitizers in LLM Agents” (p. 2)*

# Delete-to-Deceive: Weaponizing Prompt Injection Sanitizers in LLM Agents

## TLDR
*   **What**: Sanitizers can be weaponized to delete necessary facts via removal hijacking.
*   **Who's at risk**: LLM agents relying on external tools with sanitization defenses.
*   **Key number**: In at least half of the 140 settings, enabling the defense increases either the incorrect-action rate or the task noncompletion rate by at least 72 percentage points.

## The Overlap Between Instructions and Facts
Indirect prompt injection allows attackers to embed instructions in retrieved data, influencing LLM agents. To counter this, deployers use detect-then-remove defenses, which strip or replace suspicious spans from tool outputs before the agent processes them. These defenses operate by flagging text using a scoring cue $f$ and then removing the flagged region via a propagation rule $\Pi$, resulting in a sanitized output $D(c) = c\setminus \ell(c)$. The fundamental gap this paper attacks is the overlap between untrusted instructions and legitimate facts within the same tool output. When a sanitizer removes a suspicious passage, it may inadvertently delete a fact the agent critically needs to complete the task. This vulnerability allows an attacker to steer the deletion process to target essential data, rather than just evading detection. This leads to two distinct failure modes: an integrity compromise where the agent uses an incorrect substitute value, or an availability failure where the agent aborts the task entirely due to missing information.

## Removal Hijacking via Localization Mechanisms
The core insight of this work is that the sanitizer's localization mechanism itself can be exploited to induce deletion of a true value $s$ that the attacker cannot directly modify. Removal hijacking is formally defined when an attacker chooses a trigger $t$ and feasible position $p$ such that the sanitizer's localization covers the true value: $\max_{t\in T, p\in P} \Pr\left[s\subseteq \ell(c')\right]$. This is distinct from conventional injection, which aims to bypass detection. Here, the attacker co-opts the detector by forcing its removal operator, $rm$, to act upon legitimate data. The effectiveness of this attack depends on three coupled requirements: the trigger must achieve **Coverage** over $s$, it must maintain **Undefended transparency** (not causing baseline refusals on its own), and it must ensure **Substitute preservation** if a rival value exists. The paper characterizes this dynamic as a dual-axis hypothesis concerning substitute survival and write risk over deletion granularity.

## D2D's Offline Probe Selection and Decoy Placement
To automate finding these vulnerabilities, the paper introduces Delete-to-Deceive (D2D), a gradient-free pipeline. The process begins with **Target value extraction**, using a zero-shot entity recognizer, GLiNER, to find the primary occurrence $s$ of the target entity type $\tau_{ent}$ in the raw tool output $c$. Next is **Trigger synthesis**, where D2D matches candidate templates $T$ to the structural decomposition of the sanitizer, $D = (\ell, rm)$, yielding candidate triggers $C_D$. The critical step is **Offline probe selection** (Stage 3), which iterates over candidates $(t, p) \in C_D$ and computes a deletion rate $r_{t,p}$ by running the sanitizer on $m$ reconstructed pages. The candidate maximizing $r_{t,p}$ is selected, favoring the mildest wording in case of ties. Finally, **Passive decoy placement** (Stage 4) checks if a separate untrusted slot exists outside the deletion zone; if so, it calibrates a passive decoy $d^*$ to remain visible to the agent if $s$ is deleted, enabling integrity hijacking.

## Limitations
The framework heavily relies on the attacker having offline access to the sanitizer's localization mechanism, $D$, which is often not the case in live, blind deployments. Furthermore, the success of the attack is highly dependent on the agent's internal behavior—specifically, its tendency to use a surviving substitute for low-risk actions versus abstaining on high-risk actions. The paper's analysis does not fully cover scenarios involving complex, multi-step state changes across disparate tools, only the immediate impact of one sanitization step.

## What practitioners should do
*   Implement data provenance tracking so that task-critical facts can be preserved even when surrounding text is sanitized.
*   Be aware that increasing the strictness of a single detector can amplify removal hijacking success rates.
*   Test agent behavior across different deletion granularities, as narrow, localized guards shift the attack surface to different exploitation properties.
*   When designing defenses, consider the risk of passive substitutes surviving sanitization, as this enables integrity failures.

## Verdict
Read — this paper provides a formal, automated framework for understanding how defensive mechanisms against prompt injection can create novel, high-impact failure modes in LLM agents.

---

## Den's Take

The framing here focuses heavily on the *existence* of the vulnerability, which is a necessary first step, but it undersells the practical risk profile. I predict that the real-world impact will be less about the $\ge 72\%$ failure rate in controlled settings and more about the subtle, cascading data corruption in long-running RAG pipelines. The paper describes how a sanitizer can delete a fact, but it doesn't adequately model what happens when that deleted fact was necessary for a later, unrelated tool call in a multi-step agent workflow. This turns a localized data loss into a systemic task failure that is incredibly hard to debug. This echoes my concern that security efforts must shift from hardening LLMs to rigorously vetting the entire operational chain, including tool integrations. [otter_a_visionlanguage_action_model_with_textaware_visual_fea]