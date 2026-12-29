---
title: "MME-CoT: Benchmarking Chain-of-Thought in Large Multimodal Models for Reasoning Quality, Robustness, and Efficiency"
date: "2026-12-30"
type: "Paper Review"
description: "MME-CoT benchmarks LMM Chain-of-Thought reasoning across six domains"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/mmecot_benchmarking_chainofthought_in_large_multimodal_model.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/jiang25n/jiang25n.pdf"
---

![MME-CoT: Benchmarking Chain-of-Thought in Large Multimodal Models for Reasoning Quality, Robustness, and Efficiency](/images/news/mmecot_benchmarking_chainofthought_in_large_multimodal_model.jpg)
*Figure from the paper “MME-CoT: Benchmarking Chain-of-Thought in Large Multimodal Models for Reasoning Quality, Robustness, and…” (p. 2)*

# MME-CoT: Evaluating Reasoning Quality, Robustness, and Efficiency in Large Multimodal Models

## TLDR
*   **What**: MME-CoT benchmarks LMM Chain-of-Thought reasoning across six domains.
*   **Who's at risk**: LMMs deployed for complex visual reasoning tasks.
*   **Key number**: Kimi k1.5 achieves the highest quality results in the benchmark.

## The Need for Fine-Grained CoT Assessment
Current evaluations of Chain-of-Thought (CoT) in Large Language Models (LLMs) often only assess the final answer. When this paradigm is adapted to Large Multimodal Models (LMMs), it creates an illusion of inflated reasoning capabilities because it ignores the actual process. For instance, a model might reach the correct answer through flawed logic or a random guess, yet still score highly. Furthermore, existing studies often conflate tasks that require deep logical inference with those that are purely perceptual, failing to isolate how CoT affects different cognitive loads. This leaves a significant gap: we lack a systematic way to see *how* the reasoning process itself—its internal steps—is performing, rather than just observing the final output.

## Reflection Quality
This paper introduces Reflection Quality to address the inefficiency trade-off inherent in complex reasoning. While models exhibiting reflection mechanisms show superior overall CoT quality, the authors observe that this sophistication comes at a cost. Reflection steps are designed to guide the model toward correctness by self-correction or re-evaluation. The metric assesses whether each reflection step actually drives the question toward correctness.

## Stability and Efficacy
The investigation into CoT Robustness focuses on whether the reasoning process interferes with tasks that require minimal cognition. While previous work confirmed CoT's benefit on reasoning tasks, the impact on perception tasks—where minimal reasoning is needed—was unknown. Stability specifically measures if applying the 'step-by-step' prompt degrades performance on direct perception tasks. Conversely, Efficacy measures the performance gain achieved when applying CoT to complex reasoning tasks. The data reveals a surprising trend: most models are negatively impacted by CoT on perception tasks, suggesting a "harmful overthinking behavior." The worst case documented is InternVL2.5-8B, which showed a 6.8% degradation when CoT was applied to perception tasks.

## Relevance Rate and Precision
To quantify the quality of the intermediate steps, MME-CoT defines two metrics: Recall and Precision. Recall assesses reasoning informativeness by measuring the proportion of ground-truth solution steps that appear in the model’s response. Precision, however, is concerned with faithfulness. To calculate this, the model's output sequence is partitioned into steps, and each step is categorized as a logical inference, image caption, or background information. Precision then measures how many of the generated logical inference steps and image caption steps are actually correct, based on the annotated key steps.

## Limitations
The evaluation suite is focused on the scope of the MME-CoT benchmark and may not generalize to all LMM deployment scenarios. The reliance on human verification for the initial dataset curation, while rigorous, introduces human-annotation variability. Furthermore, the study examines the performance trade-offs of existing reflection mechanisms; it does not propose new architectural solutions to mitigate the observed inefficiency.

## What practitioners should do
*   When evaluating LMMs for complex tasks, move beyond final answer accuracy to inspect the internal CoT steps using metrics like Precision and Recall.
*   If deploying an LMM where low latency is paramount, be aware that models using reflection capabilities, while high quality, exhibit significant inefficiency.
*   Test LMMs designed for visual tasks with both 'direct answer' and 'step-by-step' prompting to quantify the Stability score and detect harmful overthinking.
*   For production systems, consider the Relevance Rate when using CoT; a high rate of irrelevant steps suggests the model is distracted by extraneous image content.

## Verdict
Read this paper if you are an ML engineer or researcher concerned with the true cognitive load and dependability of LMM reasoning. Skip it if you are only interested in simple classification performance metrics.

## Den's Take

The authors correctly point out that simply evaluating the final output of an LMM is insufficient, but their focus on reflection quality misses a more immediate deployment risk. If a model degrades its performance on a simple task—like object detection paired with a trivial query—by activating CoT, it indicates a severe fragility in the prompt engineering layer itself. This isn't just about computational waste; it’s about system reliability when the environment suddenly shifts from a controlled benchmark to a noisy, real-world input stream.