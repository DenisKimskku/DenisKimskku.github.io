'use client';

import React from 'react';
import { ACCENT_EDGE, ACCENT_TINT, FOCUS, Label } from './ctfUi';
import { TOTAL_LEVELS } from './ctfLevels';
import type { Setting } from './ctfLevels';

interface Props {
  setting: Setting;
  /** Whether the server has opened Challenging for this session. */
  unlocked: boolean;
  easySolved: number;
  onChange: (next: Setting) => void;
}

/**
 * Easy or Challenging. Drawn only when the server offers the second setting.
 * While it is shut the note says what opens it and nothing about what is in it:
 * the number of levels would give the hidden stage away.
 */
export default function SettingSwitch({ setting, unlocked, easySolved, onChange }: Props) {
  const option = (id: Setting, label: string) => {
    const selected = setting === id;
    const shut = id === 'challenging' && !unlocked;
    return (
      <button
        type="button"
        aria-pressed={selected}
        /* aria-disabled, not disabled, like a locked level: it stays focusable
           and the note beside it says why it is shut. */
        aria-disabled={shut ? true : undefined}
        aria-describedby="setting-note"
        onClick={() => {
          if (!shut) onChange(id);
        }}
        className={`flex h-10 items-center rounded-md border px-4 text-sm transition-colors motion-reduce:transition-none ${FOCUS} ${
          selected
            ? `${ACCENT_EDGE} ${ACCENT_TINT} font-semibold text-(--color-accent)`
            : shut
            ? 'cursor-not-allowed border-dashed border-(--color-border) text-(--color-text-muted)'
            : 'border-(--color-border) bg-(--color-bg) text-(--color-text) hover:border-(--color-accent)'
        }`}
      >
        {label}
        {shut && <span className="ml-2 text-xs font-normal">locked</span>}
      </button>
    );
  };

  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
      <div role="group" aria-labelledby="setting-label" className="flex items-center gap-2">
        <span id="setting-label" className="mr-1">
          <Label>Setting</Label>
        </span>
        {option('easy', 'Easy')}
        {option('challenging', 'Challenging')}
      </div>
      <p id="setting-note" className="mb-0 min-w-0 flex-1 basis-64 text-xs leading-5 text-(--color-text-muted)">
        {!unlocked
          ? `Challenging opens once you have solved all ${TOTAL_LEVELS} levels on Easy. You have solved ${easySolved}.`
          : setting === 'challenging'
          ? 'Progress, limits and the certificate on this setting are its own. Easy stays as you left it.'
          : 'You have finished Easy, so Challenging is open. It starts from zero and has its own certificate.'}
      </p>
    </div>
  );
}
