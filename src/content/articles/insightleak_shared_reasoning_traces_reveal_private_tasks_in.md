---
title: "InsightLeak: Shared Reasoning Traces Reveal Private Tasks in Multi-Agent Federation"
date: "2026-12-24"
type: "Paper Review"
description: "Reasoning traces leak private tasks via shared constants and rare words"
tags: ["AI Agents", "Privacy", "Vulnerabilities"]
readingTime: 5
headerImage: "/images/news/insightleak_shared_reasoning_traces_reveal_private_tasks_in_.jpg"
paperUrl: "http://arxiv.org/abs/2612.36803v1"
---

![InsightLeak: Shared Reasoning Traces Reveal Private Tasks in Multi-Agent Federation](/images/news/insightleak_shared_reasoning_traces_reveal_private_tasks_in_.jpg)
*Figure from the paper “InsightLeak: Shared Reasoning Traces Reveal Private Tasks in Multi-Agent Federation” (p. 8)*

# InsightLeak: Source Attribution in Multi-Agent Federation Over Text

## TLDR
*   **What**: Reasoning traces leak private tasks via shared constants and rare words.
*   **Who's at risk**: Federated LLM systems using text-based experience sharing (FoT).
*   **Key number**: BM25 identifies 46.7% of uploads among 280 candidate tasks on Qwen3-32B, against 0.36% by chance, despite 0.32% corpus 4-gram overlap.

## The Mechanism of Source Anchors
Federation over Text (FoT) allows LLM agents to share distilled experience by uploading reasoning traces to a server, which builds a shared insight library. This process risks insight leakage, where the trace reveals the private task that generated it. Current protections focus on other stages, such as secure aggregation or differential privacy, but they do not address task identification from the trace itself. The key vulnerability is that reasoning summaries retain identifying features from the private task. We isolate this risk by defining "source anchors" as source constants and distinctive rare words. These anchors allow an attacker to link a trace to a specific source task, even when the verbatim overlap between the trace and the source is minimal. This vulnerability persists even when methods like general-purpose text sanitizers are applied, indicating that identification relies on deeper structural clues within the shared text.

## Source Identity in Solution Language
The paper shows that source identity is not solely dependent on the direct constants or rare words found in the trace body. A secondary, persistent signal exists in the solution language itself. When an attacker possesses a candidate catalog—which includes the source task, the model family, and the client prompts—they can perform "shadow matching." In this setup, the attacker generates their own solutions for every candidate task, applies the client's filtering mechanism to these shadows, and then compares the filtered shadow traces against the actual uploaded trace. The finding is that even after the client filter removes source anchors, the retained solution language carries a second source signal, enabling high levels of identification. For instance, shadow matching by an informed server still identifies 64.6%–77.8% of source-present uploads across three model families.

## CAIA’s Client Filter and Collusion Limits
To combat this, the authors introduce CAIA (Consensus-Abstractive Insight Aggregation), which incorporates a client filter designed to remove source anchors before upload. This filter operates locally, using the contributor’s own task to identify and mask tokens. The mechanism involves replacing whitespace tokens containing digits with a numeric placeholder, and then deleting remaining tokens if their normalized form is rare ($\ell=8, c=0.05$) and occurs infrequently in the reference document set. This local intervention sharply reduces direct matching; the client filter lowers direct word-and-number recovery to about 2% or less across six LiveMathBench models. However, this protection is not absolute. The paper notes that an informed attacker using shadow matching still achieves high identification rates. Furthermore, other controls like the support gate, which checks corroboration across identity labels, are shown to only stop isolated injections, failing against a coalition of colluding identities.

## Limitations
The study primarily focuses on attribution and fact recovery in a controlled FoT setting using a fixed candidate catalog. The threat model assumes the attacker has knowledge of the model family and client prompts for shadow matching, which may not hold in all production environments. The effectiveness of mitigation strategies like grouping and the support gate is limited; grouping only lowers per-record attribution while allowing group exposure, and the support gate is circumvented by collusion.

## What practitioners should do
*   Implement a client-side filter that masks numeric constants and removes rare, distinctive words before uploading traces.
*   Assume that simply removing verbatim overlap is insufficient; solution language patterns can still leak source information.
*   Be aware that even filtered traces can be linked to sources if the attacker possesses a model family and a catalog of candidate tasks for shadow matching.
*   Consider layered defenses, as client-side filtering alone does not prevent exposure through downstream reading of groups or through collusion.

## Verdict
Read this paper if you are building or securing multi-agent systems that rely on sharing distilled experience. Skim it if your security concerns are limited to standard input/output prompt injection, as this addresses a more subtle leakage channel in federated learning.

## Den's Take

The paper correctly identifies that focusing solely on filtering obvious "source anchors" is insufficient when dealing with structured reasoning flows. However, the reliance on shadow matching, which requires the attacker to possess a "candidate catalog" of source tasks and prompts, feels like a narrow assumption about the adversary. I predict that in real-world deployments where the model family might be known, but the specific task catalog is opaque, attackers will pivot to exploiting the *structure* of the shared reasoning trace itself, rather than brute-forcing against a known set of possible tasks. The mitigation presented—CAIA—is an overly complex, localized bandage. If the fundamental leakage comes from the semantic fingerprint inherent in the solution language, the only durable fix is to fundamentally redesign the information exchange protocol so that intermediate reasoning steps are never exposed as free-form text.