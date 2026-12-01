---
title: "Privacy Auditing of Large Language Models"
date: "2026-12-02"
type: "Paper Review"
description: "Introduces specialized token-space canaries for privacy auditing"
tags: ["Privacy"]
readingTime: 5
headerImage: "/images/news/privacy_auditing_of_large_language_models.jpg"
paperUrl: "https://arxiv.org/abs/2503.06808"
---

![Privacy Auditing of Large Language Models](/images/news/privacy_auditing_of_large_language_models.jpg)
*Figure from the paper “Privacy Auditing of Large Language Models” (p. 7)*

# Maximizing Membership Inference Success via Token-Space Canary Design

## TLDR
*   **What**: Introduces specialized token-space canaries for privacy auditing.
*   **Who's at risk**: Fine-tuned and pre-trained LLMs where leakage is underestimated.
*   **Key number**: On the Qwen2.5-0.5B model, our designed canaries achieve 49.6% TPR at 1% FPR.

## The Insufficiency of Random Canaries
Current privacy auditing relies on inserting "canaries"—specific data points designed to test for memorization—into the training data of Large Language Models (LLMs). The standard practice, often using random tokens as the secret component of a canary, assumes these random inputs are sufficiently anomalous to reveal privacy leakage. Researchers like Anil et al. (2023) and Gemini-Team et al. (2023) use this baseline, but the paper points out a significant gap: developers may systematically underestimate privacy leakage because they are not inserting the *most likely to be memorized* data. When researchers extract data, they find the "most extractable" examples, which are by definition the most memorized. Existing methods fail because they do not strategically design canaries to be easily spotted by an attacker. This weakness is particularly pronounced in the black-box setting, where the attacker only observes model outputs, making the selection of separable, high-signal data paramount. Our work focuses on (1), demonstrating that selecting more separable data alone enables strong privacy audits, even when using the simple loss-based attack proposed by Yeom et al. (2018).

## Adversary Strength via Distribution Knowledge
The core innovation centers on crafting secrets that are inherently difficult for the model to generate naturally, thereby maximizing the signal for membership inference. Instead of relying on pure randomness, the paper strengthens the adversary by assuming they possess *a priori* knowledge about the training data distribution. This allows the adversary to move beyond the random canary baseline by selecting secrets that are statistically rare or contextually unlikely. Three avenues are explored to enhance this prior knowledge:
1.  **Unigram Canaries**: Selecting the least common tokens based on approximate token frequencies.
2.  **N-gram Canaries**: Using models like bigram models to select pairs of tokens where the second token is unlikely to follow the first.
3.  **Model-Based Canaries**: Inferring least likely continuations from the model itself, though this requires prior black-box access.

The comparison of these strategies shows that the unigram canary selects the most infrequent tokens, indicating its effectiveness when the attack criterion is relative infrequency in the training dataset.

## Guaranteeing High Loss via Novel Tokens
The most potent technique detailed is the introduction of entirely new tokens into the vocabulary during the canary construction phase. This leverages the structure of the LLM embedding table. Since the embedding table receives sparse updates only for tokens seen during training, any token that has never been seen before will have a corresponding embedding row that has not been trained upon. This guarantees an extremely high loss, meaning the model is highly unlikely to have generated this token given any prefix. This mechanism allows the model developer—who has direct access—to craft canaries that are guaranteed to have high loss, unlike heuristic methods. Our method can be used to provide a privacy audit of $\epsilon \approx 1$ for a model trained with theoretical $\epsilon$ of 4.

## Limitations
The audit relies on the attacker being able to leverage public surrogates or having access to the model structure to calculate token frequencies or introduce new tokens. The black-box setting assumed in the paper is constrained to observing loss, and the utility trade-off when using new tokens is noted.

## What practitioners should do
*   Do not rely solely on random token injection for privacy auditing; design canaries based on statistical rarity.
*   If possible, leverage the model developer's access to insert completely novel tokens into the vocabulary for maximum signal strength.
*   When auditing DP, aim to generate canaries that maximize the difference in loss between member and non-member instances.
*   Be aware that even strong audits provide only a lower bound on privacy leakage, not a definitive proof of privacy.

## Verdict
Read this paper if you are working on empirical privacy auditing of LLMs; otherwise, skim, as the results are highly specific to canary design improvements.

## Den's Take

The strength of this work lies in moving beyond random probes for privacy auditing, which is a necessary step, but the paper overlooks a critical failure point: the assumption that the model's embedding table remains static or easily controllable during inference. If an attacker can induce subtle, distribution-shifting perturbations during the querying phase—rather than relying solely on static, novel tokens—the guaranteed high loss associated with unseen vocabulary entries could be eroded. This technique seems overly reliant on the model developer having full, clean access during the canary injection phase. Furthermore, the reported success metrics are narrowly tied to the specific token-space manipulation described; generalizing this to typical, deployed RAG pipelines using dense retrievers, where the input is complex structured text rather than discrete token sequences, remains an unproven leap.