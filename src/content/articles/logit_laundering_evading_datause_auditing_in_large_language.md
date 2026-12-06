---
title: "Logit Laundering: Evading Data-Use Auditing in Large Language Models"
date: "2026-12-07"
type: "Paper Review"
description: "Logit Laundering: Evading Data-Use Auditing in Large Language Models"
tags: ["Watermarking"]
readingTime: 5
headerImage: "/images/news/logit_laundering_evading_datause_auditing_in_large_language_.jpg"
paperUrl: "http://arxiv.org/abs/2611.09446v1"
---

![Logit Laundering: Evading Data-Use Auditing in Large Language Models](/images/news/logit_laundering_evading_datause_auditing_in_large_language_.jpg)
*Figure from the paper “Logit Laundering: Evading Data-Use Auditing in Large Language Models” (p. 5)*

# Logit Laundering: Evasion of Data-Use Auditing via Inference-Time Logit Manipulation

## TLDR
* **What:** Manipulating model logits at inference time to mask watermarks.
* **Who's at risk:** LLM providers using unauthorized copyrighted training data.
* **Key number:** Extensive evaluations show that non-compliant LLM providers can gain valuable copyrighted knowledge from unauthorized training while evading detection by substantially weakening the statistical evidence, rendering detectable signals statistically insignificant ($p$-value > 0.05).

## The Fragility of Text Watermarks
Data-use auditing relies on verifying if an LLM was trained on specific copyrighted data. A primary defense mechanism is data watermarking, which embeds traceable signals into training data. Most existing methods fall into two buckets: injection-based watermarking, where explicit "canaries" or code are inserted into the text, and paraphrase-based watermarking, where a watermarked LLM rewrites copyrighted samples, embedding a statistical bias in token frequencies. The paper first tests data-level evasion against both. Against injection-based schemes, simple post-processing—like filtering based on perplexity anomalies or normalizing Unicode characters—is highly effective. Table 2 confirms that these methods reduce the canary and Unicode hit rates from 100.00% to 0.00%. Against paraphrase-based schemes, while text perturbation strategies exist, the paper finds that data-level disruption often impairs the training data's utility, as shown by the P-SP and PPL scores in Table 3. This failure of simple data-level attacks motivates the shift to model-level evasion, where the manipulation happens after training, at inference time.

## The Logit Reshaping Module
The core insight of Logit Laundering is that evasion can be achieved by manipulating the output logits during inference, rather than altering the model's parameters or the training data itself. This allows the non-compliant LLM provider to gain knowledge from unauthorized copyrighted data while simultaneously obscuring the statistical signals auditors look for. The framework introduces a logit reshaping module that operates in a plug-and-play manner. This module integrates a lightweight statistical bias estimator to actively suppress the watermark-induced statistical signals within the output logits. By performing this operation solely in the logit space, the underlying model parameters remain untouched, preserving the learned knowledge derived from the copyrighted corpora. This contrasts with data-level attacks, which degrade the text quality and semantic preservation (P-SP) or increase perplexity (PPL).

## Confidence-Aware Scaling Module
Rigidly manipulating logits risks introducing artifacts that degrade the model's general utility, leading to unnatural responses. To address this, the framework introduces a confidence-aware scaling module to adaptively calibrate the suppression strength based on next-token prediction confidence. The module adjusts the manipulation strength based on the model’s prediction confidence. When the model exhibits low confidence in its next-token prediction, the module reduces the manipulation strength in such cases to avoid unnecessarily altering the general response behavior.

## Limitations
The evaluation focuses on watermarking schemes that rely on statistical signals derived from next-token prediction, specifically in a continual-pretraining setting. The threat model assumes the auditor can only access generated text and auxiliary information like token logits. The framework does not explore evasion against watermarking techniques that rely on semantic similarity or knowledge recall beyond simple statistical frequency analysis.

## What practitioners should do
* Assume that data-use auditing based on detectable statistical signals alone is vulnerable to inference-time manipulation.
* Prioritize developing auditing methods that are resilient to logit-space perturbations.
* When auditing models trained on sensitive data, consider auditing mechanisms that look beyond simple token frequency statistics.
* Be aware that model utility preservation is a complex trade-off when designing evasion countermeasures.

## Verdict
Read for ML engineers and security researchers focused on LLM integrity; it presents a concrete, model-level vector against current data provenance tooling.

---

## Den's Take

The paper’s focus on manipulating logits for evasion is sound, but it frames the problem too narrowly around statistical watermarks. They miss the more immediate danger: if the evasion technique is plug-and-play, it implies that the *implementation* of the LLM serving layer—not just the model weights—becomes the primary attack surface. An auditor relying solely on observing output distributions will fail if the system administering the inference is compromised to apply this reshaping module covertly. The paper’s evaluation, while showing a large increase in detection p-values against the suppressed signals, doesn't rigorously test the *cost* of the confidence-aware scaling module on downstream tasks that require high precision, like code generation or complex reasoning. This suggests that while evasion is possible, the resulting model might be functionally degraded in ways the authors don't fully quantify. prior work argued that security efforts must shift focus from patching LLMs to hardening the downstream systems that interpret their output.