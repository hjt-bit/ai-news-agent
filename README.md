# SIGNAL — Weekly AI Intelligence Briefing

An autonomous agent that fetches the week's AI news from trusted sources, picks the most important stories for two audiences (business leaders and everyday users), and generates a review bundle every Sunday evening (17:00 GST) for a Monday 08:00 GST issue. Publishing is manual — the agent never publishes.

Built as a learning project for the **MIT Applied Agentic** course.

![Preview](example_preview.png)

## What it does

The agent is a four-step pipeline:

1. **Fetcher** — Pulls RSS feeds from MIT Tech Review, OpenAI, AI News, VentureBeat, TechCrunch, The Verge, and Wired.
2. **Editor** — Asks the LLM to pick 2 stories for business leaders, 2 stories for everyday users, and 2 regional stories from the past 7 days.
3. **Writer** — Asks the LLM for a structured JSON summary of each story (headline, TL;DR, four labeled points).
4. **Publisher** — Renders the JSON into a clean HTML newsletter using a fixed design template.

The thinking happens in the LLM. The presentation happens in deterministic Python. That separation is the heart of agentic design: keep the creative parts creative and the predictable parts predictable.

## Quickstart

See [`BUILD_GUIDE.md`](BUILD_GUIDE.md) for the full step-by-step walkthrough — local run, GitHub setup, weekly automation.

```bash
pip3 install -r requirements.txt
export OPENAI_API_KEY="sk-..."
python3 agent.py
```

## Autonomous mode

A GitHub Action (`.github/workflows/weekly-newsletter.yml`) runs the agent every Sunday at 13:00 UTC (17:00 GST) and prepares a review bundle for the Monday 08:00 GST issue. Scheduled runs do not commit.

## Configuration

All knobs at the top of `agent.py`:

| Setting | Default | Purpose |
|---|---|---|
| `MODEL` | `gpt-4o-mini` | OpenAI model |
| `TEMPERATURE` | `0.3` | Predictability vs. creativity |
| `TOP_BUSINESS` | `2` | Business stories per issue |
| `TOP_EVERYDAY` | `2` | Consumer stories per issue |
| `LOOKBACK_DAYS` | `7` | News window |
| `SIGNUP_URL` | `"https://www.linkedin.com/newsletters/signal-7459465103449468928/"` | Subscribe-button destination |
| `SOURCES` | dict | RSS feeds |

## Cost

Cost per weekly run is not currently measured. The model is `gpt-4o-mini`.

## License

MIT.
