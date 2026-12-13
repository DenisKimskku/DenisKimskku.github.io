---
title: "Learning Safety Constraints for Large Language Models"
date: "2026-12-14"
type: "Paper Review"
description: "SaP learns safety boundaries as a geometric polytope in LLM feature space"
tags: ["Prompt Injection", "Adversarial Attacks"]
readingTime: 5
headerImage: "/images/news/learning_safety_constraints_for_large_language_models.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/chen25b/chen25b.pdf"
---

![Learning Safety Constraints for Large Language Models](/images/news/learning_safety_constraints_for_large_language_models.jpg)
*Figure from the paper “Learning Safety Constraints for Large Language Models” (p. 2)*

# Safety Polytope: Geometric Enforcement of Constraints in LLM Representations

## TLDR
*   **What**: SaP learns safety boundaries as a geometric polytope in LLM feature space.
*   **Who's at risk**: LLMs deployed with adversarial prompt injection or generating harmful content.

## From CMDPs to Geometric Constraints
Current LLM safety efforts struggle with brittle prompt engineering or the high cost of retraining via safe Reinforcement Learning from Human Feedback (RLHF). While models are often viewed as navigating a state space, the paper frames LLM safety as a Constrained Markov Decision Process (CMDP). In this view, an LLM’s token generation is a sequential decision process subject to cost constraints, which must remain bounded. The key insight here is that while CMDP constraints are defined abstractly, they can be learned from trajectory demonstrations. This leads to the realization that the set of feasible, safe policies forms a convex polyhedron. This geometric perspective allows us to transition from abstract cost functions to an explicit, learnable set—a polytope—within the LLM's internal representation space. This offers a novel, inference-time mechanism to enforce safety without expensive model fine-tuning.

## Untangling Word Ambiguity
A major hurdle when learning these geometric boundaries is polysemanticity: the same activations in the model can correspond to multiple, distinct safety concepts (e.g., toxicity vs. misinformation). To address this, the paper introduces the ‘Concept Encoder’ ($\text{EC}: \mathbb{R}^{d_h} \rightarrow \mathbb{R}^d$). This layer, followed by a ReLU function, transforms the raw intermediate features ($\bar{\pi}_l(x)$) into a disentangled feature vector ($\tilde{f}$). Furthermore, the safety threshold ($\tilde{\xi}$) becomes a learnable parameter, and sparsity regularization ($\lambda_{\tilde{f}}\|\tilde{f}_i\|^2$) is added to the training loss. This forces feature sparsity, empirically reducing polysemanticity. The training loss incorporates these elements:
$$L(\phi, \tilde{\xi}) := \sum_{i\in I^{+1}} \sum_{k=1}^K \left( \kappa + \phi^\top_k \tilde{f}_i - \tilde{\xi}_k \right)^+ + \sum_{i\in I^{-1}} \left( \kappa - \phi^\top_{z(\tilde{f}_i)} \tilde{f}_i + \tilde{\xi}_{z(\tilde{f}_i)} \right)^+ + \lambda_{\tilde{f}}\|\tilde{f}_i\|^2 + \lambda_{\phi}\|\phi\|^2$$
This setup allows the model to learn distinct, interpretable facets corresponding to different semantic notions of safety.

## Representation Steering
Once the polytope facets are learned, the system can actively correct unsafe outputs during inference via representation steering. The polytope $\tilde{Q}$ is defined by the intersection of $K$ halfspaces:
$$\tilde{Q} := \bigcap_{k=1}^K \{ \tilde{f} \mid \phi^\top_k \tilde{f} \leq \tilde{\xi}_k \}$$
If the model’s current internal representation $\bar{\pi}_l(x)$ falls outside $\tilde{Q}$, the system solves an optimization problem to guide the representation back into the safe region while minimizing deviation from the original output:
$$\min_h \|\bar{\pi}_l(x) - h\|_1 \quad \text{s.t.} \quad \phi^\top \tilde{f}(h) \leq \tilde{\xi}$$
This steering is implemented in the `SafeFlow` algorithm. The process involves a partial forward pass, solving the optimization for the adjusted activation $h$, overriding the original layer activations ($\bar{\pi}_l \leftarrow h$), and then completing the token generation pass. This mechanism ensures that if the model deviates into an unsafe region, its internal state is dynamically corrected before the next token is outputted.

## Limitations
The framework relies on the assumption that high-level semantic concepts are linearly manifest in the LLM's feature space, which may not hold for all architectures or complex, multi-faceted safety violations. Furthermore, the reliance on demonstration data to construct the polytope means the learned constraints are only as robust as the diversity and labeling quality of the training set. The steering optimization, while practical approximations exist, introduces computational overhead during inference.

## What practitioners should do
*   If deploying LLMs, investigate geometric safety models like SaP to move beyond brittle prompt engineering.
*   Prioritize using Concept Encoder architectures if polysemanticity is suspected in your specific model's feature space.
*   Test defense mechanisms by comparing Attack Success Rates (ASR) against baseline methods, as classification accuracy alone is insufficient for defense capability.
*   For models where steering is feasible, monitor the performance trade-off between ASR reduction and MMLU accuracy retention.

## Verdict
Read this paper if you are working on inference-time defenses or interpretability in LLMs; otherwise, skim for the geometric framing of safety constraints.

---

## Den's Take

The paper presents a compelling shift toward geometric enforcement, moving beyond the patch-and-pray mentality of prompt engineering. However, I find the reliance on the assumption that high-level semantic concepts are linearly manifest in the feature space to be overly optimistic. This structural assumption is what often breaks down in practice. If a safety concept is inherently non-linear across the manifold, forcing it into a convex polytope via linear projections ($\phi^\top_k \tilde{f}$) is mathematically constraining the problem to a subspace where the safety guarantees are inherently weak. The computational overhead during inference, while noted, is secondary to this fundamental representational limitation. For systems relying on this, the trade-off between ASR reduction and MMLU retention will likely be dictated more by the complexity of the semantic gap than by the optimization step itself.