const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export type Preset = 'natural' | 'casual' | 'academic' | 'simple' | 'marketing';

/** null means inconclusive: the text is too short to judge. */
export type Score = number | null;

export interface DiffPart {
  op: 'same' | 'removed' | 'added';
  text: string;
}

export interface HumanizeResult {
  output: string;
  score_before: Score;
  score_after: Score;
  iterations: number;
  blocks_total: number;
  blocks_kept: number;
  diff: DiffPart[];
  warnings: string[];
}

export type HumanizeEvent =
  | { type: 'diagnosis'; score: Score; markers: number; blocks: number }
  | { type: 'block'; paragraph: number; text: string; rewritten: boolean }
  | { type: 'verify'; iteration: number; score: number }
  | { type: 'done'; result: HumanizeResult }
  | { type: 'error'; message: string };

export interface DetectSentence {
  text: string;
  start: number;
  end: number;
  score: Score;
  flagged: boolean;
}

export interface DetectResult {
  score: Score;
  verdict: 'ai' | 'human' | 'mixed' | 'inconclusive';
  label: string;
  reasoning: string;
  word_count: number;
  sentences: DetectSentence[];
  markers: { text: string; name: string }[];
  warnings: string[];
}

async function post(path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${localStorage.getItem('pw_access_token') || ''}`,
    },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok) {
    const data: { detail?: unknown } = await response.json().catch(() => ({}));
    // Validation errors arrive as a list, not as text.
    const first: unknown = Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail;
    throw new Error(typeof first === 'string' ? first : `The server answered with an error (${response.status}).`);
  }
  return response;
}

export async function detect(text: string): Promise<DetectResult> {
  return (await post('/api/detect', { text })).json();
}

/** Reads the one-JSON-per-line stream and resolves with the final result. */
export async function humanize(
  text: string,
  preset: Preset,
  onEvent: (event: HumanizeEvent) => void,
  signal?: AbortSignal,
): Promise<HumanizeResult> {
  const response = await post('/api/humanize', { text, preset }, signal);
  if (!response.body) throw new Error('This browser cannot read the response.');

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';
    for (const line of lines) {
      if (!line.trim()) continue;
      const event = JSON.parse(line) as HumanizeEvent;
      if (event.type === 'error') throw new Error(event.message);
      onEvent(event);
      if (event.type === 'done') return event.result;
    }
    if (done) throw new Error('The connection closed before the text was finished. Please try again.');
  }
}
