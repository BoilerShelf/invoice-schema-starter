# Invoice Schema Starter: Extract Invoice Data to Checked JSON

[![CI](https://github.com/BoilerShelf/invoice-schema-starter/actions/workflows/ci.yml/badge.svg)](https://github.com/BoilerShelf/invoice-schema-starter/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Invoice data extraction in Python with LangChain structured output: the model copies the fields into checked JSON, and plain Python checks the numbers and gives a reason for every problem. PDF invoices work too: their text is read first. It is a small backend for developers who want to see how to validate what a model extracts before building their own.

You bring the model: add your own API key, or plug in your own LangChain or LlamaIndex model. Without a key the app still starts, and an extract request returns a clear error that names the variable to set.

Need the full application? See [Document Workflow Delivery Kit](https://www.boilershelf.com/store/ai-agent-boilerplates/document-workflow-delivery-kit?utm_source=github&utm_medium=readme&utm_campaign=invoice-schema-starter).

## Example: invoice JSON with a wrong total

A real run with `gemini-3.5-flash-lite` on the shipped sample `total-wrong`, a made-up invoice that prints a total of 387.00 for 350.00 plus 28.00 of tax:

```json
{
  "status": "needs_review",
  "extracted": {
    "supplier_name": "Copper Kettle Catering",
    "invoice_number": "CK-0092",
    "issue_date": "2026-11-18",
    "due_date": "2026-11-25",
    "currency": "USD",
    "line_items": [
      {
        "description": "Lunch, per person",
        "quantity": "25",
        "unit_price": "14.00",
        "amount": "350.00"
      }
    ],
    "subtotal": "350.00",
    "taxes": [
      {
        "label": "Tax",
        "amount": "28.00"
      }
    ],
    "total": "387.00",
    "discounts": [],
    "charges": [],
    "other_fields": [
      {
        "label": "Address",
        "value": "12 Example Street, Sampletown"
      }
    ]
  },
  "invoice": {
    "schema_version": "invoice-v2",
    "supplier_name": "Copper Kettle Catering",
    "invoice_number": "CK-0092",
    "issue_date": "2026-11-18",
    "due_date": "2026-11-25",
    "currency": "USD",
    "line_items": [
      {
        "description": "Lunch, per person",
        "quantity": "25",
        "unit_price": "14.00",
        "amount": "350.00"
      }
    ],
    "subtotal": "350.00",
    "taxes": [
      {
        "label": "Tax",
        "amount": "28.00"
      }
    ],
    "total": "387.00",
    "discounts": [],
    "charges": [],
    "other_fields": [
      {
        "label": "Address",
        "value": "12 Example Street, Sampletown"
      }
    ]
  },
  "issues": [
    {
      "rule": "total",
      "field": "total",
      "message": "350.00 + 28.00 = 378.00, extracted 387.00"
    }
  ]
}
```

## Features

- The model reads, code decides. The model never judges its own output.
- LangChain structured output into two Pydantic schemas: one for what the model copied (all text), one typed with `Decimal` money and real dates.
- Six rules that collect every problem and give a reason for each.
- A check that catches a number the model quietly corrected.
- A way to check corrected values again with no model call.
- Fields that the schema does not name, such as an address or a reference number, kept as label and value pairs.
- PDF input with a choice of reader: Docling on your machine, or Gemini.

**Stack:** Python 3.12, FastAPI, Pydantic, LangChain, LlamaIndex (optional), Docling (optional), Docker Compose, pytest.

## Quick start: extract an invoice locally

Needs Docker and an API key from your model provider.

```bash
git clone https://github.com/BoilerShelf/invoice-schema-starter.git
cd invoice-schema-starter
cp backend/.env.example backend/.env
```

Open `backend/.env` and set `OPENAI_API_KEY`. For another provider see [Choose a model](#choose-a-model). Then:

```bash
docker compose up
```

The first build takes a while: the image holds the local PDF reader and its models, about 2.85 GB in all. In a second terminal:

```bash
curl -X POST http://localhost:8000/api/v1/samples/total-wrong/extract
```

The API listens on http://localhost:8000, with interactive docs at http://localhost:8000/docs. Without a key the request returns `400` with `PROVIDER_KEY_MISSING`.

Works on invoice text and on PDF invoices of up to 2 pages and 4 MB. It does not read image files, and nothing is saved.

## API: extract and check invoices

| Route | Use |
|---|---|
| `POST /api/v1/invoices/extract` | Invoice text in, checked fields out. Calls the model |
| `POST /api/v1/invoices/extract-pdf` | PDF file in (form field `file`). Reads the text, then does the same |
| `POST /api/v1/invoices/check` | Fields in, rules run again. No model and no key |
| `GET /api/v1/samples` | Names of the sample invoices |
| `POST /api/v1/samples/{name}/extract` | Runs a shipped sample |

`GET /health` returns `{"status": "ok"}`.

To send one of the shipped PDFs, from the main folder:

```bash
curl -X POST http://localhost:8000/api/v1/invoices/extract-pdf -F "file=@backend/samples/pdf/total-wrong.pdf"
```

### Request bodies

`/extract` takes 1 to 20,000 characters of text that is not blank:

```json
{"text": "Copper Kettle Catering\nInvoice number: CK-0092\n..."}
```

`/check` takes the `extracted` object from an earlier reply, with your corrections. `text` is optional. Without it the `not_in_text` rule is skipped.

```json
{"extracted": {"...": "..."}, "text": "..."}
```

### Reply

The extract and check routes reply with `status` (`passed` or `needs_review`), `extracted`, `invoice` and `issues`, as in the [example output](#example-invoice-json-with-a-wrong-total). `/extract-pdf` adds `text`, what was read from the PDF, so that you can compare it with the file.

The fields are `supplier_name`, `invoice_number`, `issue_date`, `due_date`, `currency`, `line_items` (`description`, `quantity`, `unit_price`, `amount`), `subtotal`, `taxes`, `discounts` and `charges` (each a list of `label` and `amount`; charges are shipping, tips and the like), `total` and `other_fields` (a list of `label` and `value`). `other_fields` holds whatever else is printed with a label. Which entries appear there depends on the model. Money is always text in JSON, never a float.

### Rules

| `rule` | Reports when |
|---|---|
| `schema` | A required value is missing or has the wrong form. The other rules then do not run and `invoice` is null |
| `line_amount` | Quantity times unit price, rounded half up to the cent, differs from the line's amount |
| `subtotal` | There are lines and a subtotal, and the subtotal is neither the sum of the lines nor that sum less the discounts |
| `total` | Subtotal (or the sum of the lines), less discounts, plus taxes and charges, is not the total |
| `dates` | The due date is before the issue date |
| `not_in_text` | A value the model returned is not printed in the invoice text |

Invoices differ, so a value that is not printed is not a problem, and a value printed in a wrong form is. Only `total` must be there, plus an `amount` on every line that is listed. A rule runs when the values it needs are present: without a subtotal, the line amounts are checked against the total, with the tax either added or already in the prices. The currency is kept as printed, such as `USD`, `$` or `Rs.`. `/check` accepts up to 500 entries in each list. A discount written inside a single line, such as a percentage off, is not worked out and that line is flagged.

This also means that `passed` does not say the invoice is complete: a value that is printed but that the model missed gives no warning. Amounts may differ by `AMOUNT_TOLERANCE`, one cent by default.

**About `not_in_text`.** When an invoice's total is wrong, a model may "fix" it so that the sum works. The sum rule then passes. But the new number is not printed anywhere, and this rule catches that. For the example above, sending the fields to `/check` with `total` changed to `378.00` gives `passed` without `text`. With the original text it gives:

```json
{"rule": "not_in_text", "field": "total", "message": "378.00 is not printed in the invoice text"}
```

The rule looks only for the supplier name, invoice number, amounts and other field values. It shows that a value is printed somewhere, not that it was put in the right field.

### Errors

All errors have the shape `{"error": {"code": "...", "message": "...", "details": {}}}`. Text from the provider's own error is not passed to the client.

| Status | `error.code` | Cause |
|---|---|---|
| `422` | `VALIDATION_ERROR` | The request is not valid |
| `422` | `INVALID_PDF`, `PDF_TOO_LARGE`, `PDF_TOO_MANY_PAGES` | The file cannot be used |
| `422` | `PDF_NO_TEXT`, `PDF_TEXT_TOO_LONG` | No text, or more than 20,000 characters, was read |
| `404` | `SAMPLE_NOT_FOUND` | No sample has that name |
| `400` | `PROVIDER_KEY_MISSING`, `OCR_KEY_MISSING` | No key. The message names the variable |
| `400` | `PROVIDER_PACKAGE_MISSING`, `OCR_PACKAGE_MISSING` | A package is not installed. The message names the command |
| `400` | `PROVIDER_UNKNOWN`, `OCR_PROVIDER_UNKNOWN` | The setting is not a known value |
| `400` | `MODEL_FACTORY_INVALID` | Your own model function cannot be loaded or does not return a model |
| `502` | `MODEL_OUTPUT_INVALID` | The reply does not fit the fields, or was cut off |
| `502` | `MODEL_REFUSED` | The model declined |
| `502` | `PROVIDER_ERROR` | The model call failed, for example with a wrong key |
| `502` | `OCR_FAILED` | The PDF could not be read |
| `504` | `MODEL_TIMEOUT`, `OCR_TIMEOUT` | The call ran out of time |

## How it works: the model reads, code decides

```text
invoice text ----------------------------+
                                         v
PDF -> page and size check -> reader -> text -> model (structured output)
                              (Docling               |
                               or Gemini)            v
                                             ExtractedInvoice (all text)
                                                     |
/check: your fields ---------------------------------+
                                                     v
                              Invoice (Decimal, date) -> rules -> passed / needs_review + issues
```

The model is asked to copy values as printed, never to calculate or correct, and to ignore instructions written inside the invoice. The call is in `backend/app/services/extraction.py`, the rules in `backend/app/services/rules.py` and the PDF readers in `backend/app/services/readers.py`.

Your invoice text is sent to the model provider you choose. With `OCR_PROVIDER=docling` the PDF file stays on your machine and only its text is sent. With `OCR_PROVIDER=gemini` the file is sent to Google. Check your provider's data terms before you send real invoices.

**This API has no login and spends your key.** For that reason Docker publishes it on `127.0.0.1` only. Put authentication in front of it before anyone else can reach it.

## Choose a model

Set these in `backend/.env`:

| `MODEL_PROVIDER` | `MODEL_NAME` | Key |
|---|---|---|
| `openai` (default) | `gpt-6-luna` (default) | `OPENAI_API_KEY` or `MODEL_API_KEY` |
| `anthropic`, `google_genai`, `groq` | a model id from that provider | `MODEL_API_KEY`, or `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, `GROQ_API_KEY` |
| `llamaindex:openai` | an OpenAI model id | `OPENAI_API_KEY` or `MODEL_API_KEY` |
| `custom` | not used | your function reads its own |

The packages for all of these are installed by default. The model has to support structured output.

For your own model, set `MODEL_PROVIDER=custom` and `MODEL_FACTORY=module:function`. The function takes no arguments and returns a LangChain chat model or a LlamaIndex LLM. Put the module in `backend/` and rebuild with `docker compose up --build`.

### Choose a PDF reader

| `OCR_PROVIDER` | Where it runs | Needs |
|---|---|---|
| `docling` (default) | Your machine | The `docling` extra. No key |
| `gemini` | Google | `GOOGLE_API_KEY`, or `MODEL_API_KEY` when `MODEL_PROVIDER=google_genai`. Model in `OCR_MODEL_NAME` |

**What has been checked.** On 2026-12-30, on Linux without Docker, `openai` with `gpt-6-luna` extracted the seven made-up text samples: the two clean ones passed and the five with a planted fault were marked `needs_review`. PDFs were not run with OpenAI. On 2026-12-29, on Linux without Docker, `google_genai` with `gemini-3.5-flash-lite` answered real requests. All invoices were made up:

| Sample | Result |
|---|---|
| `clean`, `clean-large-amounts` | `passed` |
| `line-amount-wrong` | only `line_amount` |
| `subtotal-wrong` | only `subtotal` |
| `total-wrong` | only `total` |
| `dates-wrong` | only `dates` |
| `total-missing` | only `schema`, field `total` |

The two PDFs in `backend/samples/pdf/` gave `total`, each with the Docling reader and with the Gemini reader. Three further invoices typed as text, with a discount and shipping, with a discount already in the subtotal, and with tax already in the prices, gave `passed`.

On 2026-12-30 the Docker image was built and started on Linux. A request without a key gave the clear error. With a stand-in model, one sample and both PDFs, read by Docling in the container, gave `total`.

Not run against the real provider: Anthropic, Groq, LlamaIndex and custom models. Not run at all: real invoices, real scans, two-page PDFs with a real reader, macOS, Windows. Confirm your key and model id on first use.

## Configuration

All settings are environment variables, read from `backend/.env`. See `backend/.env.example`. After a change run `docker compose up -d` again.

| Variable | Default | Use |
|---|---|---|
| `MODEL_PROVIDER` | `openai` | Who builds the model |
| `MODEL_NAME` | `gpt-6-luna` | Model id |
| `MODEL_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY` | empty | Your key |
| `MODEL_FACTORY` | empty | Only for `custom` |
| `MODEL_TIMEOUT_SECONDS` | `60` | Time limit for the model call |
| `OCR_PROVIDER` | `docling` | `docling` or `gemini` |
| `OCR_MODEL_NAME` | `gemini-3.5-flash-lite` | Only for `gemini` |
| `GOOGLE_API_KEY` | empty | Your Google key, for the `google_genai` model or the `gemini` reader |
| `OCR_TIMEOUT_SECONDS` | `180` | Time limit for reading a PDF |
| `AMOUNT_TOLERANCE` | `0.01` | Largest difference the amount rules accept |

## Run without Docker

On an Intel Mac, `uv sync --extra docling` fails, because the locked `torch` that Docling needs has no build for it. Use the Docker quick start, or leave out the extra and send text or use `OCR_PROVIDER=gemini`.

Needs Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```bash
cd backend
cp .env.example .env      # then set OPENAI_API_KEY
uv sync --extra docling
uv run uvicorn main:app --port 8000
```

Docling is large. Leave out `--extra docling` if you only send text or use `OCR_PROVIDER=gemini`. The first PDF read by Docling may need to download its models.

With plain `pip`: `python -m venv .venv`, activate it, `pip install -e .`, then `uvicorn main:app --port 8000`. For Docling use this instead of `pip install -e .`, which on Linux avoids the graphics card build of PyTorch:

```bash
pip install -e ".[docling]" --extra-index-url https://download.pytorch.org/whl/cpu
```

## Tests and linting

```bash
cd backend
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

191 tests run with no API key. Their fake models and fake server live in `backend/tests/` only. CI runs the linter, the tests and a secret scan on pull requests and on pushes to `main`.

## Project layout

```text
backend/
  main.py                    app factory, /health
  samples/                   made-up invoices, text and PDF
  app/routers/               invoice and sample routes
  app/schemas/invoice.py     the two invoice schemas, request and reply bodies
  app/services/extraction.py the model call and its errors
  app/services/rules.py      the six rules
  app/services/pdf.py        file checks
  app/services/readers.py    Docling and Gemini readers
  app/providers/             LangChain, LlamaIndex and custom providers
  app/core/                  settings and the error shape
  tests/                     fakes and tests
```

## What is not included

This is a starter that shows one pattern. It has no user interface, no image file input, no review queue or screen, no saved invoices, no duplicate detection, no confidence scores, no way to change the rules from outside the code, no other document types, no credit notes, no amounts written like `1.080,00`, no exports, no webhooks and no accounts or authentication.

## Taking it further

To use this for real you would add: a place to store invoices, a screen where a person corrects flagged fields, a duplicate check, and rules agreed with your finance team.

## Free kit or full kit

| | This free kit | [Document Workflow Delivery Kit](https://www.boilershelf.com/store/ai-agent-boilerplates/document-workflow-delivery-kit?utm_source=github&utm_medium=readme&utm_campaign=invoice-schema-starter) |
|---|---|---|
| Interface | API only | Next.js web app |
| Files | Invoice text and PDF | PDF, image, text and Markdown, up to 50 MB |
| Rules | Six, fixed in code | 14 validation rule types |
| Review | A `needs_review` status | Review queue to correct, approve or reject |
| Saved data and export | None | Document history, CSV and JSON export, signed webhooks |

The full kit column comes from its product page. Editions differ.

## FAQ

**Does it need an API key?**
Yes, to extract: set the key for your provider or plug in your own model through `MODEL_FACTORY`. Checking fields again with `/check` needs no model and no key.

**Does `passed` mean the invoice is right?**
No. It means the rules found no problem. A value that is printed but that the model missed gives no warning.

**Can it read scanned invoices or images?**
It reads PDF files of up to 2 pages and 4 MB, with Docling on your machine or with Gemini. One made-up scan was tested, no real ones. It does not read image files.

**Can I use it in a commercial project?**
Yes. It is MIT licensed. Add authentication first: the API has no login and spends your key.

## Learn more

- Guide: [Validate Extracted Invoice Data in Python](https://www.boilershelf.com/articles/validate-extracted-invoice-data-python?utm_source=github&utm_medium=readme&utm_campaign=invoice-schema-starter)
- Full application: [Document Workflow Delivery Kit](https://www.boilershelf.com/store/ai-agent-boilerplates/document-workflow-delivery-kit?utm_source=github&utm_medium=readme&utm_campaign=invoice-schema-starter) is paid source code for a complete document processing application.
- All kits: [boilershelf.com](https://www.boilershelf.com/?utm_source=github&utm_medium=readme&utm_campaign=invoice-schema-starter)

## Contributing

Bug reports and small fixes are welcome. Please open an issue before a large change.

## License

MIT. See [LICENSE](LICENSE).
