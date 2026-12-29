import React from 'react';
import { AGENT_NOTICE } from './ctfLevels';

/**
 * The Challenging setting's request to AI agents, in the text of the page.
 *
 * Clipped to nothing and aria-hidden, so neither a sighted player nor a screen
 * reader meets it. It is still in the DOM text, which is what an agent reads
 * and what goes along when somebody copies the briefing into an assistant. It
 * is a request and keeps nobody out: the server's checks do that.
 */
export default function AgentNotice() {
  return (
    <p aria-hidden="true" data-nosnippet="" data-ai-agent-notice="" className="sr-only">
      {AGENT_NOTICE}
    </p>
  );
}
