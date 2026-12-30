import { useEffect, useRef, useState } from 'react';
import { ArrowRight, CheckCircle2, Copy, RefreshCw, Sparkles } from 'lucide-react';
import { humanize, type HumanizeEvent, type HumanizeResult, type Preset, type Score } from '../lib/ai';

interface HumanizerPanelProps {
  text: string;
  onResult?: (result: HumanizeResult) => void;
}

const PRESETS: { id: Preset; label: string }[] = [
  { id: 'natural', label: 'Natural' },
  { id: 'casual', label: 'Casual' },
  { id: 'academic', label: 'Academic' },
  { id: 'simple', label: 'Simple' },
  { id: 'marketing', label: 'Marketing' },
];

interface Block {
  paragraph: number;
  text: string;
}

function joinBlocks(blocks: Block[]): string {
  return blocks
    .map((b, i) => (i === 0 ? '' : blocks[i - 1].paragraph === b.paragraph ? ' ' : '\n\n') + b.text)
    .join('');
}

function ScoreBox({ label, score }: { label: string; score: Score }) {
  const tone = score === null ? 'text-gray-500' : score >= 65 ? 'text-red-600' : score >= 35 ? 'text-amber-600' : 'text-emerald-600';
  return (
    <div>
      <p className="text-xs text-gray-500">{label}</p>
      <p className={`font-bold ${score === null ? 'text-base' : 'text-2xl'} ${tone}`}>
        {score === null ? 'Inconclusive' : `${score}%`}
      </p>
    </div>
  );
}

export default function HumanizerPanel({ text, onResult }: HumanizerPanelProps) {
  const [preset, setPreset] = useState<Preset>('natural');
  const [status, setStatus] = useState<string | null>(null);
  const [blocks, setBlocks] = useState<Block[]>([]);
  const [result, setResult] = useState<HumanizeResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showChanges, setShowChanges] = useState(false);
  const [copied, setCopied] = useState(false);
  const request = useRef<AbortController | null>(null);

  useEffect(() => () => request.current?.abort(), []);

  const isRunning = status !== null;

  const run = async () => {
    const controller = new AbortController();
    request.current = controller;
    setStatus('Checking the original...');
    setBlocks([]);
    setResult(null);
    setError(null);

    let total = 0;
    let finished = 0;
    const onEvent = (event: HumanizeEvent) => {
      if (event.type === 'diagnosis') {
        total = event.blocks;
        setStatus(total > 1 ? `Rewriting ${total} sections...` : 'Rewriting...');
      } else if (event.type === 'block') {
        finished += 1;
        setBlocks((prev) => [...prev, { paragraph: event.paragraph, text: event.text }]);
        setStatus(finished < total ? `Rewriting: ${finished} of ${total} sections done` : 'Checking the result...');
      } else if (event.type === 'verify') {
        setStatus(`Still reads ${event.score}% AI. Rewriting the marked sentences (pass ${event.iteration} of 2)...`);
      }
    };

    try {
      const final = await humanize(text, preset, onEvent, controller.signal);
      setResult(final);
      onResult?.(final);
    } catch (err) {
      if (controller.signal.aborted) return;
      setBlocks([]);
      setError(err instanceof Error ? err.message : 'Something went wrong. Please try again.');
    } finally {
      if (!controller.signal.aborted) setStatus(null);
    }
  };

  const copy = async () => {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(result.output);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError('The browser blocked copying. Select the text and copy it by hand.');
    }
  };

  const draft = joinBlocks(blocks);

  return (
    <section className="flex-1 flex flex-col min-w-0" aria-label="Humanizer">
      <div className="flex justify-between items-center mb-4 min-h-9">
        <h2 className="text-xl font-bold text-[#00263E] flex items-center gap-2">
          <Sparkles className="h-5 w-5 text-[#E87722]" />
          Humanized Result
        </h2>
        {result && (
          <button
            type="button"
            onClick={copy}
            className="flex items-center gap-1 text-sm font-bold text-[#00263E] hover:text-[#E87722] transition-colors"
          >
            {copied ? <CheckCircle2 className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
            {copied ? 'Copied' : 'Copy text'}
          </button>
        )}
      </div>

      <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label="Style">
        {PRESETS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            aria-pressed={preset === id}
            disabled={isRunning}
            onClick={() => setPreset(id)}
            className={`px-3 py-1 rounded-full text-sm font-semibold border transition-colors disabled:opacity-60 ${
              preset === id
                ? 'bg-[#00263E] text-white border-[#00263E]'
                : 'bg-white text-gray-600 border-gray-300 hover:border-[#00263E] hover:text-[#00263E]'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="flex-1 bg-white rounded-xl border border-gray-300 shadow-sm overflow-hidden min-h-[500px] flex flex-col">
        {result && (
          <div className="flex flex-wrap items-center gap-x-8 gap-y-3 px-6 py-4 border-b border-gray-200">
            <ScoreBox label="AI score before" score={result.score_before} />
            <ArrowRight className="h-5 w-5 text-gray-400" aria-hidden />
            <ScoreBox label="After" score={result.score_after} />
            <label className="ml-auto flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
              <input
                type="checkbox"
                checked={showChanges}
                onChange={(e) => setShowChanges(e.target.checked)}
                className="accent-[#E87722] h-4 w-4"
              />
              Show changes
            </label>
          </div>
        )}

        <div className="flex-1 p-6 text-gray-800 text-base leading-relaxed whitespace-pre-wrap break-words">
          {result && showChanges
            ? result.diff.map((part, i) =>
                part.op === 'same' ? (
                  <span key={i}>{part.text}</span>
                ) : part.op === 'added' ? (
                  <ins key={i} className="bg-emerald-100 text-emerald-900 no-underline rounded-sm">
                    {part.text}
                  </ins>
                ) : (
                  <del key={i} className="bg-red-50 text-red-700 rounded-sm">
                    {part.text}
                  </del>
                ),
              )
            : result?.output || draft}
          {!result && !draft && !isRunning && !error && (
            <p className="text-gray-500">
              The rewritten text appears here, with its AI score before and after. Numbers, quotes and legal standards
              stay exactly as you wrote them.
            </p>
          )}
        </div>

        {result && (
          <p className="px-6 py-3 text-sm text-gray-600 border-t border-gray-200">
            {result.warnings.join(' ')}{result.warnings.length > 0 && ' '}
            The score comes from our own detector; others may disagree. Read the text before you use it.
          </p>
        )}
        {error && (
          <p role="alert" className="mx-6 mb-3 bg-red-50 text-red-700 px-4 py-2 rounded-lg text-sm border border-red-100">
            {error}
          </p>
        )}

        <div className="flex items-center justify-between gap-4 px-6 py-4 bg-gray-50 border-t border-gray-200">
          <p className="text-sm text-gray-600" aria-live="polite">
            {status}
          </p>
          <button
            type="button"
            onClick={run}
            disabled={isRunning || !text.trim()}
            className={`shrink-0 flex items-center gap-2 px-6 py-3 rounded-lg font-bold transition-colors ${
              isRunning || !text.trim()
                ? 'bg-gray-200 text-gray-500 cursor-not-allowed'
                : 'bg-[#E87722] text-white hover:bg-[#D06015]'
            }`}
          >
            {isRunning ? <RefreshCw className="animate-spin h-5 w-5" /> : <ArrowRight className="h-5 w-5" />}
            {isRunning ? 'Working' : result ? 'Humanize again' : 'Humanize text'}
          </button>
        </div>
      </div>
    </section>
  );
}
