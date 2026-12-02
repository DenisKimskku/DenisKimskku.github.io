---
title: "How Not to Anonymize Search Logs"
date: "2026-12-03"
type: "Paper Review"
description: "How Not to Anonymize Search Logs"
tags: ["Privacy"]
readingTime: 5
headerImage: "/images/news/how_not_to_anonymize_search_logs.jpg"
paperUrl: "http://arxiv.org/abs/2612.02344v1"
---

![How Not to Anonymize Search Logs](/images/news/how_not_to_anonymize_search_logs.jpg)

# Re-identification Risks in DMA-Mandated Search Log Anonymization

## TLDR
*   Anonymization fails by releasing queries with personal identifiers.
*   European search data exposes users to inference and linkage attacks.
*   Across the 30-day snapshot, 370.0 million distinct released queries contained at least two disjoint PII substrings, with 116.4 million pairing a person’s name with another category.

## Structural Weaknesses in Commission Heuristics
The European Commission’s binding decision for DMA 6(11) mandates specific anonymization measures, but these heuristics fail to uphold privacy. The system relies on independent checks for PII suppression, which is insufficient when dealing with rich, diverse search data. For instance, rare token suppression checks token groups independently; this means a query is retained even if the combination of tokens uniquely identifies a person. This contrasts with standard privacy frameworks that require joint thresholding across all quasi-identifiers. The documented measures include persistent identifier removal (restricting Session IDs to minisessions), long query suppression (based on a 95th length percentile threshold), rare token suppression (requiring a token group to appear in queries by $\ge 50$ distinct signed-in users over 13 months), metadata generalization (coarsening location to NUTS 3, then country), and numerical bucketing for timing signals. The initial filtering stages—length suppression (removing 4.2% of events), rare token suppression (removing an additional 3.8%), and metadata generalization (removing an additional 0.1%)—result in only 8.2% of query events being suppressed in total, leaving 91.8% to be shared.

## The Population Exposure of "Popular" Identifiers
A critical failure mode surfaces when examining the population impact of released names. Counterintuitively, the 50-user threshold for rare token suppression does not restrict names to public figures. Using French death records as a benchmark, the analysis found that 5.9% of benchmark names appear verbatim in queries from 50 or more distinct users over 13 months. Scaled against the full French population ($\sim 69.1$ million), this translates to approximately 4.1 million individuals whose full names appear in the released logs. This broad exposure is driven by two factors: the cumulative lookups possible over a 13-month window, allowing even local figures to meet the threshold, and high homonymy across the large European Economic Area (EEA) user base. Once a name passes this threshold, any query pairing that name with other tokens that pass suppression remains intact. This mechanism allows for the release of queries like *"daniel kerrane 14th may 1981"*, which, when combined, directly identifies a specific individual.

## Linkage via Disjoint PII and Unprotected Clicks
Even when individual tokens are "popular," the structure of the query allows for re-identification through combinations of multiple PII substrings. Since rare token suppression evaluates each PII instance independently, a query containing, say, a full name and a date of birth is released even if that specific combination is unique. Across the 30-day snapshot, 370.0 million distinct released queries contained at least two disjoint PII substrings, with 116.4 million pairing a person’s name with another category. Furthermore, the scheme leaves clicks entirely unprotected. The long-tail nature of URL popularity—where most distinct URLs are clicked only once daily—creates a perfect key. This allows an adversary to join the released click data with widely available third-party commercial clickstream datasets, thereby exposing more than a hundred million users to external linkage risk.

## Limitations
The study focuses strictly on the privacy risks arising from the Commission's specified anonymization scheme against a defined threat model. It does not cover attacks leveraging adversarial influence during the anonymization process itself. The findings assume the adversary has access to standard data-processing infrastructure and modestly powerful Large Language Models (LLMs); the robustness against highly sophisticated, adaptive attackers outside this scope remains unaddressed.

## What practitioners should do
*   Do not rely on heuristics alone for anonymizing sensitive search logs; joint thresholding across quasi-identifiers is necessary.
*   Treat click data as unprotected, as its long-tail distribution makes it highly susceptible to external linkage.
*   Be aware that the 50-user threshold can expose millions of ordinary citizens, not just public figures.
*   Rethink sessionization protections, as linking queries across months remains feasible due to fingerprinting patterns.

## Verdict
Read for anyone designing data sharing agreements or auditing privacy compliance for large-scale log data; it serves as a strong empirical refutation of ad-hoc anonymization.

## Den's Take

The paper correctly identifies that applying separate, independent suppression checks on token groups is a fundamentally flawed approach to privacy preservation in this context. However, the focus on the Commission's specific heuristics misses the more pressing architectural problem: the entire premise of relying on log *content* for privacy is weak. If the goal is securing user activity, the focus needs to shift away from trying to sanitize the query text and toward constraining the *action space* of the systems generating these logs. The failure to protect click data, which acts as a high-entropy, unique identifier, is symptomatic of this larger issue. Security efforts must prioritize hardening the data pipeline's structural controls over merely tweaking the token suppression parameters. This resonates with my view that security efforts must shift focus from patching LLMs to hardening the downstream systems that interpret their output.