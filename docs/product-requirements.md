# EchoSpeak MVP

A learner pastes a German passage, checks where speech should pause, listens to a complete reading and repeats a difficult sentence at their own pace. The project reopens locally with its source and recordings intact.

| Task | Acceptance condition |
|---|---|
| Prepare | Create, name, reopen, rename and delete projects. Preserve the initial paste exactly. Preview, split, merge and correct sentences before generating. Recover the initial text as a new revision. |
| Choose speech | Discover engines, languages and compatible voices at runtime. Prefer de-DE when available. Require a valid voice and display the supported synthesis range. No automatic language fallback. |
| Generate | Render one sentence or the full ordered passage. Display completed count and stage, allow cancellation and retry, keep prior successful takes playable. |
| Practice | Highlight the spoken sentence, play/pause, seek, skip, repeat a fixed number of times or loop one sentence. Change playback rate and silence without inference. |
| Export | Save a selected sentence or full reading as WAV or MP3. Include the chosen intersentence gap once per boundary. Exclude practice repeats and playback speed. |
| Return | Reopen settings, saved position and dated history with matching text. Play and export saved takes during engine outages. Confirm deletion and report cleanup failures. |

One local user, plain text, one language and voice per take. Initial limits proposed at 20,000 Unicode code points and 500 sentences per project revision. Reject oversize input with guidance. No accounts, microphone capture, scoring, cloud sync, cloning or markup in MVP.

Release requires the [German listening and reliability gates](testing-strategy.md). Naturalness is a goal awaiting evaluation. Full reading uses sentence assembly, so cross-sentence prosody remains a listening risk.
