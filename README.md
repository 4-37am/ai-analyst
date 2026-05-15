# AI Assistant Prototype for Product Analytics

This prototype creates:

- synthetic analytics data in SQLite and CSV formats
- markdown knowledge files with schema and metric definitions
- a hybrid RAG layer over the markdown files
- a conservative AI agent that generates SQL, runs it, and answers only from available evidence

## Project structure

- `src/generate_data.py` - generates synthetic data and builds SQLite database
- `src/embeddings.py` - OpenAI embeddings API client
- `src/build_embeddings.py` - builds local embeddings index for markdown chunks
- `src/rag.py` - hybrid retrieval over markdown docs: semantic + lexical fallback
- `src/agent.py` - agent that combines RAG, SQL execution, and OpenAI Responses API
- `src/web_app.py` - lightweight web chat backend
- `src/telegram_bot.py` - Telegram bot bridge for the same assistant
- `docs/tables.md` - table descriptions
- `docs/metrics.md` - metric definitions
- `docs/golden_set.md` - ideal question/answer/SQL examples
- `data/analytics.db` - SQLite database
- `data/*.csv` - generated source data

## Setup

1. Generate data:

```bash
python3 src/generate_data.py
```

2. Set your API key:

```bash
export OPENAI_API_KEY=your_key_here
```

3. Build semantic index for docs:

```bash
python3 src/build_embeddings.py
```

4. Ask the assistant:

```bash
python3 src/agent.py "How many users opened a product by day over the last week across different countries?"
```

5. Run the web chat:

```bash
python3 src/web_app.py
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000).

6. Run the Telegram bot:

```bash
export TELEGRAM_BOT_TOKEN=your_telegram_bot_token
python3 src/telegram_bot.py
```

More details in [overview](https://github.com/4-37am/ai-analyst/blob/main/docs/assistant_overview.md).

## Notes

- The retriever splits `docs/*.md` into chunks by markdown sections.
- Semantic retrieval uses OpenAI embeddings and a local index stored in `data/doc_embeddings.json`.
- Retrieval is hybrid: semantic similarity is combined with lexical matching.
- If embeddings are unavailable, the system falls back to lexical retrieval.
- The answer is grounded in retrieved context and SQL results from `data/analytics.db`.
- If the model cannot confidently answer, the app returns a fallback "I don't know" style response instead of inventing facts.
- If `OPENAI_API_KEY` is missing, the prototype still works in a limited local fallback mode for the main questions described in `docs/golden_set.md`.
- The web UI shows the answer, the SQL used, and a result preview for each assistant message.
- The Telegram bot uses long polling and sends the same answer, SQL, and result preview as the main assistant when available.
