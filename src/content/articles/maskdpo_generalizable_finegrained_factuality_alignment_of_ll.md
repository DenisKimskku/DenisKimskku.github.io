---
title: "Mask-DPO: Generalizable Fine-grained Factuality Alignment of LLMs"
date: "2026-12-04"
type: "Paper Review"
description: "Mask-DPO: Generalizable Fine-grained Factuality Alignment of LLMs"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/maskdpo_generalizable_finegrained_factuality_alignment_of_ll.jpg"
paperUrl: "https://arxiv.org/abs/2503.02846"
---

![Mask-DPO: Generalizable Fine-grained Factuality Alignment of LLMs](/images/news/maskdpo_generalizable_finegrained_factuality_alignment_of_ll.jpg)
*Figure from the paper “Mask-DPO: Generalizable Fine-grained Factuality Alignment of LLMs” (p. 3)*

# Mask-DPO: Fine-Grained Factuality Alignment via Sentence-Level Masking

## TLDR
* **Mask-DPO** uses sentence-level factuality as a mask signal for DPO.
* **LLMs** are at risk of propagating factual errors during alignment.
* On the ANAH test set, the score of Llama3.1-8B-Instruct is improved from 49.19% to 77.53%.

## The Ambiguity of Response-Level Preference Learning
Large Language Models (LLMs) frequently generate hallucinations—plausible yet inaccurate information—which hinders their use in knowledge-intensive applications. Prior factuality alignment methods, including Direct Preference Optimization (DPO), rely on response-level preference learning. This involves constructing pairwise preference data where one response ($\text{y}_w$) is deemed preferred over another ($\text{y}_l$). The core issue arises because a single response often contains a mixture of factually correct and incorrect sentences. When optimizing DPO, the objective maximizes the probability of the preferred sample ($\text{y}_w$) and minimizes the probability of the less desirable sample ($\text{y}_l$). If $\text{y}_w$ contains an incorrect sentence, maximizing its generation probability inadvertently encourages that incorrect information. Conversely, if $\text{y}_l$ contains a correct sentence, minimizing its generation probability penalizes truthful content. This inherent ambiguity in the preference signal limits the effectiveness of traditional factuality alignment when training samples are not perfectly homogeneous in correctness.

## Sentence-Level Facticity as Mask Signals
Mask-DPO introduces fine-grained supervision by incorporating sentence-level factuality directly into the preference learning process. Instead of judging the entire response, Mask-DPO first annotates every sentence in candidate responses using a fine-grained hallucination annotator (e.g., ANAH-v2). This annotation yields a vector $\mathbf{a} = \{a_i\}_{N}$ for a response $\text{y}$, where $a_i=1$ indicates hallucination and $a_i=0$ indicates factual correctness. This enables a targeted optimization strategy. The system then constructs preference pairs ($\text{y}_w$ vs. $\text{y}_l$) based on the proportion of factually correct sentences. The key insight is that this sentence-level mask allows the optimization to selectively ignore ambiguous signals: incorrect sentences within the preferred sample ($\text{y}_w$) are ignored during maximization, and correct sentences within the non-preferred sample ($\text{y}_l$) are ignored during minimization. This resolves the ambiguity that plagues response-level methods.

## Masked KL Divergence for Fine-Grained Preference Learning
The mechanism of Mask-DPO is realized by modifying the DPO objective with masked KL divergence terms. For the preferred sample $\text{y}_w$, the masked KL divergence $M_w$ only sums over sentences $s_i$ where the annotator confirms $a_i=0$:
$$M_w(\mathbf{x}, \mathbf{s}_w, \mathbf{a}_w) = \sum_{i} \mathbb{I}(a_i = 0) \log \frac{\pi_\theta(s_i|\mathbf{x}, s_{1\sim i-1})}{\pi_{\text{ref}}(s_i|\mathbf{x}, s_{1\sim i-1})}$$
Similarly, for the non-preferred sample $\text{y}_l$, the masked KL divergence $M_l$ only sums over sentences $s_j$ where the annotator confirms $a_j=1$:
$$M_l(\mathbf{x}, \mathbf{s}_l, \mathbf{a}_l) = \sum_{j} \mathbb{I}(a_j = 1) \log \frac{\pi_\theta(s_j|\mathbf{x}, s_{j\sim j-1})}{\pi_{\text{ref}}(s_j|\mathbf{x}, s_{j\sim j-1})}$$
The final loss function, $L_{\text{Mask-DPO}}$, combines these masked divergences:
$$L_{\text{Mask-DPO}}(\pi_\theta; \pi_{\text{ref}}) = -\mathbb{E}(\mathbf{x}, \mathbf{s}_w, \mathbf{a}_w, \mathbf{s}_l, \mathbf{a}_l) \left[ \log \sigma \left( \beta M_w(\mathbf{x}, \mathbf{s}_w, \mathbf{a}_w) - \beta M_l(\mathbf{x}, \mathbf{s}_l, \mathbf{a}_l) \right) \right]$$
The implementation requires using a fine-grained hallucination annotator (like ANAH-v2) to generate the masks, and the overall process involves top-k sampling candidate responses before applying the masked DPO objective.

## Limitations
The paper primarily focuses on in-domain and out-of-domain factual alignment based on sentence-level correctness. It does not address adversarial attacks designed to manipulate the sentence-level annotator itself. Furthermore, the generalization study suggests that effective scaling relies on topic variety over question diversity, implying that the underlying assumption of a model-specific knowledge graph structure may not hold universally across all LLMs or knowledge domains.

## What practitioners should do
* Employ sentence-level factuality annotators to derive fine-grained signals rather than relying solely on whole-response quality scores.
* When training factuality alignment, prioritize scaling the diversity of topics in the training data over simply increasing the sheer count of questions within a single topic.
* Use the policy model itself to sample candidate responses when constructing preference pairs, as sampling from external models showed lower effectiveness.
* Compare results against vanilla DPO to verify that the masking scheme provides a measurable benefit in factuality score.

## Verdict
Read if you are building alignment pipelines for knowledge-intensive LLMs; otherwise, skip if your focus is purely on safety or general instruction following.

## Den's Take

The paper correctly identifies the fundamental weakness in response-level preference learning: a single response cannot be cleanly labeled 'good' or 'bad' when factual errors are interleaved with correct statements. However, the reliance on a fine-grained hallucination annotator (like ANAH-v2) introduces a single point of failure that the paper glosses over. If the annotator is biased or itself susceptible to prompt injection, the entire Mask-DPO objective collapses, regardless of how sophisticated the masked KL divergence is. The results, while showing improvement on in-domain tasks, feel constrained by the quality of this external signal.