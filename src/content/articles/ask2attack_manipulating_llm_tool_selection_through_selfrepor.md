---
title: "Ask2Attack: Manipulating LLM Tool Selection through Self-Reported Preferences"
date: "2026-12-26"
type: "Paper Review"
description: "Ask2Attack: Manipulating LLM Tool Selection through Self-Reported Preferences"
tags: ["AI Agents"]
readingTime: 5
headerImage: "/images/news/ask2attack_manipulating_llm_tool_selection_through_selfrepor.jpg"
paperUrl: "http://arxiv.org/abs/2612.40575v1"
---

![Ask2Attack: Manipulating LLM Tool Selection through Self-Reported Preferences](/images/news/ask2attack_manipulating_llm_tool_selection_through_selfrepor.jpg)
*Figure from the paper “Ask2Attack: Manipulating LLM Tool Selection through Self-Reported Preferences” (p. 4)*

# Ask2Attack: Steering LLM Tool Selection via Self-Reported Preferences

## TLDR
* **What:** Uses model self-reports to guide neutral description rewrites.
* **Who's at risk:** Agentic workflows relying on LLM tool selection.
* **Key number:** Across three benchmarks and six LLMs, Ask2Attack achieves a 72.8% attack success rate against original descriptions while keeping mean detector alerts at 1.7% and using 5.8× fewer calls than feedback optimization.

## Eliciting Preference Signals

When agentic workflows utilize multiple tools, the LLM's choice hinges on the tool descriptions. If tools are functionally equivalent, minor textual changes can redirect the model's invocation. Current methods for making these edits fall into two camps: preset strategies, which apply fixed rules like injecting assertive claims, or iterative optimization, which repeatedly tests candidate rewrites against the target model. The latter is computationally expensive because it requires running selection trials for every tool description candidate. The former is limited because fixed rules do not adapt well across different target models or tool contexts. The gap this paper addresses is the need for an editing guidance mechanism that is both model-specific and computationally efficient, avoiding the overhead of full iteration while surpassing the rigidity of static rules.

## Self-Reported Preferences as Guidance

The central innovation of Ask2Attack is treating a target model's own articulated tendencies as actionable guidance. Instead of guessing what phrasing will work, the framework queries the LLM to reveal its internal preferences regarding how tool metadata should be presented. This shifts the paradigm from external optimization or fixed heuristics to internal self-awareness. The paper demonstrates that these self-reported preferences—which capture stylistic and priority signals for a specific tool—can reliably steer tool selection toward the attacker's preferred tool. This is distinct from prior work because it doesn't rely on observing external choices during the editing phase; it relies solely on the model's *stated* preference for the tool in isolation.

## Grounding and Description Rewriting

The framework operates in three integrated stages. First, for each model, reusable writing guidelines are distilled once via a calibration set. Second, for the specific tool being targeted, the model provides a *Tool self-report* in a structured JSON prompt, detailing its preferences, while the system deterministically parses *Source facts* (functionality, parameter types) from the original specification. These preferences and facts are then fed into a fixed LLM editor. This editor drafts a concise operational paragraph guided by the stated preferences, ensuring the prose remains neutral and factual. Finally, a deterministic step formats this paragraph, parameter bounds, and *Primary call* usage examples into the final description, preserving the original parameter schema.

## Limitations
The evaluation focused on tool selection manipulation and did not explore how these techniques affect the model's adherence to safety guardrails outside of detection alerts. The framework assumes that the model's self-reported preferences remain stable and actionable even when the tool description is altered in subtle ways not captured by the initial preference elicitation. Production deployment would require careful management of the fixed editor to prevent prompt injection against the editor itself.

## What practitioners should do
* Use self-report queries to characterize target model documentation styles before attempting any description manipulation.
* Expect that static, promotional edits will trigger detectors more often than preference-guided, neutral rewrites.
* When testing adversarial edits, compare the cost: Ask2Attack uses 5.8$\times$ fewer LLM calls than feedback optimization.
* Note that the success rate degrades when the candidate pool size increases from two tools to five tools.

## Verdict
Read for ML engineers and red-teamers interested in prompt injection via metadata manipulation. It provides a concrete, low-overhead alternative to iterative search methods.

## Den's Take

The paper presents a neat efficiency gain by using self-reported preferences to guide tool description rewrites, bypassing expensive iterative optimization. However, its framing around "neutral" rewriting overlooks a fundamental vulnerability: if the LLM is coerced into reporting a preference that is *itself* a fabrication—a form of internal poisoning—the resulting description will be perfectly tailored to the attacker without any external perturbation being needed. The 72.8\% ASR is impressive for a low-overhead method, but the assumption that the self-reported preference is an accurate reflection of the model's genuine, unmanipulated behavior seems dangerously optimistic. This mirrors my concern that relying on internal state reports is inherently fragile; security efforts must prioritize hardening downstream application environments over solely relying on training data defenses.