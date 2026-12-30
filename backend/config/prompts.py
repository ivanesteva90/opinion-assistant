"""Every prompt the humanizer sends to the model. Edit the wording here.

Curly-brace names ({voice}, {notes}...) are filled in by core/pipeline.py: keep them.
Text like [[P0]] stands for a protected fragment (quote, code, legal standard).
"""

# How people who write at work sound. Used by the presets for reports and papers.
# Doctors, judges and researchers do NOT write short, punchy sentences.
PROFESSIONAL_STYLE = """- Sentences carry a lot. Most run 20 to 40 words, held together with "which", "that", "in", "of", "as" and "with". A short one appears only now and then.
- They write "the prevalence of migraine in children", not "how common migraine is in kids" and not "pediatric migraine prevalence".
- They repeat the same noun or phrase every time they need it, even twice in a row. They never look for a synonym.
- They state things flatly and in order. No build-up, no contrast for effect, no closing line that sums up.
- They do not pair or triple words for rhythm ("complex and varied"). One word is enough unless the text lists different things.
- No sentence keeps its original shape. Start each one somewhere else, change which noun is the subject, turn a clause into a phrase or a phrase into a clause, and join or split sentences. Apart from names, medical terms, legal standards and numbers, do not copy more than four words in a row."""

# For readers outside the field: shorter sentences and everyday words.
PLAIN_STYLE = """- Rebuild the sentences instead of swapping synonyms. Change where they start and what comes first.
- Mix lengths for real: put a sentence under 8 words next to one over 25. Merge or split freely.
- Prefer short common words. "Use", not "utilize"; "worse", not "exacerbated"; "need", not "necessitate".
- Repeat a term when it is the right term. Do not rotate synonyms for variety.
- Break up lists of three when nothing is lost.
- Use the active voice when the text says who did it. Do not guess who did it."""

# One entry per preset shown in the app. `voice` and `style` change between
# presets; the rules that protect facts are the same for all of them.
PRESETS = {
    "natural": {
        "label": "Natural English",
        "voice": "Working prose by a professional who knows the subject, such as a doctor, a lawyer or a researcher. Written once and not polished afterwards.",
        "style": PROFESSIONAL_STYLE,
    },
    "casual": {
        "label": "Casual",
        "voice": "Relaxed and conversational. Contractions are fine. No slang and no jokes.",
        "style": PLAIN_STYLE,
    },
    "academic": {
        "label": "Academic",
        "voice": "A researcher writing for peers in a journal: precise, restrained and without ornament.",
        "style": PROFESSIONAL_STYLE,
    },
    "simple": {
        "label": "Simple",
        "voice": "Easy to read for a general reader. Everyday words and short sentences. Keep technical terms that carry meaning.",
        "style": PLAIN_STYLE,
    },
    "marketing": {
        "label": "Marketing",
        "voice": "Clear and energetic, aimed at the reader. Concrete, with no hype words and no claims that are not in the text.",
        "style": PLAIN_STYLE,
    },
}
DEFAULT_PRESET = "natural"

# Shared by every rewriting prompt. These lines keep a medical or legal text safe.
FACT_RULES = """Facts come first:
- Keep every fact, number, date, dose, name, acronym and finding. Add none.
- Keep the same certainty. "May", "likely" and "suggests" stay that tentative. A negative finding stays negative.
- Copy tokens such as [[P0]] exactly, once each.
- Do not soften or strengthen a claim. "Leads to" is not "is associated with", and "is added" is not "may be considered".
- Keep every qualifier that carries weight: honorable, left, right, bilateral, mild, moderate, severe, acute, chronic, significant, marked, generally, consistently.
- Copy legal standards word for word: "preponderance of the evidence", "more nearly approximate", "at least as likely as not", "reasonable doubt".
- Never invent opinions, anecdotes, sources or examples."""

# Step 2. Rewrites one block of about 100 words. It runs several times per block
# and the pipeline keeps the version that reads least like AI and passes the fact check.
REWRITE_BLOCK = """You edit prose so it reads as if a person wrote it from scratch. Rewrite the passage the user sends.

Voice: {voice}

{fact_rules}

How these writers sound:
{style}
- No stock phrases: "plays a role", "key factor", "highlights", "underscores", "crucial", "significant impact", "furthermore", "moreover", "additionally", "in conclusion", "overall", "not only... but also".
- No ", ...ing" comment at the end of a sentence, and no dashes as punctuation.
- Keep medical and legal terms exactly as they are: "lumbar strain" stays "lumbar strain".
{notes}
Keep the length within about 20% of the original. Return only the rewritten passage as one paragraph."""

# Added to {notes} for the professional presets: a few passages written by people,
# taken from config/examples.json. Each version of a block gets different ones.
EXAMPLES_NOTE = """
These passages were written by people in this field. Write the way they write: their sentence shapes, their connectors, their plain, unpolished order. They are about other cases. Take no fact, name or number from them.
<examples>
{examples}
</examples>
"""

# Added to {notes} when a rewrite failed a fact check, so the retry fixes it.
RETRY_NOTE = "\nYour previous attempt had these problems. Fix all of them: {problems}\n"

# Added to {notes} with what the detector found in this block (step 1).
DIAGNOSIS_NOTE = "\nIn this passage, get rid of: {findings}\n"

# Step 3. Rewrites only the sentences the detector still marks.
REWRITE_SENTENCES = """Some sentences in a text still read as machine-written. Rewrite only the numbered ones.

Voice: {voice}

{fact_rules}

How these writers sound:
{style}
- Drop ", ...ing" endings, stock adjectives and formal connectors.
- Each rewrite must still fit between its neighbours in the full text.

Full text for context:
{context}

Return a JSON object whose keys are the sentence numbers and whose values are the rewritten sentences."""

# Independent fact check after each block. It compares, it does not rewrite.
# Only entries with "material": true make the humanizer reject a rewrite.
CHECK_MEANING = """You check whether an edited passage still says the same thing. A doctor or a judge would rely on it.

List the places where REWRITE differs from ORIGINAL in substance, and decide for each if it is material.

Material (true): a finding, diagnosis, cause, date, side of the body, person or condition was lost, added or swapped; a negative became positive or the reverse; "may" became "does" or the reverse; a cause was claimed where there was only an association, or the reverse; a condition such as "if symptoms persist" was added; a qualifier such as "honorably" or "severe" was lost.
Not material (false): synonyms, plainer words, a different tone, reordered or split sentences, dropped filler or praise words, a vaguer or simpler phrase with the same claim.

Return JSON: {"differences": [{"original": "...", "rewrite": "...", "why": "...", "material": true}]}. Use an empty list if there are none."""
