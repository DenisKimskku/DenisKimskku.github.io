---
title: "Revealing Weaknesses in Text Watermarking Through Self-Information Rewrite Attacks"
date: "2026-12-16"
type: "Paper Review"
description: "SIRA targets watermarks by exploiting high-entropy token properties"
tags: ["Watermarking", "Vulnerabilities"]
readingTime: 5
headerImage: "/images/news/revealing_weaknesses_in_text_watermarking_through_selfinform.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/cheng25c/cheng25c.pdf"
---

![Revealing Weaknesses in Text Watermarking Through Self-Information Rewrite Attacks](/images/news/revealing_weaknesses_in_text_watermarking_through_selfinform.jpg)
*Figure from the paper “Revealing Weaknesses in Text Watermarking Through Self-Information Rewrite Attacks” (p. 8)*

# Self-Information Rewrite Attacks on Text Watermarking

## TLDR
* **What**: SIRA targets watermarks by exploiting high-entropy token properties.
* **Who's at risk**: Deployments using KGW and Christ Family watermarking schemes.
* **Key number**: SIRA achieves nearly 100% attack success rates on seven recent watermarking methods.

## The Imperceptible Pattern Vulnerability
Text watermarking relies on embedding statistical signals, often in high-entropy tokens, to verify if text originated from a specific Large Language Model (LLM). The premise is that these patterns remain imperceptible to human readers while ensuring the watermark detector can successfully identify them. Existing robustness evaluations often rely on model-based paraphrasing attacks, such as DIPPER or GPT Paraphraser. These prior methods, however, are problematic. They are often inefficient, inconsistent because the modifications are untargeted and random, and require significant hardware resources. Furthermore, they are non-transferable, tying their effectiveness to specific fine-tuned LLMs. The core weakness this paper attacks is the assumption that embedding patterns in high-entropy tokens guarantees resilience. The paper shows that this very feature—high entropy implying low probability and high self-information—can be leveraged against the watermark.

## Self-Information for Token Targeting
The breakthrough mechanism of this work centers on quantifying token informativeness using self-information, which is defined as $I(t_k | t_1, t_2, \ldots, t_{k-1}) = -\log_b P(t_k | t_1, t_2, \ldots, t_{k-1})$. Watermarking algorithms, particularly those in the KGW Family, embed patterns by biasing logits toward "green list" tokens. These tokens are often high-entropy tokens. The paper argues that while the watermark reduces the token's natural self-information, the tokens that are *potential* targets still exhibit high self-information within the context. SIRA transforms the general paraphrasing task into a targeted fill-in-the-blank problem. By calculating self-information across the watermarked text using an auxiliary language model, the attack identifies tokens whose self-information $I[i]$ exceeds a statistical threshold $\tau_\epsilon$, allowing the attacker to selectively mask these potential green tokens.

## Masking and Semantic Preservation Through Reference Text
The attack proceeds in two distinct steps documented in Algorithm 1. First, the attack computes the self-information for every token $y_i$ in the watermarked sequence $y$ using $M_\text{attack}$ to determine the threshold $\tau_\epsilon$ via percentile calculation. Any token $y_i$ where $I[i] > \tau_\epsilon$ is masked ($\text{yi} \leftarrow \emptyset$). The masked text is then used to generate a reference text $y'$ by prompting $M_\text{attack}$ to paraphrase the original sequence $y$. This reference text serves to preserve semantic integrity. In the final step, $M_\text{attack}$ is prompted to generate the de-watermarked response $y_p$ by completing the masked text, using both the masked text and the reference text as input for a fill-in-the-blank task with greedy decoding.

## Limitations
The threat model is strictly black-box, meaning the attacker has no knowledge of the watermarking function $W$ or the secret key $k$. The paper does not test against informed watermark attack methods, which require access to the detector $D$. The success of SIRA relies on the assumption that high-entropy tokens are indeed the primary embedding location for KGW-family watermarks. In production, the LLM used for paraphrasing ($M_\text{attack}$) might not perfectly replicate the context statistics of the original watermarking LLM ($M$), potentially leading to reconstruction errors.

## What practitioners should do
* Do not rely solely on simple word deletion or insertion to evaluate watermarking robustness.
* Test watermarking schemes against targeted paraphrasing attacks similar to SIRA.
* Be aware that high-entropy token usage in watermarking may introduce a quantifiable vulnerability.
* For robustness testing, prioritize lightweight and transferable attack models.

## Verdict
Read this paper if you are working on generative model watermarking defenses or adversarial robustness evaluation. It provides a concrete, low-cost attack blueprint against current watermarking assumptions.

---

## Den's Take

This research demonstrates a significant practical failure mode for current text watermarking schemes, moving the discussion beyond theoretical robustness checks. The paper's focus on high-entropy tokens as the vulnerability vector is sound, but I believe the authors understate the immediate operational risk. If SIRA achieves near 100% success against KGW and Christ Family schemes using a low-cost method, the security posture of any deployment relying on these markers is effectively zero. Relying on the assumption that high entropy equals unattackable signal is naive engineering. Furthermore, the reliance on $M_\text{attack}$ to perfectly reconstruct semantics via a fill-in-the-blank task is a brittle assumption; real-world prompt engineering variations will likely introduce semantic drift that the authors haven't quantified, making the "semantic preservation" claim tenuous in practice.