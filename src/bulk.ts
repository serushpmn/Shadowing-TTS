import type { components } from "./schema";
import { Transport } from "./transport";

export type BulkSettings = components["schemas"]["BulkSettings"];
export type BulkDocument = components["schemas"]["Document"];
export const defaultBulkSettings: BulkSettings = {
  repetitions: 3,
  pauseMode: "automatic",
  manualPauseSeconds: 5,
  linePauseSeconds: 0,
  playbackRate: 1,
};

export function detectLines(text: string): string[] {
  // Match Python's Unicode whitespace rule without trimming the retained units.
  return text
    .split(/\r\n|\r|\n/u)
    .filter((line) =>
      /[^\t-\r\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/u.test(
        line,
      ),
    );
}

export function automaticPauseSeconds(
  text: string,
  duration: number,
  rate: number,
): number {
  const words = text.trim().split(/\s+/u).filter(Boolean).length;
  const estimate = Math.max(words / 2.5, Array.from(text.trim()).length / 14);
  return (
    Math.round(
      Math.min(120, Math.max(2, duration / rate, estimate) + 0.5) * 10,
    ) / 10
  );
}

export function bulkProblem(
  text: string,
  settings: BulkSettings,
  limit: number,
): string {
  if (!detectLines(text).length) return "Enter at least one non-empty line.";
  if (text.includes("\0")) return "Remove the null character from your text.";
  if (Array.from(text).length > limit)
    return `Keep the text within ${limit.toLocaleString()} characters.`;
  if (detectLines(text).length > 500) return "Use at most 500 non-empty lines.";
  if (
    !Number.isInteger(settings.repetitions) ||
    settings.repetitions < 1 ||
    settings.repetitions > 100
  )
    return "Choose 1–100 repetitions per line.";
  if (!["automatic", "manual"].includes(settings.pauseMode))
    return "Choose a pause mode.";
  if (
    ![settings.manualPauseSeconds, settings.linePauseSeconds].every(
      (n) => Number.isFinite(n) && n >= 0 && n <= 120,
    )
  )
    return "Pause durations must be between 0 and 120 seconds.";
  if (
    !Number.isFinite(settings.playbackRate) ||
    settings.playbackRate < 0.5 ||
    settings.playbackRate > 1.5
  )
    return "Choose a playback speed between 0.5× and 1.5×.";
  return "";
}

export function savedBulkSettings(value: unknown): BulkSettings {
  if (!value || typeof value !== "object") return { ...defaultBulkSettings };
  const candidate = { ...defaultBulkSettings, ...value };
  return bulkProblem("valid", candidate, 20000)
    ? { ...defaultBulkSettings }
    : candidate;
}

export function bulkTransport(
  doc: BulkDocument,
  settings: BulkSettings,
): Transport {
  const player = new Transport(
    doc.sentences.map((line) => ({
      id: line.id,
      asset: line.audio?.assetId ?? undefined,
      seconds: (line.audio?.durationMs ?? 0) / 1000,
    })),
    0,
    `bulk.${doc.id}.${doc.version}`,
    {
      resumeSequence: true,
      signature: JSON.stringify(["practice-before-line-2", settings]),
      practiceBeforeLine: true,
      linePauseMs: settings.linePauseSeconds * 1000,
      repetitionPauseMs: (_clip, index, rate, duration) =>
        1000 *
        (settings.pauseMode === "manual"
          ? settings.manualPauseSeconds
          : automaticPauseSeconds(doc.sentences[index].text, duration, rate)),
    },
  );
  player.plays = settings.repetitions;
  player.rate = settings.playbackRate;
  player.mode = "end";
  if (player.pass > player.plays) player.stop();
  return player;
}

export function overallProgress(player: Transport, lines: number): number {
  if (player.phase === "Finished") return 1;
  const fraction = ["Your turn", "Break paused"].includes(player.phase)
    ? 1
    : player.duration > 0
      ? Math.min(1, player.time / player.duration)
      : 0;
  return Math.min(
    1,
    (player.index * player.plays + player.pass - 1 + fraction) /
      (lines * player.plays),
  );
}
