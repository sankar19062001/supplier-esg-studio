# Supplier ESG Studio

Pick a **buyer** (Ashok Leyland), a **category** (tyres) and **suppliers** (Apollo Tyres, CEAT, MRF). An agent collects each company's public reports; Groq extracts figures with verbatim quotes; rules verify and score them; the app shows the Tier 1 → 2 → 3 picture, the effect on the buyer's targets, Scope 3 and ratings, and ranks suppliers with TOPSIS (ESG + cost + quality).

Principle: **AI extracts, rules calculate, humans approve.** A figure is only "verified" if its quote is found on the cited page and the number appears inside the quote.

## Run it
```
pip install pypdf
set GROQ_API_KEY=gsk_...          (PowerShell: $env:GROQ_API_KEY="gsk_...")   (Mac/Linux: export ...)
python server.py                   -> open http://localhost:8000
```
Opening `index.html` directly also works (no agent, no key needed): you see the research-seed evidence and any previous agent run saved in `data/agent_output/`.

1. **Brief** - buyer, category, suppliers. "+ Add company" works for any new buyer/supplier.
2. **Evidence agent** - Run agent (once, beforehand; free Groq tier is ~8K tokens/min so it takes minutes per company). In the demo press **Replay last run**.
3. Documents it cannot download are listed with the exact link: save them into `data/reports/<company>/` (or use the upload box) and run again.
4. Every run writes `data/agent_output/<company>/` : `evidence.json`, `gaps.json`, **`gap_report.md`** (what it could not extract / download), `run_log.json`, `manifest.json`.

## What is real, what is assumed
| Real (from public documents) | Assumed (labelled in the app, editable) |
|---|---|
| Ashok Leyland Supplier Code of Conduct + Supplier ESG Process = the requirements | Vehicles, tyres per vehicle, tyre weight, price, emission factor |
| Supplier figures from Apollo SR FY26, MRF BRSR FY26, CEAT CDP FY25 | Scoring bands marked "assumed" |
| AL baseline (Scope 1+2, Scope 3, ratings) | Cost, quality, capacity inputs (hypothetical) |
| Rolling-resistance anchor (SAE) and tyre LCA anchor (retread LCA) | Rating-bridge model (teaching model, not Sustainalytics' method) |

Seed rows were read through a summarising reader - provisional until the agent verifies them against the PDFs.

## Known limits (say these in class)
- CEAT FY26 report was not retrievable; its figures are FY24/25 and its SBTi wording is inconsistent in the CDP response. Its 0% pathway score reflects "no quantified target found", not proof of none.
- Tier 2/3 disclosure is thin for everyone except natural rubber; the gap register is the finding.
- Intensity bases and boundaries differ between companies.
- No supplier publishes rolling-resistance for AL-fitted tyres - the biggest data request.

## Tests
`node tests/engine_test.js` · `python tests/agent_test.py` (mock Groq, 13 checks) · `python tests/server_test.py` · `python tests/ui_test.py`
Rebuild data after editing `tools/make_data.py`: `python tools/make_data.py`.
