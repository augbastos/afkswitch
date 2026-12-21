// Cosmetic labels beside the switch while away. Data only; off unless the `decorations`
// option is on. The note's text is never drawn: only a label a keyword picks.
// Plain keyword hits, not understanding: the earliest hit in the note's opening words wins.
const KINDS: [RegExp, string][] = [
  [/(?:^\s*work(?:ing)?\s*$|\b(?:(?:at|to|from|for|after|before|off)\s+work|night shift|shift work|meetings?|(?<!post |box |out of )office(?! hours)|trabalh\w*|turnos?|reuni\w*|escrit[oó]rio|expediente|emprego)\b)/i, '💼 at work'],
  [/\b(?:sleep(?!\s*mode)(?:s|ing|y)?|asleep|slept|nap(?:s|ping|ped)?|bedtime|(?:go|going|off) to bed|in bed|good ?night|dorm(?:ir|indo|i|e)\w*|sono|soneca|cochil\w*|cama|boa noite)\b/i, '💤 sleeping'],
  [/\b(?:(?<!coffee )shop(?:s|ping|ped)?|grocer(?:y|ies)|supermarket|mall|(?:super)?mercado(?! (?:livre|pago|financeiro|de trabalho))|compras?|compr(?:ar|ando|ei))\b/i, '🛒 shopping'],
  [/\b(?:travel(?:s|ing|ling|ed|led)?|trip to|(?:business|road|weekend|day|work)[ -]trips?|flights?(?! sim)|fly(?:ing)?|flew|airport|vacation|holidays?|viag(?:em|ens)|viaj\w*|v[oô]os?|aeroportos?|f[eé]rias|feriado|rodovi[aá]ria)\b/i, '🛫 traveling'],
]
const IDLE = [
  '🌳 at the park', '💃 dancing', '💬 chatting', '☕ coffee break',
  '🚶 out for a walk', '🎧 listening to music', '🍜 grabbing a bite', '📚 reading',
  '🦆 arguing with a duck', '🧦 hunting the other sock', '🍕 negotiating with a pizza',
  '🐈 being ignored by a cat', '🪴 talking to the plants',
]

/** A label for this absence: by keyword when the note has one, else one picked by `generation`, so it holds still. */
export function decoration(context: string | null, generation: number): string {
  // Only the opening words name the person's own absence; hyphenated compounds never count.
  const lead = ((context ?? '').split(/[,.;:!?\n]/)[0] ?? '').trim().split(/\s+/).slice(0, 4).join(' ').replace(/\S*-\S*/g, '_')
  let best: string | null = null
  let at = Infinity
  for (const [words, label] of KINDS) {
    const found = lead.search(words)
    if (found >= 0 && found < at) { at = found; best = label }
  }
  // A note with no keyword gets no label: it is about something we cannot name.
  return best ?? (context === null ? IDLE[generation % IDLE.length] ?? '' : '')
}
