import { useState } from 'react';
import { Type } from 'lucide-react';
import HumanizerPanel from './HumanizerPanel';

const MAX_CHARS = 20000;

export default function AIHumanizer() {
  const [text, setText] = useState('');
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;

  return (
    <div className="w-full flex flex-col lg:flex-row gap-8 min-h-[600px]">
      <section className="flex-1 flex flex-col min-w-0">
        <label htmlFor="humanizer-input" className="text-xl font-bold text-[#00263E] mb-4 min-h-9 flex items-center">
          Your text
        </label>
        <textarea
          id="humanizer-input"
          className="flex-1 w-full min-h-[300px] lg:min-h-[500px] p-6 rounded-t-xl border border-gray-300 bg-white text-gray-800 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-[#E87722] resize-none text-base leading-relaxed"
          placeholder="Paste the draft you want to humanize. English only for now."
          maxLength={MAX_CHARS}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <p className="bg-gray-50 border-x border-b border-gray-300 rounded-b-xl px-6 py-3 text-sm text-gray-600 flex items-center gap-2">
          <Type className="h-4 w-4" />
          {words} words
          {words > 0 && words < 80 && <span>(under 80, so there will be no AI score)</span>}
        </p>
      </section>
      <HumanizerPanel text={text} />
    </div>
  );
}
