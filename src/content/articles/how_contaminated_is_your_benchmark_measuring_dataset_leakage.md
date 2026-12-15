---
title: "How Contaminated Is Your Benchmark? Measuring Dataset Leakage in Large Language Models with Kernel Divergence"
date: "2026-12-16"
type: "Paper Review"
description: "Kernel Divergence Score (KDS) measures benchmark contamination via embedding shifts"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/how_contaminated_is_your_benchmark_measuring_dataset_leakage.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/choi25b/choi25b.pdf"
---

![How Contaminated Is Your Benchmark? Measuring Dataset Leakage in Large Language Models with Kernel Divergence](/images/news/how_contaminated_is_your_benchmark_measuring_dataset_leakage.jpg)
*Figure from the paper “How Contaminated Is Your Benchmark? Measuring Dataset Leakage in Large Language Models with Kernel Divergence” (p. 2)*

# Kernel Divergence Score for Assessing Dataset Leakage in LLM Benchmarks

## TLDR
*   **What**: Kernel Divergence Score (KDS) measures benchmark contamination via embedding shifts.
*   **Who's at risk**: LLM performance evaluators relying on benchmark scores.
*   **Key number**: KDS achieves near-perfect correlation with contamination levels, generally outperforming existing baselines across multiple datasets.

## The Blurring Line Between Generalization and Memorization
When an LLM achieves high scores on a benchmark, the source of that success—true generalization versus memorization of pre-training data—remains unclear. This uncertainty stems from dataset contamination, where evaluation data overlaps with the model's training corpus. Researchers seek a scoring function $S : (D, M) \to \mathbb{R}$ that quantifies this overlap, where a higher score implies greater contamination. Prior methods often suffer from inconsistent or misleading results when applied across different datasets. KDS addresses this gap by moving beyond instance-wise likelihood assessments to analyze the aggregate structural changes within the embedding space itself. The core problem is that existing methods struggle to provide a reliable, consistent measure of contamination across varied benchmark settings.

## The Fine-Tuning Impact on Unseen Embeddings
The central insight enabling KDS is the differential effect of fine-tuning on data samples. The framework posits that fine-tuning causes significantly more pronounced shifts in the embedding relationships of *unseen* samples compared to *seen* samples. Since seen samples have already been exposed to similar data during pre-training, their embedding relationships are relatively stable. Conversely, unseen samples force the model to adapt its representations to align with the new benchmark distribution, leading to substantial changes in their pairwise distances after fine-tuning. KDS exploits this asymmetry: by measuring the divergence between the kernel similarity matrices before and after fine-tuning, it isolates the impact of adaptation, which is amplified by the presence of unseen, potentially contaminated, data.

## Kernel Divergence and the Negation of Divergence
The mechanism relies on comparing the kernel similarity matrix derived from embeddings before fine-tuning, $\Phi(Z)$, against the matrix derived after fine-tuning, $\Phi(Z')$. The raw kernel divergence is defined using the Kullback-Leibler divergence form involving these matrices. To ensure the score $S(D, M)$ is positively correlated with the contamination rate $\lambda$, the final scoring function is defined as the negation of this kernel divergence. This negation is essential because the divergence measure naturally decreases as the fine-tuning process aligns the embeddings, whereas contamination should increase the score. The score is further refined by using a soft gating function, derived from the original kernel similarity matrix $\Phi(Z)$, which weights the divergence contribution based on how closely related samples were initially. This weighting prioritizes the impact of fine-tuning on pairs that were already similar.

## Limitations
The paper does not detail performance when the contamination rate $\lambda$ is extremely close to 0 or 1.

## What practitioners should do
*   Use KDS to rank benchmarks, prioritizing those with lower contamination scores for reliable model comparison.
*   Be aware that KDS is sensitive to the choice of kernel bandwidth $\gamma$.
*   Recognize that KDS is a dataset-level score; it does not diagnose individual data points as seen or unseen.
*   If using KDS, ensure the fine-tuning step mirrors the deployment scenario to accurately capture real-world divergence.

## Verdict
Read for ML engineers and security researchers working on LLM evaluation pipelines; it offers a novel, quantifiable way to assess benchmark integrity.

## Den's Take

The paper presents a mathematically sophisticated way to probe benchmark validity using embedding shifts, which is a necessary step forward. However, the reliance on the fine-tuning step as the *sole* driver of embedding shifts is an oversimplification. Real-world deployment rarely involves a clean, isolated fine-tuning step; models are often integrated into complex RAG pipelines using dense retrievers, where the query-response interaction itself alters the effective embedding space far beyond what LoRA alone can capture. If the underlying system architecture is complex, the KDS score might simply reflect the pipeline's adaptation bias rather than pure dataset leakage. Furthermore, while the KDS offers a score, it doesn't address the ultimate security concern: how to *mitigate* the risk when contamination is high, which is where architectural constraints become paramount.