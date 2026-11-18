# Eval set

One JSON object per line in `questions.jsonl`:

| field | meaning |
| --- | --- |
| `id` | `q001`, `q002`, ... |
| `question` | the question as a user would type it |
| `style` | `msa` or `saudi` (dialect) |
| `answerable` | `false` if the site does not contain the answer |
| `sources` | list of record ids that hold the answer, e.g. `law078` (laborlaw.jsonl), `faq0291` (faq.jsonl), `evi052_1_p11` (regulations.jsonl page). Empty when not answerable |
| `note` | optional: near misses, broken pages, outdated FAQs, or answers that need judgment |
| `answer` | short reference answer (empty when not answerable) |

Target for week 1: 50 to 100 questions, about 20% dialect and 10 to 15% unanswerable.
Good sources of real questions: the site's FAQ page and the labor culture articles.
