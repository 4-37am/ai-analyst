# AI Assistant Overview

This document explains how the AI assistant works, how it classifies user questions, how embeddings and RAG are used, and what can be improved to make the system faster and cheaper without reducing answer quality.

## 1. What the assistant does

The assistant is an AI analyst that helps find answers about:

- the database structure
- metric definitions and calculation logic
- actual metric values and their performance over time

The assistant works only inside this domain. If a question does not belong to one of the supported categories, it returns:

`Your question is not relevenat to my domain.`

## 2. Request classification

The first step is request classification. The assistant tries to understand what kind of question the user asked. It supports exactly three categories:

### A. Table documentation questions

These are questions like:

- Which table contains payment method data?
- Where can I find order information?
- What does `item_id` mean in `f_events`?

For these questions, the assistant answers directly from documentation. SQL is not needed.

### B. Metric documentation questions

These are questions like:

- How is DAU calculated?
- What does GMV mean?
- Which data is used for retention calculation?

For these questions, the assistant also answers directly from documentation. SQL is not needed.

### C. Metric value questions

These are questions like:

- What was GMV by payment method over the last 30 days?
- How many orders were placed yesterday?
- What was DAU by country last week?

For these questions, the assistant must generate SQL, execute it against the SQLite database, and answer only from query results.

### D. Irrelevant questions

If the question is outside the supported domain, the assistant does not try to guess. It returns the domain-rejection message.

## 3. How classification works

Classification is handled in the agent layer.

High-level flow:

1. The user sends a question.
2. The assistant retrieves an initial small set of relevant documentation chunks from local markdown files.
3. A routing prompt asks the model to classify the question into one of four labels:
   - `table_docs`
   - `metric_docs`
   - `metric_value`
   - `irrelevant`
4. Based on the result, the assistant runs retrieval again with topic-specific weights.
5. Based on the final topic:
   - `table_docs` -> answer from docs only
   - `metric_docs` -> answer from docs only
   - `metric_value` -> generate SQL, run SQL, answer from results
   - `irrelevant` -> return domain-rejection message

This separation is important because not every valid user question requires SQL. For example, a documentation question should be answered from schema descriptions, not from database execution.

## 4. How embeddings and RAG work

The assistant uses local markdown files as its knowledge base:

- `docs/tables.md`
- `docs/metrics.md`
- `docs/golden_set.md`

### Step 1. Chunking

The markdown files are split into chunks by section headers. Each chunk becomes a small unit of knowledge.

Example:

- one chunk may describe `f_transactions`
- another chunk may define DAU
- another chunk may contain an example SQL query from the golden set

### Step 2. Embeddings

Each chunk is converted into a numeric vector using the OpenAI embeddings API. These vectors are stored locally in:

- `data/doc_embeddings.json`

Why embeddings are useful:

- they allow semantic search, not only keyword search
- the assistant can find relevant content even if the question is phrased differently from the documentation
- they improve recall for synonyms and natural language variations

Example:

- “Which table has payment methods?”
- “Where is payment_method stored?”

These questions are different at word level, but very close semantically. Embeddings help map both questions to the same documentation chunk.

### Step 3. Hybrid RAG retrieval

The retriever combines:

- semantic similarity from embeddings
- lexical matching from keyword-based search

This is called hybrid retrieval.

Why use both:

- semantic retrieval is better for meaning
- lexical retrieval is better for exact field names like `payment_method`, `item_id`, `f_orders`

The retriever ranks chunks and returns the top relevant pieces of context to the model. The model does not see all documentation, only the most relevant parts.

### Step 4. Topic-aware weighting

The assistant does not use the same lexical/semantic balance for every query type.

Current weights:

- `table_docs` -> `0.4 lexical / 0.6 semantic`
- `metric_docs` -> `0.5 lexical / 0.5 semantic`
- `metric_value` -> `0.3 lexical / 0.7 semantic`

Why the weights are different:

- `table_docs` questions often contain exact column names or table names, but still benefit from semantic matching when users describe data in natural language.
- `metric_docs` questions often use exact metric names such as `DAU`, `GMV`, `CTR`, so lexical matching gets more weight here.
- `metric_value` questions are usually more natural-language heavy and include time periods, filters, segments, and breakdowns, so semantic matching remains dominant.

This topic-aware retrieval is one of the most important improvements in the current version of the assistant.

## 5. How SQL answering works

For `metric_value` questions, the assistant uses a two-step process:

1. It generates SQL based on:
   - the user question
   - retrieved documentation
   - schema constraints
2. It executes the SQL against `data/analytics.db`
3. It builds the final answer only from the SQL result

This design reduces hallucinations because the final answer is grounded in actual query output rather than in the model’s memory.

## 6. What can be improved

The current design is already more reliable than a single-pass assistant because it separates routing, retrieval, and answer generation. Still, it can be improved further to become faster and cheaper without reducing accuracy.

### A. Rule-based preclassification

Today classification is model-based. A cheaper and faster option is:

- first apply simple rules for obvious cases
- use the LLM only for ambiguous questions

Example:

- if the question contains “which table”, “where is”, “what column” -> route directly to `table_docs`
- if it contains “how is metric calculated” -> route directly to `metric_docs`

This reduces LLM calls and improves latency.

### B. Smaller model for routing

The routing step is simpler than SQL generation and final answer writing. It can use a smaller and cheaper model.

Recommended pattern:

- small model for classification
- stronger model only for SQL generation and final answer

### C. Better document metadata and source filtering

Each chunk can be labeled with metadata such as:

- doc type: `tables`, `metrics`, `golden_set`
- table name
- metric name

This would make retrieval more targeted and reduce unnecessary context.

Example:

- `table_docs` could prioritize `tables.md`
- `metric_docs` could prioritize `metrics.md`
- `metric_value` could prioritize `metrics.md` and `golden_set.md`

### D. Caching

The system can cache:

- embeddings
- routing results for repeated questions
- SQL results for common queries over static demo data

Caching lowers both latency and API cost.

### E. Schema-aware SQL templates

For common metric-value questions, template SQL can be used before calling the model. This is cheaper and often more robust than generating SQL from scratch every time.

### F. Retrieval reranking

After the first retrieval step, a lightweight reranker can reorder the top chunks. This usually improves relevance and can reduce the number of tokens sent to the main model.

This is especially useful for `metric_value` questions where the best answer often depends on retrieving both:

- the metric definition
- the closest SQL example from the golden set

### G. Tighter SQL validation

Before execution, SQL can be checked against:

- allowed tables
- allowed columns
- forbidden operations

This improves reliability and prevents invalid or unsafe queries.

## 7. Summary

The assistant works as a domain-specific AI analyst with three supported question types:

- table documentation
- metric documentation
- metric values from data

Embeddings and hybrid RAG help the assistant find the right documentation context. Routing decides whether the answer should come from docs or from SQL. Topic-aware retrieval adjusts lexical and semantic weights depending on the type of question. When SQL is required, the final answer is grounded in actual database results.

The best next improvements are rule-based preclassification, smaller routing models, caching, source-aware retrieval, reranking, and SQL templates. These changes can make the assistant faster and cheaper while preserving or even improving answer accuracy.
