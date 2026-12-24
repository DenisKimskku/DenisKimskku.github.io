---
title: "Verifiable Disclosure Necessity for Tool-Using Agents via Zero-Knowledge Proofs"
date: "2026-12-25"
type: "Paper Review"
description: "Verifiable Disclosure Necessity for Tool-Using Agents via Zero-Knowledge Proofs"
tags: ["Adversarial Attacks", "AI Agents", "Privacy"]
readingTime: 5
headerImage: "/images/news/verifiable_disclosure_necessity_for_toolusing_agents_via_zer.jpg"
paperUrl: "http://arxiv.org/abs/2612.38128v1"
---

![Verifiable Disclosure Necessity for Tool-Using Agents via Zero-Knowledge Proofs](/images/news/verifiable_disclosure_necessity_for_toolusing_agents_via_zer.jpg)
*Figure from the paper “Verifiable Disclosure Necessity for Tool-Using Agents via Zero-Knowledge Proofs” (p. 2)*

# NeedProof: Verifying Disclosure Necessity in Tool-Using LLM Agents via Zero-Knowledge Proofs

## TLDR
*   Proves attribute necessity without revealing the agent's workflow.
*   Protects against over-disclosure from reasoning errors or attacks.
*   On TMDB and UltraTool, the decision reaches 0.979 and 0.933 F1 with no privacy-harmful over-request.

## Contextual Integrity for Agent Toolchains
Large language model agents are becoming central decision-makers, mediating between users and complex tool ecosystems. Their utility stems from selecting tools and determining which user attributes to pass to them. This places LLMs in a privacy-critical role, as they govern what user information is collected and for what purpose. Because these models are imperfect—prone to reasoning errors, hallucinated dependencies, or adversarial manipulation of tool metadata—agents can over-request information beyond what is strictly necessary. This over-disclosure violates contextual integrity: the principle that information flows must be appropriate for the task. Existing agent privacy mechanisms typically treat contextual integrity as a behavioral property, relying on access control or filtering to reduce leakage. However, these approaches do not provide a verifiable artifact that convinces a third party that a requested attribute is structurally necessary for the final goal. The gap this paper targets is the lack of a checkable guarantee that a requested attribute is indispensable given the already disclosed context.

## Sparse Argument Registers Edges as One-Hot Addresses
The core insight of NeedProof is shifting the verification problem from certifying a dense, potentially massive computation to certifying a sparse dependency graph structure. Instead of materializing a full $N \times N$ adjacency matrix, which is impractical for large workflow graphs, NeedProof registers the graph as a sparse edge list. This allows the prover to use a Shout-style sum-check to evaluate adjacency virtually, directly from the registered one-hot edge addresses. This exploits the typical sparsity of tool-using workflows, where each node has only a handful of dependencies, meaning the total number of edges $T$ is much smaller than $N^2$. Furthermore, the system uses a fix-point certificate to settle the necessary negative claims without needing to assume any bound on the graph's depth, which is a major advantage over methods that require bounded computation.

## Bounded-Memory Prover with Scoped Zero-Knowledge Transport
The mechanism proceeds by first having the agent register its global workflow graph $G$ once. This registration includes commitments to the adjacency structure and per-vertex metadata (like in-degrees and AND/OR activation labels). For a subsequent request, the agent proves disclosure necessity relative to this committed graph. The necessity is certified via two-sided reachability: the goal $t$ must be unreachable from the currently disclosed set $B$ alone, but it must become reachable from $B \cup A$ (where $A$ is the requested set). The proof structure relies on a sparse argument where the prover’s work is $O(dT + RKN)$. This cost is linear in $T$ (the live edge count) plus the activation term $O(RKN)$, where $R$ is the workflow depth and $K$ is the largest in-degree. The system uses NovaBlindFold to provide a measured zero-knowledge path, hiding the witness while preserving the clarity of the core computation. On one M3 Max thread, the clear prover handles a hidden-graph clause over 262K vertices in 24 seconds with 74 ms verification and scales to 16.8M vertices.

## Limitations
The framework assumes the registered workflow graph $G$ is authentic, meaning it does not certify that the instance reflects the user’s prompt or that the request is globally minimal across all possible routes, only that it is locally necessary on the committed graph. Furthermore, the decision layer is deterministic reachability over the committed graph, so a compromised LLM might only influence the public front end, whose outputs $(B, t)$ are user-confirmable before the proof runs.

## What practitioners should do
*   Implement a system where tool-using agents commit to a fixed workflow graph before accepting user interactions.
*   Use this framework to generate a zero-knowledge proof certifying that any requested attribute set $A$ is structurally necessary for the declared goal $t$.
*   On UltraTool, the evaluated request-rewriting attacks induce no privacy-harmful over-request but reduce utility: the share of insufficient disclosures that are wrongly accepted as sufficient rises from 14.4% to at most 18.8%.
*   Recognize that this verifies necessity over the *committed* graph, not the runtime execution path.

## Verdict
Read this paper if you are working on agentic AI security or verifiable computation; otherwise, skip it.

---

## Den's Take

The paper correctly identifies the gap between behavioral privacy controls and verifiable necessity in tool-using agents. However, the paper's reliance on the *committed* workflow graph $G$ is a significant, unaddressed vulnerability. If the LLM is manipulated—for example, via prompt injection—to commit an intentionally over-complex or misleading graph structure, NeedProof merely verifies necessity *within that corrupted structure*. It does not verify that the committed graph accurately reflects the user's true intent or the minimal path to the goal. This means the system trades runtime execution fidelity for proof efficiency. Given the demonstrated fragility of LLM outputs, this structural commitment is too weak a foundation for integrity.