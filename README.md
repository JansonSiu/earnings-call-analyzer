# Earnings call scorer

Score one earnings call from its transcript. The primary score measures how directly management answers analysts during Q&A. A separate score captures management’s stated business outlook across the call. Each run reads the original rubric in `earnings_call_scoring_prompt.txt`.

## Try the example offline

Run these commands from the project directory with Python 3.9 or later. The project uses only the Python standard library.

```sh
python3 -m earnings_call_scorer check \
  --call-id harbor-fy26-q2 \
  --current examples/current.txt \
  --prior examples/prior.txt \
  --report examples/report.json
```

This checks and prints a hand-scored report for a fictional manufacturer. Its three answers earned grades of 0, 1 and 2. The first quantifies an order decline, the second gives a shipping window for only some orders, and the third discusses customer relationships in response to a question about cancellation rights. Their mean gives a Q&A score of **5.0/10**. The separate **2/10** outlook reflects delayed upgrades, lower expected sales and thinner margins.

## Score a transcript

Set `OPENAI_API_KEY` in your environment. The `score` command sends the supplied transcripts to the OpenAI Responses API and prints one JSON object on success. A live run uses your API account. Supply plain UTF-8 text and preserve the speaker labels, section headings and timestamps available in your source.

```sh
python3 -m earnings_call_scorer score \
  --call-id harbor-fy26-q2 \
  --current examples/current.txt \
  --prior examples/prior.txt > score.json
```

Replace the example paths and ID for your call. Omit `--prior` for a single transcript. The scorer then records the missing prior and returns a null narrative shift. Use `--model` or `OPENAI_MODEL` to override the default `gpt-4.1` with a Responses API model that supports strict structured outputs. The full input and report must fit the selected model’s limits. [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

## Read and verify a score

- A grade of 0 means management addresses the question directly. A concrete reason for an unknown or a clear disclosure policy can earn 0. A grade of 1 indicates a material gap in a partial answer. A grade of 2 indicates that management sidesteps the central question.
- The application calculates five times the mean grade, rounded to one decimal. Read it alongside `graded_unit_count`. When no units qualify, Q&A is visibly incomplete, or speaker roles are unclear, the score is null. Gradable exchanges remain available for review.
- The report also includes guidance by metric and forecast period, capital spending tone, forward-looking specificity, management’s cautious statements, the biggest supported shift from the prior call and data-quality notes.
- The application checks field types, permitted values, consecutive unit IDs, question order, and whether excerpts, speaker names and timestamps occur in the current transcript. The model judges question boundaries, attribution, answer quality, outlook and forecast comparability. Inspect the passages in context when reviewing those judgments.

To check a saved result, use the offline command above with your original inputs and `--report score.json`. Errors go to stderr and return a nonzero exit status.

## Run the tests

```sh
python3 -m unittest discover -s tests -v
```

The suite uses a simulated API response to exercise the scoring command without credentials.
