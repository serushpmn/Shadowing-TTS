# Practice studio

## Reading surface

A narrow library rail lists recent projects by title and last practiced date when known, otherwise updated date. The main workspace opens directly on the passage. Its header holds the editable title, save state, History and Export. Edit and Practice share one reading column. A compact speech strip groups engine, language, voice, synthesis speed and Generate reading. Collapse the engine choice when only one is available.

The signature detail is a numbered transcript with a consistent left gutter. The active line gains a solid vertical mark, pale tint and “Playing” label. The previous and next lines stay legible. An anchored player shows sentence position, elapsed time, a real seek track with sentence ticks, previous, play/pause, next, playback speed and repeat settings. Never show invented waveforms.

## Design tokens

| Role | Proposed token |
|---|---|
| Canvas / surface / ink / secondary | #F8F8F5 / #FFFFFF / #182322 / #475956 |
| Action / active wash / error | #00665C with white text / #DCF3EC with ink / #A12532 |
| Type | Local system sans for UI, Georgia with serif fallback for passage. UI 16/24 px, labels 14/20, passage 24/38 desktop and 20/32 small. Tabular time digits |
| Rhythm | 4 px base, 8 px control gap, 24 px section gap, 64ch reading measure, 10 px corners, 44 px minimum targets |
| Focus / motion | 3 px contrasting outline with offset. 150 ms color transitions. Reduced motion disables transitions and smooth scrolling |

Use Tailwind semantic tokens and shadcn/ui primitives for dialogs, menus, sliders and sheets. Prefer native buttons and labeled fields. No external fonts. Keep shadows for overlays. Verify contrast for all states.

## Interaction rules

- Empty workspace invites paste and “Review sentences”. Edit inline, split at caret, merge with next or undo before saving. Warn before restoring the original. Mark older audio “Earlier version”. Opening history loads matching read-only text. Never swap in a finished take while playing.
- Show a progress bar with “7 of 12 sentences” and Cancel, then “Joining audio”. Offer a specific recovery action beside failures. If speech is offline allow editing and existing playback. If no German voices are available explain that and offer Refresh. Announce saves, stages and errors politely without announcing each tick.
- A sentence button plays its clip if present or offers Generate sentence. A single take stops after its plays. Full practice plays each sentence N times then advances. Loop overrides N until disabled. Apply the gap between plays and between sentences, never after the final play. During silence mark “Your turn” on the previous line. Gap duration uses wall time independently of playback rate. Use scheduled clips whenever a fixed gap would be distorted by rate.
- Seek uses the base reading timeline with current gap, excluding repeats. Reset the repeat counter on seek or skip. Pause freezes remaining silence. On resume after reopening, start paused at the saved source frame. Map custom gaps to the preceding clip end for persistence. Derive highlighting from audio time and half-open intervals. Never advance on a UI timer.
- Follow the active sentence only while follow mode is enabled. Manual scroll suspends follow and offers “Back to playing”. Do not move keyboard focus. Space toggles playback in the focused player, arrows seek on the slider, Tab reaches all actions, Escape closes sheets and restores focus. Preserve editing shortcuts. Provide accessible names, aria-current, pressed state, text alternatives and passage lang. Focus the first invalid field.
- At 1024 px and above use a 240 px rail. Below that use a library drawer. Below 640 px stack settings in a sheet and keep transport visible with secondary options under Practice settings. Reserve measured player height plus safe area, wrap long compounds, avoid horizontal scrolling at 320 px and keep focus clear at zoom. Confirm destructive deletion with title and recording count.
