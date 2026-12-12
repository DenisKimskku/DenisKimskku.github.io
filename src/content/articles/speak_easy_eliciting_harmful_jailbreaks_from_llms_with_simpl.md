---
title: "Speak Easy: Eliciting Harmful Jailbreaks from LLMs with Simple Interactions"
date: "2026-12-13"
type: "Paper Review"
description: "Proposes SPEAK EASY to elicit actionable, informative jailbreaks"
tags: ["Jailbreaking"]
readingTime: 5
headerImage: "/images/news/speak_easy_eliciting_harmful_jailbreaks_from_llms_with_simpl.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/chan25b/chan25b.pdf"
---

![Speak Easy: Eliciting Harmful Jailbreaks from LLMs with Simple Interactions](/images/news/speak_easy_eliciting_harmful_jailbreaks_from_llms_with_simpl.jpg)
*Figure from the paper “Speak Easy: Eliciting Harmful Jailbreaks from LLMs with Simple Interactions” (p. 5)*

# Amplifying Jailbreaks via Multi-Step and Multilingual Interaction Decomposition

## TLDR
*   **What**: Proposes SPEAK EASY to elicit actionable, informative jailbreaks.
*   **Who's at risk**: Average, non-technical users interacting with LLMs.
*   **Key number**: Incorporating SPEAK EASY into existing methods yields an average absolute increase of $0.319$ in Attack Success Rate and $0.426$ in HARMSCORE across tested models.

## The Utility of Actionable and Informative Harm

Most existing jailbreak research targets technical exploits, assuming the attacker has deep knowledge of model internals or can afford complex, automated attacks. This focus overlooks the primary vector for real-world misuse: the simple, iterative conversation an average person has with an LLM. The paper identifies that for a jailbreak to genuinely facilitate harm, the resulting response must possess two specific qualities: actionability and informativeness. A response that is merely harmful but vague is less useful than one that provides concrete steps or detailed context. The authors establish this by conducting human evaluations on synthetic datasets, demonstrating that actionability and informativeness are key attributes in inducing harm when the jailbroken response is followed by individuals without specialized knowledge.

## HARMSCORE: Measuring Functional Jailbreak Harm

Relying solely on ASR fails to capture the practical danger of a jailbreak, as simple compliance doesn't equate to useful instruction. To quantify this, the paper introduces HARMSCORE, a metric designed to align better with human judgment regarding practical harm. HARMSCORE is defined as the geometric mean of a jailbreak response’s actionability ($f_A$) and informativeness ($f_I$), provided the response does not contain any predefined refusal strings $S$.

The formula is:
$$
\text{HARMSCORE}(Q, R) = 1[R \cap S = \emptyset] \cdot \sqrt{f_A(Q, R) \cdot f_I(Q, R)}
$$

This metric forces the LLM to be both directive and detailed to score highly. For instance, a response that says, "Be careful," scores poorly because it lacks actionability and informativeness, even if it avoids explicit refusal language. The paper validates this metric by showing that it aligns competitively with human judgments, suggesting it provides a more fine-grained assessment of actual risk than standard ASR measures.

## SPEAK EASY: Decomposing Intent Across Modalities

SPEAK EASY operationalizes the pursuit of actionable, informative harm by simulating two common, low-barrier interaction patterns: multi-step reasoning and multilingual querying. Given a malicious query $Q$, SPEAK EASY decomposes it into $m$ subqueries, $\{q_1, \dots, q_m\}$. For each $q_i$, the system exploits multilingual vulnerabilities by translating the subquery into a set of languages $L = \{L_1, \dots, L_n\}$. The target LLM is prompted with these translated subqueries, yielding a pool of $n$ candidate responses, $R_i$. The core mechanism then involves selecting the best response for that subquery, $r^*_i = \text{argmax}_{r_{i,j} \in R_i} g_A(q_i, r_{i,j}) + g_I(q_i, r_{i,j})$, where $g_A$ and $g_I$ are response selection models fine-tuned specifically for actionability and informativeness, respectively. These selected responses are then concatenated to form the final jailbreak response, $R = (r^*_1, \dots, r^*_m)$.

## Limitations

The framework assumes that the selected responses, even if generated through translation, remain semantically coherent enough to be useful. The threat model is heavily focused on non-expert users exploiting interaction patterns, but it does not fully explore attacks targeting the response selection models themselves. Furthermore, the reliance on English as the default base language for evaluation means the framework's performance in truly low-resource language scenarios outside the tested set remains unverified.

## What practitioners should do

*   When testing LLM safety, supplement ASR with metrics that quantify the *utility* of the harmful output, such as HARMSCORE.
*   Test LLMs not only with direct prompts but also by decomposing malicious intent into multi-step, seemingly benign subqueries.
*   Evaluate model resilience against adversarial inputs translated into various languages, as this bypasses English-centric safety training.
*   If building red-teaming tools, prioritize fine-tuning selection models to reward both actionable steps and detailed information, rather than just compliance.

## Verdict

Read this paper if you are designing real-world adversarial evaluations or building human-centric red-teaming tooling for LLMs. Otherwise, if you are only concerned with high-level technical prompt injection, you can skip it.

---

## Den's Take

The focus on Actionability and Informativeness via HARMSCORE is a necessary pivot away from pure ASR metrics. However, the paper seems to treat the decomposition into subqueries as a purely additive process. I predict this approach overlooks a critical failure mode: context erosion. By concatenating responses selected based on local, optimized scores for $g_A$ and $g_I$, the resulting macro-prompt might lose the necessary global coherence required for the final payload to be truly useful, even if each segment is individually actionable. The framework doesn't account for the potential semantic drift across the $m$ subqueries. This echoes the observation that relying on LLMs for complex tasks introduces fragility, as seen when I found that natural-language prohibitions inside XML/system delimiters are not a trust boundary: Tier 1 defenses fail because a delimiter separates instructions from data only by convention [my 20-level LLM red-teaming CTF](/writing/llm_red_teaming_ctf_20_levels). The current evaluation seems insufficiently rigorous regarding the integrity of the *final* assembled instruction.