import { useState } from 'react';
import { ArrowRight, RefreshCw, ShieldAlert } from 'lucide-react';
import { detect, type DetectResult } from '../lib/ai';

const TONE: Record<DetectResult['verdict'], { text: string; bar: string }> = {
  ai: { text: 'text-red-600', bar: 'bg-red-500' },
  mixed: { text: 'text-amber-600', bar: 'bg-amber-400' },
  human: { text: 'text-emerald-600', bar: 'bg-emerald-500' },
  inconclusive: { text: 'text-gray-600', bar: 'bg-gray-300' },
};

export default function AIDetector() {
  const [text, setText] = useState('');
  const [result, setResult] = useState<DetectResult | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const words = text.trim() ? text.trim().split(/\s+/).length : 0;

  const scan = async () => {
    setIsAnalyzing(true);
    setError(null);
    setResult(null);
    try {
      setResult(await detect(text));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to analyze the text. Please try again.');
    } finally {
      setIsAnalyzing(false);
    }
  };

  return (
    <div className="w-full flex flex-col lg:flex-row gap-8 min-h-[600px]">
      <section className="flex-1 flex flex-col min-w-0">
        <label htmlFor="detector-input" className="text-xl font-bold text-[#00263E] mb-4">
          Text to check
        </label>
        <textarea
          id="detector-input"
          className="flex-1 w-full min-h-[300px] lg:min-h-[500px] p-6 rounded-t-xl border border-gray-300 bg-white text-gray-800 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-[#E87722] resize-none text-base leading-relaxed"
          placeholder="Paste at least 80 words. English only for now."
          maxLength={20000}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="bg-gray-50 border-x border-b border-gray-300 rounded-b-xl px-6 py-3 flex justify-between items-center gap-4">
          <span className="text-sm text-gray-600">{words} words</span>
          <button
            type="button"
            onClick={scan}
            disabled={isAnalyzing || !text.trim()}
            className={`flex items-center gap-2 px-6 py-3 rounded-lg font-bold transition-colors ${
              isAnalyzing || !text.trim()
                ? 'bg-gray-200 text-gray-500 cursor-not-allowed'
                : 'bg-[#E87722] text-white hover:bg-[#D06015]'
            }`}
          >
            {isAnalyzing ? <RefreshCw className="animate-spin h-5 w-5" /> : <ArrowRight className="h-5 w-5" />}
            {isAnalyzing ? 'Scanning' : 'Scan text'}
          </button>
        </div>
        {error && (
          <p role="alert" className="mt-3 bg-red-50 text-red-700 px-4 py-2 rounded-lg text-sm border border-red-100">
            {error}
          </p>
        )}
      </section>

      <section className="w-full lg:w-[460px] flex flex-col gap-4" aria-live="polite" aria-label="Result">
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
          {!result && (
            <div className="text-center py-12 text-gray-500">
              <ShieldAlert className="h-12 w-12 text-gray-300 mx-auto mb-4" />
              <p>{isAnalyzing ? 'Reading the text...' : 'The result appears here.'}</p>
            </div>
          )}
          {result && (
            <>
              <p className={`text-2xl font-bold ${TONE[result.verdict].text}`}>{result.label}</p>
              {result.score !== null && (
                <>
                  <p className="mt-2 text-[#00263E]">
                    <span className="text-5xl font-extrabold">{result.score}%</span>
                    <span className="ml-2 text-sm text-gray-600">AI score</span>
                  </p>
                  <div className="mt-4 h-3 bg-gray-100 rounded-full overflow-hidden">
                    <div className={`h-full ${TONE[result.verdict].bar}`} style={{ width: `${result.score}%` }} />
                  </div>
                </>
              )}
              <p className="mt-4 text-sm text-gray-700 leading-relaxed">{result.reasoning}</p>
              {result.score !== null &&
                result.warnings.map((w) => (
                  <p key={w} className="mt-3 text-sm text-amber-800 bg-amber-50 border border-amber-100 rounded-lg px-3 py-2">
                    {w}
                  </p>
                ))}
            </>
          )}
        </div>

        {result && result.sentences.length > 0 && (
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
            <h3 className="text-sm font-bold text-[#00263E] mb-1">Sentence by sentence</h3>
            <p className="text-sm text-gray-600 mb-3">Highlighted sentences read as AI-like.</p>
            <ul className="space-y-2 max-h-96 overflow-y-auto pr-1">
              {result.sentences.map((s) => (
                <li
                  key={s.start}
                  className={`text-sm leading-relaxed rounded-md px-3 py-2 flex gap-3 ${
                    s.flagged ? 'bg-orange-100 text-gray-900' : 'text-gray-700'
                  }`}
                >
                  <span className="flex-1 min-w-0 break-words">{s.text}</span>
                  <span className="shrink-0 tabular-nums text-gray-600">{s.score === null ? 'short' : `${s.score}%`}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {result && (
          <p className="text-sm text-gray-600 px-1">
            This is a probability, not proof. Never use it alone to accuse someone of using AI.
          </p>
        )}
      </section>
    </div>
  );
}
