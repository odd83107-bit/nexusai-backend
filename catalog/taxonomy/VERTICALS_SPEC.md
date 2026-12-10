# VERTICALS_SPEC — routing a bare word to the right vertical

For the search-engine session. Data: `catalog/taxonomy/verticals/` — `vertical_words.json` and one
`default_meanings_<vertical>.json` for pharma, games, furniture, music, books. Electronics keeps `default_meanings.json`.
Built by `build_vertical_meanings.py` from `vertical_meanings_manual.py`; `check.py` validates them.

**Basis, stated plainly:** none of these five verticals is in the published catalogue yet, so nothing here was measured
on products. Pharma, games and furniture carry one weak number per word (in how many discovered stores the word is a
category or a sample title); music and books have no discovery file and rest on shopping knowledge alone. Re-measure
when the catalogues exist, and expect corrections.

## 1. Which vertical answers

After the usual cleaning of the query:

1. The whole text is a word of `vertical_words.json` (`word` or `aliases`) → the answer comes from `default` if that
   vertical is live (`server.LIVE_VERTICALS`), else from the first live vertical in `verticals`. If none is live: "אין לנו כרגע".
2. The text is that word plus one of a `clarify[].words` → that clarify's `vertical`, even if it is not the default
   ("קונסולה לכניסה" → furniture, "מיקסר 12 ערוצים" → music, "משחק ps5" → electronics).
3. The word is known to exactly one vertical (an entry or a type name of one dictionary only) → that vertical.
4. Otherwise: today's behaviour (each live catalogue is asked; the one with exact matches answers).

The other verticals of a cross word are shown as a row "גם ב: רהיטים (שולחן קונסולה)", never mixed into the list.
A few words are marked in `reason` as not sharp ("צבע", "בקבוק", "עגלה"): for these prefer showing the groups by vertical.

Three defaults change the day a vertical goes live, and the electronics dictionary must follow: "עדשות" (contact lenses
once pharma is live; camera lenses until then), "סיר" (cookware once home goods are live; electric cooker until then),
"שעון" (reconsider a wrist watch when fashion is live).

## 2. Inside the vertical

Each `default_meanings_<vertical>.json` has the same `entries` as the electronics file (`q`, `aliases`, `kind`, `expect`,
`also_ok`, `forbid_lead`, `clarify`, `reason`) and is applied by ENGINE_SPEC.md sections 2–5 unchanged. The differences:

* `types` are defined in the file itself (`id`, `name_he`, `names`) because `types.json` has no types for these verticals;
  `simple_names` maps the remaining type names to their type.
* There is no accessory / price-floor data yet: only the tier order by `expect` / `also_ok` / `forbid_lead` applies.
* A product's type must be read from the store's category path as well as the title: in furniture and pharma the
  title often carries only a model name ("LISBON", "Anthelios"); see `stores/furniture-attributes.md`, `stores/pharma-attributes.md`.
* Brand-only and line-only queries are not covered for these verticals (no brand list yet).

## 3. Control

Not built yet: a control like `bare_queries.py` needs a catalogue to run on. When a vertical's catalogue is published,
the same test can read its dictionary (`--vertical <id>`), and the baseline should be published before the vertical opens.
