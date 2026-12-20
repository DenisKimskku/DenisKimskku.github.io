---
title: "Self-Induced Livelock in LLM Agent Harnesses"
date: "2026-12-21"
type: "Paper Review"
description: "Compaction discards necessary file context, trapping agents in infinite loops"
tags: ["AI Agents"]
readingTime: 5
headerImage: "/images/news/selfinduced_livelock_in_llm_agent_harnesses.jpg"
paperUrl: "http://arxiv.org/abs/2612.29384v1"
---

![Self-Induced Livelock in LLM Agent Harnesses](/images/news/selfinduced_livelock_in_llm_agent_harnesses.jpg)
*Figure from the paper “Self-Induced Livelock in LLM Agent Harnesses” (p. 4)*

# Self-Induced Livelock in LLM Agent Harnesses via Context Compaction

## TLDR
* **What**: Compaction discards necessary file context, trapping agents in infinite loops.
* **Who's at risk**: LLM coding agents using context window management like pi and Hermes.
* **Key number**: Across 20 harnesses, a language model classified 2,452 of 6,011 issue reports as loop-related. Their share of all issues more than doubled from 2025Q1 to 2026Q3.

## The Working Set vs. The Tail Budget
An agent harness orchestrates tool use by calling a language model (LLM) and managing the conversation history. When conversation size exceeds the context window, harnesses perform compaction to save space for the LLM's reply. This compaction works by replacing older messages with a summary, keeping only the most recent steps verbatim, limited by a tail budget, $k$. The core problem arises because the required inputs for a subgoal, $j$, form a working set, $W_j$, which must be present simultaneously for completion. If the tail budget, $k$, is too small relative to the working set size, $w_j$, the necessary files can be discarded. A livelock occurs when the agent repeatedly triggers a read, which forces compaction, which then evicts the very file needed for the next step, leading to endless model calls without progress. Prior safeguards, such as retry caps or checks that compaction actually freed space, fail because the underlying cycle is induced by the context management itself, not by a simple transient error.

## The Frontier Amnesia Mechanism
The paper identifies that the mechanism driving the livelock is often "frontier amnesia"—the loss of records of completed subgoals within the summary. Progress in an agent is tracked by the set of completed subgoals, $D$. The summary must carry a ledger of pointers to these finished subgoals to maintain context across compactions. The size of this ledger, which is proportional to the number of frontier elements, $\max(D)$, contributes to the overall summary size. If the summary grows too large due to an unconstrained ledger, it consumes space that could otherwise be used to retain critical input files. We derive the onset, the boundary between failure and completion, from code and request sizes measured in calibration runs. We reproduced loops in six released harnesses at selected settings. Four kept looping until our timers expired (180 seconds in the pi harness). The other two hit limits on agent steps or retries after oversized requests. On a separate document comparison task we varied pi’s trigger around its estimate after the script’s last read. GPT-5-mini looped until stopped in 11 of 40 runs below that reference and none of 40 above it.

## The Governor and Onset Boundary
To combat these self-induced cycles, the authors propose a monitor, dubbed the governor, designed to halt requests after repeated compactions without visible progress. The governor stops forwarding requests when it detects repeated compactions without a new tool call or new text from a tool write. The paper establishes an "onset," $\theta^*$, which is a setting derived from the harness code and calibration runs that predicts whether a script will finish or loop. This boundary separates successful completion from failure. Furthermore, after each of 46 changes to loop limits with at least three weeks of follow-up, users reported the targeted loop type.

## Limitations
The threat model focuses heavily on the interaction between context compaction and working set requirements within specific agent harness architectures. The paper does not extensively cover attacks where the LLM itself is maliciously prompted to generate misleading steps that exhaust resources or where the LLM's internal state management is subverted outside the harness's control. Assumptions about the exact behavior of the summarizer, especially regarding random drops in list entries, might not hold perfectly in all production environments.

## What practitioners should do
* Monitor agent harness logs specifically for repeated compaction events without corresponding progress indicators (new tool calls or unique text writes).
* Use the predictive onset boundary derived from calibration runs to set conservative context management thresholds before deployment.
* Implement governors that track the recurrence of compaction cycles, stopping execution when visible progress stalls despite repeated compaction.
* Be aware that even after applying loop limit fixes, loop-related issues persist, suggesting deeper architectural changes are necessary.

## Verdict
Read this if you build or deploy LLM agents that rely on context window management; otherwise, skim.

## Den's Take

The paper effectively diagnoses a structural failure mode in agent orchestration: context compaction leading to livelock when working sets exceed the tail budget. However, I find the reliance on an empirically derived "onset" ($\theta^*$) to predict loop termination to be a brittle mitigation. If the underlying cause is a structural interplay between the ledger size and the tail budget, simply calibrating a threshold based on specific harness implementations—like the pi harness mentioned—is just treating the symptom. This suggests that unless the summarizer is fundamentally changed to guarantee the persistence of required subgoal pointers without inflating the ledger, these governors will only shift the failure mode, not eliminate it. This mirrors my concerns regarding the fragility of relying on heuristics to manage complex, emergent system behaviors.