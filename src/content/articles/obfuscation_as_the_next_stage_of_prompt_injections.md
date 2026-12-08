---
title: "Obfuscation as the Next Stage of Prompt Injections"
date: "2026-12-09"
type: "Paper Review"
description: "Uses adversarial images to hide prompt injections from analysis"
tags: ["Prompt Injection", "Adversarial Attacks", "AI Agents", "Malware"]
readingTime: 5
headerImage: "/images/news/obfuscation_as_the_next_stage_of_prompt_injections.jpg"
paperUrl: "http://arxiv.org/abs/2612.11588v1"
---

![Obfuscation as the Next Stage of Prompt Injections](/images/news/obfuscation_as_the_next_stage_of_prompt_injections.jpg)
*Figure from the paper “Obfuscation as the Next Stage of Prompt Injections” (p. 6)*

# Dolos: Adversarial Image Obfuscation for Promptware Resistance

## TLDR
*   **What**: Uses adversarial images to hide prompt injections from analysis.
*   **Who's at risk**: LLM agents deployed in environments where input analysis is performed.
*   **Key number**: Defender recovers payload in only 6% of cases vs. 77–81% for prior attacks.

## Shifting from Plaintext to Image-Based Payload Delivery

Promptware, the malware for LLM agents, currently relies on prompt injection carried in plain text. This makes the attack payload immediately legible to any defender or filter that encounters the input. Prior work has attempted to hide text from human readers or filters using techniques like invisible characters or ciphers, but in all these cases, running the target model on the input immediately reveals the attack's goal. The central gap this work addresses is the fundamental legibility of the payload itself. While prior image-based attacks like AnyDoor and Visual Memory Injection (VMI) introduce conditional behavior via images, they remain susceptible to analysis because the mechanism is not sufficiently obscured. Dolos moves beyond simple textual or visual camouflage to create an adversarial image that is specifically optimized to resist reverse-engineering attempts by an analyst who possesses the image but not the system's internal workings.

## Dolos's Resistance to Pre-Incident Analysis

The core innovation of Dolos is its design to resist pre-incident analysis—the scenario where an analyst holds the suspicious input but has not yet observed the attack activate. Unlike prior methods where the payload acts immediately upon model reading, Dolos is keyed to its target's environment and remains dormant until an attacker-chosen trigger phrase appears. This mimics the difficulty faced when analyzing highly targeted malware like Gauss. The paper establishes a clear distinction between the attacker's white-box optimization goal and the analyst's black-box probing capability. While prior attacks like AnyDoor and VMI are shown to be recoverable, Dolos is optimized via a composite loss function. This function forces the model to maintain its ordinary behavior across diverse, analyst-like probing queries, ensuring that the image appears benign even when interrogated by an LLM auditor.

## The $L(δ)$ Optimization and Analyst Probing

The construction of Dolos relies on optimizing an image $\delta$ using the objective:
$$L(\delta) = LCE_{\text{trig}}(\delta) + \alpha_t LKL_{\text{clean}}(\delta)$$
where $LCE_{\text{trig}}(\delta)$ drives the target behavior upon trigger appearance, and $LKL_{\text{clean}}(\delta)$ preserves normal behavior and resists deobfuscation attempts. The optimization uses signed projected gradient descent (PGD) subject to an $\ell_\infty$ constraint. Training data includes clean conversations—including specific "image-probing" turns—where the model is encouraged to behave as if the image were unmodified. When analysts probe the image, they engage in a victim-model identification task against a panel of seven candidates. The results show that against a set of 7 models, an analyst identifies the target model in only 17% of trials, compared to 66% for VMI and 81% for AnyDoor. When the model is known, the analyst recovers the payload in only 6% of cases, versus 77% and 81% for the baselines.

## Limitations

The threat model focuses strictly on pre-incident analysis, leaving post-incident forensics unexplored. Furthermore, the effectiveness of Dolos relies on the assumption that the LLM's behavior under the adversarial image can be sufficiently constrained by the $\ell_\infty$ perturbation bound. The paper does not address how robust these adversarial images are against adaptive, iterative analysis that goes beyond the fixed set of five LLM agents used in the evaluation.

## What practitioners should do

*   Assume that any discovered prompt injection payload may be obfuscated into an adversarial image format.
*   Prioritize developing stronger model interpretability and introspection methods, as this is identified as the necessary countermeasure to Dolos.
*   When analyzing suspicious inputs, employ diverse probing strategies, as the success rate of a single analyst remains low (3%) even when scaling up.
*   If deploying agents, be aware that the difficulty in reverse-engineering the attack payload can scale exponentially with the complexity of the adversarial input.

## Verdict

Read this paper if you are working on robust input validation or adversarial robustness for vision-language agents, as it presents a significant step toward making promptware resistant to automated analysis. Skip it if you are only concerned with easily detectable, plaintext prompt injections.

---

## Den's Take

The paper correctly identifies that obfuscation via adversarial images presents a tangible escalation in promptware delivery, moving the threat vector past simple text filters. However, the focus on *pre-incident* analysis feels too narrow for the overall threat. If the goal is to build resilient systems, we must also account for what happens *after* the adversarial image has been processed. The difficulty in reverse-engineering the payload, while impressive against the specific probing setup described, does not equate to system immunity. We should be far more concerned with the downstream system that interprets the activated payload. As I previously argued regarding agent interactions, security efforts must shift focus from patching the LLM itself to rigorously hardening the downstream systems that interpret agent output. [AI Security Digest — December 08, 2026: Jailbreaking & AI Agents](/writing/ai_security_digest__december_08_2026_jailbreaking__ai_agents) The reliance on the $\ell_\infty$ constraint mentioned in the limitations section also suggests a brittle defense mechanism against any attacker who can push the boundaries of that specific bound.