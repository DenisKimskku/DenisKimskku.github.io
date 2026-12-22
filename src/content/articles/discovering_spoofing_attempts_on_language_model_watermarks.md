---
title: "Discovering Spoofing Attempts on Language Model Watermarks"
date: "2026-12-23"
type: "Paper Review"
description: "Discovering Spoofing Attempts on Language Model Watermarks"
tags: ["Watermarking"]
readingTime: 5
headerImage: "/images/news/discovering_spoofing_attempts_on_language_model_watermarks.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/gloaguen25a/gloaguen25a.pdf"
---

![Discovering Spoofing Attempts on Language Model Watermarks](/images/news/discovering_spoofing_attempts_on_language_model_watermarks.jpg)
*Figure from the paper “Discovering Spoofing Attempts on Language Model Watermarks” (p. 2)*

# Statistical Discovery of Artifacts in Spoofed LLM Watermarks

## TLDR
*   **What:** Statistical tests detect artifacts left by learning-based watermark forgery.
*   **Who's at risk:** Deployments relying on LLM watermarks for ownership attribution.
*   **Key number:** Our experimental evaluation shows high test power across all learning-based spoofing methods, providing insights into their fundamental limitations and suggesting a way to mitigate this threat.

## The Artifact: Dependence Between Color Sequence and Context
Watermarking relies on embedding a signal, often through the Red-Green family, where the token selection probability is biased based on a private key $\xi$ and the preceding context, $h$. While state-of-the-art spoofing methods—like Stealing or Distillation—can generate text that passes initial detection checks by fooling the watermark detector $D_\xi$, they do not perfectly replicate the genuine generation process. The core assumption here is that the spoofer's ability to choose a green token is dependent on whether the specific $(h+1)$-gram context appeared in their training dataset $D$. For genuine $\xi$-watermarked text, the color $X_t$ is independent of this data presence indicator, $ID(\Omega_{t-h:t})$. This divergence—the dependence between the observed color sequence $x$ and the context knowledge $ID$—is the measurable artifact that learning-based spoofing introduces. If the spoofer's knowledge of the vocabulary splits (represented by $ID$) influences their token coloring, a detectable pattern emerges that is absent in naturally generated text.

## Color-Score Correlation
To move from this intuition to a practical test, the authors construct a statistic based on correlation. They propose using the sample Pearson correlation coefficient between the observed color sequence $x$ and a sequence of scores $y$. The score sequence $y$ is designed to approximate $ID$. Two concrete instantiations are presented: the $(h+1)$-gram score, $y_t := I_{\tilde{D}}(\omega_{t-h:t})$, which directly approximates $ID$ using a corpus $\tilde{D}$, and the unigram score, $y_t := f(\omega_{t-h})$, which trades fidelity for computational tractability. The choice of score dictates the testing procedure. When the independence assumption holds (as in the unigram score for SumHash with $h=3$), the Standard method applies, yielding a test statistic $Z_{S(\Omega)} := \sqrt{T}S(\Omega) \xrightarrow{d} N(0, 1)$. In the general case, where the assumption breaks down, the Reprompting method is necessary.

## Reprompting Method
The Reprompting method addresses the challenge of accurately controlling the Type 1 error when the cross-independence between $X$ and $Y$ is violated, which is common. The null hypothesis requires knowing $\mu_\Omega = E[S(\Omega)]$. Since this expectation is unknown, the authors use a prefix $\omega_{\le c}$ of length $c=25$ to prompt the model $M$ into generating a new sequence $\omega'$ of length $T' = T-c$. By leveraging the shared prefix, they assume $E[S(\Omega_{>c})] = E[S(\Omega')]$. The final statistic, $ZR(\omega, \omega') = S(\omega_{>c}) - S(\omega')$, is then tested against a standard normal distribution, as $S(\omega_{>c})$ and $S(\omega')$ are treated as independent samples from a normal distribution under the null hypothesis. This procedure achieves the necessary statistical rigor at the expense of incurring additional computational complexity by requiring model inference on the original text's prefix.

## Limitations
The framework relies on the assumption that the private key $\xi$ was not leaked, as leakage renders texts indistinguishable. Furthermore, the effectiveness of the Reprompting method depends on the assumption that the conditional expectation $E[S(\Omega_{>c})] = E[S(\Omega')]$ holds true when using the prefix $\omega_{\le c}$. The paper does not extensively cover threat models where the spoofer has access to the internal mechanics of the watermarking algorithm beyond the initial training dataset $D$.

## What practitioners should do
*   If deploying watermarked text, prioritize using the Reprompting method when constructing statistical tests, as the independence assumption is often violated in practice.
*   When assessing the security of a watermark, look for evidence of the dependence between observed token colors and context frequency distributions, as this indicates a potential spoofing artifact.
*   For high-throughput detection where computational overhead is a concern, investigate the unigram score instantiation for verification of cross-independence before deploying the Standard method.
*   If a watermark scheme is vulnerable to learning-based spoofing, understand that simply fooling the detector is insufficient to generate perfectly indistinguishable text.

## Verdict
Read. This paper provides the first rigorous statistical toolset for detecting sophisticated, learning-based forgery attempts against LLM watermarks, moving beyond simple success rate metrics.

---

## Den's Take

The statistical rigor presented here is a welcome addition to the attribution security space. However, the paper's reliance on the prefix $\omega_{\le c}$ in the Reprompting method seems to introduce a dependency that the authors gloss over. If the spoofer has even marginal access to the model's internal state or can slightly perturb the prompt context beyond the initial $c$ tokens, the assumption $E[S(\Omega_{>c})] = E[S(\Omega')]$ collapses, rendering the statistical rigor moot. We must treat this prefix length as a critical security boundary, not just a computational hack. Furthermore, the discussion treats "learning-based spoofing" as a monolithic threat when the mechanism of the forgery—be it distillation or direct data mimicry—will dictate which specific artifact correlation is most robust to detect. This work needs to be paired with a deeper taxonomy of forgery mechanisms.