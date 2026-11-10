# Eval set

One JSON object per line in `questions.jsonl`:

| field | meaning |
| --- | --- |
| `id` | `q001`, `q002`, ... |
| `question` | the question as a user would type it |
| `style` | `msa` or `saudi` (dialect) |
| `answerable` | `false` if the site does not contain the answer |
| `sources` | list of `{"url": ...}` holding the answer; add `"article": n` for legal text, `"page": n` for PDFs |
| `answer` | short reference answer (empty when not answerable) |

Target for week 1: 50 to 100 questions, about 20% dialect and 10 to 15% unanswerable.
Good sources of real questions: the site's FAQ page and the labor culture articles.
The example line below is a format sample only; replace it with real questions.
