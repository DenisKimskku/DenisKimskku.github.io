---
title: "Flowsh: An Information Flow-Controlled Shell for AI Agents"
date: "2026-12-02"
type: "Paper Review"
description: "Implements Information Flow Control (IFC) for AI agent shell execution"
tags: ["Prompt Injection", "AI Agents"]
readingTime: 5
headerImage: "/images/news/flowsh_an_information_flowcontrolled_shell_for_ai_agents.jpg"
paperUrl: "http://arxiv.org/abs/2611.41839v1"
---

![Flowsh: An Information Flow-Controlled Shell for AI Agents](/images/news/flowsh_an_information_flowcontrolled_shell_for_ai_agents.jpg)
*Figure from the paper “Flowsh: An Information Flow-Controlled Shell for AI Agents” (p. 3)*

# FLOWSH: Information Flow Control for Agent Shell Execution

## TLDR
*   **What**: Implements Information Flow Control (IFC) for AI agent shell execution.
*   **Who's at risk**: Agents with filesystem/network access vulnerable to prompt injection.
*   **Key number**: FLOWSH achieves a factor of 22.5 reduction in approvals while only reducing task completion by 9.7 percentage points on Terminal-Bench.

## The Limits of Static Containment
Current AI agents gain powerful capabilities via shell access, allowing them to run code and interact with the network. This power, however, creates severe risks. Attackers can embed malicious instructions in untrusted data—like a downloaded PDF—leading to indirect prompt injection attacks. An agent might then execute a command that leaks confidential data or overwrites protected files. To manage this, two prevailing strategies exist. First, agents request human or AI approval for every command; this leads to decision fatigue. Second, static sandboxing restricts access to predefined lists of files and network endpoints. This fails because security depends not just on *what* data is accessed, but *how* and *when* it is used; a network allowlist cannot account for content within a URL.

## Shell Context Label Tracking
The core idea that makes FLOWSH effective is moving away from trying to predict shell command effects statically. Instead, FLOWSH dynamically monitors execution to enforce IFC policies. Where previous methods relied on static lists or broad approval requests, FLOWSH maintains a dedicated *shell context label*. This label is initialized from the agent's existing context but is then continuously updated during command execution by incorporating the labels of observed inputs from file and network interactions. This is key because the agent context label alone is insufficient; it cannot capture information flowing from files read by a command without the agent explicitly handling that file content. By tracking these observed inputs into a shell context label, FLOWSH avoids the conservative assumption that every accessible file influences a command, thus preserving utility.

## OverlayFS Staging and eBPF Monitoring
FLOWSH achieves this dynamic tracking through specific components. It confines command interactions using a Bubblewrap sandbox, monitored by an eBPF monitor for file access and a man-in-the-middle (MITM) proxy for network traffic. For file changes, FLOWSH leverages OverlayFS. The command reads and modifies changes in a staged layer, isolating them from the underlying system. After the command finishes, FLOWSH checks the resulting changes against the policy derived from the final shell context label. If unsafe, the change is blocked pending user approval, which is requested specifically for the *changes*, not for the command itself. For network requests, the MITM proxy intercepts and checks outgoing traffic before forwarding; if unsafe, the request is left unsent, and an approval ID is generated for the agent to request a retry later. File labels are persisted using inode extended attributes to ensure restrictions survive across sessions.

## Limitations
The paper focuses on mitigating data leakage and integrity violations stemming from untrusted inputs influencing shell execution. It does not address the complexities of higher-level goal-oriented reasoning vulnerabilities or the security of the LLM itself, assuming the LLM and agent configuration are trusted. The reliance on dynamic monitoring introduces runtime overhead, and the effectiveness of the policy enforcement hinges on the accuracy of the eBPF and MITM monitoring hooks.

## What practitioners should do
*   If integrating shell tools into agents, adopt IFC principles to track data lineage across tool calls.
*   When using sandboxes, recognize that static allowlists fail when content within allowed resources is adversarial.
*   Implement mechanisms like OverlayFS staging to defer policy checks until after command execution, allowing for targeted approvals on effects.
*   Monitor the security-utility trade-off: FLOWSH reduces approvals per completed task by a factor of 5.8 while only reducing task completion by 7.9 percentage points on knowledge tasks, and by a factor of 22.5 while only reducing task completion by 9.7 percentage points on Terminal-Bench, compared with the baseline with the highest task completion rates (Lax sandbox).

## Verdict
Read this paper if you are building or auditing AI agents that possess system-level execution capabilities; otherwise, it is academic overhead.

---

## Den's Take

While FLOWSH presents a technically interesting approach to tracking data lineage during agent execution, its focus on runtime monitoring feels like a reactive bandage rather than a foundational fix. The paper correctly identifies that static containment fails when content within allowed resources is adversarial, yet the reliance on eBPF and MITM hooks means the entire security posture is tethered to the reliability of those low-level instrumentation points. If the monitoring hooks themselves can be bypassed or fooled—which is a known class of vulnerability—the entire IFC layer dissolves. Furthermore, the paper assumes the LLM and agent configuration are trusted, ignoring the more fundamental systemic risk that an agent's reasoning logic might be manipulated to *request* an action that appears benign but achieves a malicious goal through complex, multi-step internal planning. This issue requires looking beyond the shell execution layer entirely.