# GenRank.com API v2

This document is the whole reference for the GenRank.com read API. It is written for people and for agents alike: hand over this URL and a key, nothing else. Plain text: https://www.genrank.com/api/v2/docs.md. The same text as a page: https://www.genrank.com/data/api. OpenAPI 3.1: https://www.genrank.com/api/v2/docs.

## Quick start

1. Get a key. Sign in on the site with a Google account and issue one at https://www.genrank.com/api-key: it is free, needs no application, and reads the index at 10 requests a minute, 100 a day and 1,000 a month. A key is a string starting with `grk_`, shown once. Keep it on a server; never put it in a browser.
2. Send `Authorization: Bearer <key>` and a `language` query with every request. `language=ko` is the Korean index, `language=en` the North American one, `language=ja` the Japanese one. They never mix.
3. First call:

   ```bash
   curl -H "Authorization: Bearer $GENRANK_API_KEY" \
     "https://www.genrank.com/api/v2/categories?language=ko&q=dental"
   ```

4. To look at one brand, find its id with `/entities/search?q=<brand>&language=ko` (or by its website, `/entities/search?domain=<host>&language=ko`), then call `/entities/{id}/overview?language=ko`. One answer carries its category ranks, top questions, the brands named alongside it, the sources cited, its regional ranks, a four-week trend and the run status. When a website is stored for the brand, `entity.site` adds what that site lets search and AI crawlers read, who links to it, and which pages cited by answers link to it.
5. Read again when a new edition is out: every week for the Korean index (a week starts Sunday 00:00 KST), every month for the North American and Japanese ones. An edition's numbers are final once `/runs?language=ko` reports that run as `completed`. Keep what you read and show it from your own store: the numbers do not change in between.
6. When you show the numbers to others, name GenRank.com as the source.

Response shapes are defined by the reference below and by the OpenAPI document. Errors are always `{ "error": "...", "code": "..." }`.

## Endpoints

Base URL: `https://www.genrank.com/api/v2`. Every route is GET. Columns: the parameter, where it goes, whether it is required, what it means.

### Categories

#### `GET /categories`

The category tree as a flat list with question and brand counts and the top three of each; with q, the categories matching a name, key or question texts

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `q` | query | no | 2 to 100 characters, percent-encoded as UTF-8: a key, a name, or words that appear in question texts |
| `limit` | query | no | 1 to 1000, default 1000 |
| `offset` | query | no | Default 0 |

Response `CategoriesResponse`:

- `meta`: object
- `total`: integer
- `categories`: array of object
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
  - `parent_key`: string
  - `questions`: integer (Active national questions in the subtree)
  - `regional_questions`: integer
  - `brands`: integer (Entities ranked in this category)
  - `leaders`: array of object (Top three of the current ranking)
    - `id`: string
    - `slug`: string
    - `name`: string
    - `score`: number
  - `match`: object
    - `kind`: `exact` | `name` | `question` (What matched q: the key or a name exactly, a name partially, or question texts)
    - `score`: number

Statuses: 200, 304, 400, 401, 403, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/categories?language=ko"
```

#### `GET /categories/{key}`

One category: node, ancestors, children, and how many editions of its ranking are kept

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `key` | path | yes | Category key (slug) |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |

Response `CategoryDetailResponse`:

- `meta`: object
- `category`: object
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
  - `parent_key`: string
  - `questions`: integer (Active national questions in the subtree)
  - `regional_questions`: integer
  - `brands`: integer (Entities ranked in this category)
  - `leaders`: array of object (Top three of the current ranking)
    - `id`: string
    - `slug`: string
    - `name`: string
    - `score`: number
  - `match`: object
    - `kind`: `exact` | `name` | `question` (What matched q: the key or a name exactly, a name partially, or question texts)
    - `score`: number
- `ancestors`: array of object (Root first)
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
- `children`: array of object
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
  - `parent_key`: string
  - `questions`: integer (Active national questions in the subtree)
  - `regional_questions`: integer
  - `brands`: integer (Entities ranked in this category)
  - `leaders`: array of object (Top three of the current ranking)
    - `id`: string
    - `slug`: string
    - `name`: string
    - `score`: number
  - `match`: object
    - `kind`: `exact` | `name` | `question` (What matched q: the key or a name exactly, a name partially, or question texts)
    - `score`: number
- `rollup`: object
  - `weeks_measured`: integer
  - `latest_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `methodology_version`: string

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/categories/services-health-dental?language=ko"
```

#### `GET /categories/{key}/rankings`

The ranking of a category in one kept edition (default: the latest), with each entity's previous rank. National only. Korean editions are weekly; North American and Japanese ones are monthly and kept from the edition of 1 December 2026 (week_start 2026-11-29).

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `key` | path | yes | Category key (slug) |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `week` | query | no | The edition's week start (Sunday, YYYY-MM-DD): for a monthly edition, the week its run belongs to. Default: the latest kept edition. |
| `limit` | query | no | 1 to 100, default 50 |
| `offset` | query | no | 0 to 10000, default 0 |

Response `CategoryRankingsResponse`:

- `meta`: object
- `category`: object
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
- `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
- `previous_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
- `methodology_version`: string
- `total`: integer
- `offset`: integer
- `rankings`: array of object
  - `id`: string
  - `slug`: string
  - `name`: string
  - `rank`: integer
  - `score`: number (GenRank.com score: the unbounded weighted sum behind the rank)
  - `previous_rank`: integer (Rank in the previous kept edition; NULL when new or not comparable)

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/categories/services-health-dental/rankings?language=ko"
```

#### `GET /categories/{key}/history`

Top N of a category per kept edition with the methodology version of each; one entity's rows added with `entity`. National only.

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `key` | path | yes | Category key (slug) |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `weeks` | query | no | Kept editions, 1 to 104, default 26 |
| `top` | query | no | 1 to 50, default 10 |
| `entity` | query | no | Entity id or slug to include regardless of rank |

Response `CategoryHistoryResponse`:

- `meta`: object
- `category`: object
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
- `weeks`: array of object (Kept weeks, oldest first; a change of major methodology version is a break)
  - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `methodology_version`: string
- `entities`: array of object
  - `id`: string
  - `slug`: string
  - `name`: string
  - `current_rank`: integer
- `points`: array of object
  - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `entity_id`: string
  - `rank`: integer
  - `score`: number

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/categories/services-health-dental/history?language=ko"
```

#### `GET /categories/{key}/graph`

Co-mention graph of the top entities and the domain-to-entity source flow over the last four weeks. National only.

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `key` | path | yes | Category key (slug) |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `nodes` | query | no | 5 to 100, default 50 |
| `min_answers` | query | no | Edges below this many shared answers are dropped; 1 to 50, default 2 |
| `domains` | query | no | 1 to 30, default 10 |

Response `CategoryGraphResponse`:

- `meta`: object
- `category`: object
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
- `window`: object
  - `from_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `to_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `weeks`: `4`
- `nodes`: array of object
  - `id`: string
  - `slug`: string
  - `name`: string
  - `rank`: integer
  - `answers`: integer (Answers naming the entity in the window)
- `edges`: array of object
  - `a`: string
  - `b`: string
  - `answers`: integer (Answers naming both)
  - `questions`: integer
  - `surfaces`: integer
- `sources`: object
  - `domains`: array of object
    - `domain`: string
    - `type`: string
    - `answers`: integer
  - `entities`: array of object
    - `id`: string
    - `slug`: string
    - `name`: string
    - `rank`: integer
  - `links`: array of object
    - `domain`: string
    - `entity_id`: string
    - `answers`: integer

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/categories/services-health-dental/graph?language=ko"
```

#### `GET /categories/{key}/matrix`

Mentions and trials per surface for the top entities of a category over the 4-week window; counts only. National only.

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `key` | path | yes | Category key (slug) |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `limit` | query | no | Entities, 1 to 50, default 15 |
| `pin` | query | no | An entity id or slug to keep as a row whatever its rank, marked pinned; repeat for more, up to 5. A merged entity's old id leads to the entity that holds it now; an unknown one is ignored. A pinned entity within limit is not repeated; one not ranked in the category comes last with rank null, its cells the category's trials and its mentions there (2.6.0) |

Response `CategoryMatrixResponse`:

- `meta`: object
- `category`: object
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
- `window`: object
  - `from_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `to_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
- `surfaces`: array of object
  - `model_id`: string
  - `name`: string
  - `role`: `scored` | `observed`
  - `weight`: number
- `rows`: array of object
  - `id`: string
  - `slug`: string
  - `name`: string
  - `rank`: integer (Rank in the category; null for a pinned entity not ranked in it (2.6.0))
  - `pinned`: boolean (Asked for with pin= (2.6.0); a pinned entity ranked within limit is not repeated)
  - `cells`: array of object (One cell per surface, in `surfaces` order. trials is the category's answers measured on the surface, the same for every row)
    - `model_id`: string
    - `trials`: integer
    - `mentions`: integer
  - `total`: object
    - `trials`: integer
    - `mentions`: integer

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/categories/services-health-dental/matrix?language=ko"
```

#### `GET /categories/{key}/questions`

Questions of a category and its descendants; with region_id, that region's questions and their publish gates

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `key` | path | yes | Category key (slug) |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `region_id` | query | no | The id or the slug of a region from /regions (the slug since 2.13.0). Scopes the call to that region of the regional index; omit for the national index. An unknown one answers 400 UNKNOWN_REGION. |
| `limit` | query | no | 1 to 200, default 100 |
| `offset` | query | no | Default 0 |

Response `CategoryQuestionsResponse`:

- `meta`: object
- `category`: object
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
  - `priority`: string
  - `t`: string
- `questions`: array of object
  - `id`: string
  - `slug`: string
  - `text`: string
  - `intent`: `best` | `compare` | `choose` | `transactional`
  - `topic`: string
  - `region_id`: string
  - `status`: `active` | `retired`
  - `retired_at`: string
  - `replaced_by`: string (Slug of the follow-up question when retired)
  - `rank`: object
    - `score`: number
    - `search_component`: number
    - `estimate_component`: number
    - `basis`: `none` | `search_only` | `estimate_only` | `combined`
    - `computed_at`: string
  - `signals`: object
    - `naver_pc`: integer
    - `naver_mobile`: integer
    - `google`: integer
    - `fetched_at`: string
  - `estimates`: array of object
    - `model_id`: string
    - `rank`: integer
  - `first_measured_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `weeks_measured`: integer
  - `gate`: object
    - `published`: boolean
    - `entities`: integer
    - `models_agreeing`: integer
    - `weeks`: integer
- `total`: integer

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/categories/services-health-dental/questions?language=ko"
```

#### `GET /categories/{key}/citations`

Sources the answers of a category (and its descendants) cited in one week: domains with distinct answer, question and model counts, and each domain's most cited pages

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `key` | path | yes | Category key (slug) |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `week` | query | no | Week start (Sunday, YYYY-MM-DD). Default: the latest week with citations for this category. |
| `limit` | query | no | Domains, 1 to 50, default 20 |
| `urls` | query | no | Pages per domain, 0 to 10, default 3 |

Response `CategoryCitationsResponse`:

- `meta`: object
- `category`: object
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
- `week_start`: string (The week shown; NULL when the category has no citations yet)
- `weeks`: array of string (Weeks with citation data for this category, newest first)
- `answers`: array of object (Per surface of the panel, by weight as in /models, then any other surface measured that week (2.6.0). Empty for weeks kept before 18 October 2026)
  - `model_id`: string
  - `asked`: integer (Cells measured: every question asked on this surface, including those where the surface showed no AI answer or the call failed (the denominator of the public sources page))
  - `answers`: integer (Cells with an AI answer)
  - `cited_answers`: integer (Answers citing at least one source)
- `types`: array of object (Every domain of the week folded by type, not cut by `limit`: all nine types, each with every surface (2.6.0))
  - `type`: `portal` | `social` | `community` | `directory` | `shopping` | `media` | `reference` | `public` | `other`
  - `by_model`: array of object (One entry per surface, zeros included. responses counts an answer once however many sites of the type it cites, so it can be less than the sum of the type's domains)
    - `model_id`: string
    - `responses`: integer (Distinct answers of this surface that cited it in the week)
    - `questions`: integer (Questions those answers belong to)
    - `answers`: integer (Answers this surface gave in the week (an AI answer was there): the denominator of the share)
- `domains`: array of object
  - `domain`: string
  - `type`: `portal` | `social` | `community` | `directory` | `shopping` | `media` | `reference` | `public` | `other`
  - `responses`: integer (Distinct answers that cited this domain)
  - `questions`: integer
  - `models`: integer
  - `by_model`: array of object (One entry per surface, in `answers` order, zeros included (2.6.0))
    - `model_id`: string
    - `responses`: integer (Distinct answers of this surface that cited it in the week)
    - `questions`: integer (Questions those answers belong to)
    - `answers`: integer (Answers this surface gave in the week (an AI answer was there): the denominator of the share)
  - `urls`: array of object (The most cited pages of this domain)
    - `url`: string
    - `title`: string
    - `responses`: integer (Distinct answers that cited this URL)

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/categories/services-health-dental/citations?language=ko"
```

### Entities

#### `GET /entities/search`

Find entities by name or alias (q) or website domain; with region_id, that region's entities join the national ones

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `q` | query | no | Name or alias, 2 to 100 characters, percent-encoded as UTF-8. q or domain is required. |
| `domain` | query | no | Website host, e.g. example.com |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `region_id` | query | no | The id or the slug of a region from /regions (the slug since 2.13.0). Scopes the call to that region of the regional index; omit for the national index. An unknown one answers 400 UNKNOWN_REGION. |
| `limit` | query | no | 1 to 20, default 10 |

Response `EntitySearchResponse`:

- `meta`: object
- `entities`: array of object
  - `id`: string
  - `slug`: string
  - `name`: string
  - `type`: string
  - `aliases`: array of string
  - `website`: string
  - `region_id`: string
  - `parent_entity_id`: string
  - `categories`: array of object
    - `key`: string
    - `name_ko`: string
    - `name_en`: string
    - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
    - `level`: integer
    - `geo_mode`: `city` | `metro` | `country`
  - `score_summary`: object
    - `inclusion_rate_4w`: number
    - `trials_4w`: integer
    - `mentions_4w`: integer
    - `questions`: integer
  - `match`: object (How the entity was found (2.2.0): sound is the same Hangul/Latin sound skeleton, semantic is vector similarity (the Korean index only))
    - `kind`: `exact` | `name` | `alias` | `sound` | `semantic` | `website` | `domain`
    - `score`: number

Statuses: 200, 304, 400, 401, 403, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/entities/search?q=starbucks&language=ko"
```

#### `GET /entities/{id}`

Entity detail: categories, per-question and per-model 4-week numbers, peers, region and parent when regional

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `id` | path | yes | Entity id or slug |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |

Response `EntityDetailResponse`:

- `meta`: object
- `entity`: object
  - `id`: string
  - `slug`: string
  - `name`: string
  - `type`: string
  - `aliases`: array of string
  - `website`: string
  - `region_id`: string
  - `parent_entity_id`: string
  - `categories`: array of object
    - `key`: string
    - `name_ko`: string
    - `name_en`: string
    - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
    - `level`: integer
    - `geo_mode`: `city` | `metro` | `country`
  - `description`: string
  - `region`: object (The region of a regional entity; NULL for the national index (widened from null in 2.1.0))
    - `id`: string
    - `slug`: string
    - `level`: `sido` | `sigungu` | `district`
    - `parent_id`: string
    - `name_ko`: string
    - `name_en`: string
    - `name_ja`: string (The Japanese name (2.13.0); NULL when the region has none)
  - `parent`: object (The national entity a regional one belongs to, when known (widened from null in 2.1.0))
    - `id`: string
    - `slug`: string
    - `name`: string
  - `score_summary`: object
    - `inclusion_rate_4w`: number
    - `trials_4w`: integer
    - `mentions_4w`: integer
    - `questions`: integer
  - `site`: object (The entity's own website and what is known about it (2.12.0); NULL when no website is stored. Not part of the index)
    - `host`: string (The stored website: a host, lowercase, without www.)
    - `cited_answers`: integer (Answers of the entity's latest four-week window that cited the site itself)
    - `reading`: object (NULL until the site is read)
    - `links`: object (NULL when the domain is not counted: not in the web graph yet, or an address under a shared platform)
    - `cited_pages`: object (NULL until the pages cited in a week were read, or when none links to the site)
- `questions`: array of object
  - `slug`: string
  - `text`: string
  - `status`: `active` | `retired`
  - `from_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `to_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `inclusion_rate_4w`: number
  - `mean_rank`: number
  - `models`: array of object
    - `model_id`: string
    - `trials`: integer
    - `mentions`: integer
    - `mean_rank`: number
    - `cited`: integer (Trials in which the entity's own site was cited. NULL until citations are linked to entities.)
- `peers`: array of object
  - `id`: string
  - `slug`: string
  - `name`: string
  - `category_key`: string
  - `rank`: integer
  - `inclusion_rate_4w`: number

Statuses: 200, 301, 304, 400, 401, 403, 404, 410, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/entities/0dcec988-af33-4d25-aca3-f1f2023c14c5?language=ko"
```

#### `GET /entities/{id}/history`

Category rank per kept edition (a week for the Korean index, a month for the North American and Japanese ones), best current rank first

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `id` | path | yes | Entity id or slug |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `weeks` | query | no | Kept editions, 1 to 104, default 26 |
| `categories` | query | no | 1 to 30, default 8 |

Response `EntityHistoryResponse`:

- `meta`: object
- `entity`: object
  - `id`: string
  - `slug`: string
  - `name`: string
- `categories`: array of object (Best current rank first)
  - `category`: object
    - `key`: string
    - `name_ko`: string
    - `name_en`: string
    - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
    - `level`: integer
    - `geo_mode`: `city` | `metro` | `country`
  - `points`: array of object
    - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
    - `methodology_version`: string
    - `rank`: integer
    - `total`: integer

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/entities/0dcec988-af33-4d25-aca3-f1f2023c14c5/history?language=ko"
```

#### `GET /entities/{id}/graph`

Entities named alongside this one and the sources those answers cite, over the last four weeks

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `id` | path | yes | Entity id or slug |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `scope` | query | no | national (default) or regional |
| `limit` | query | no | 1 to 100, default 30 |

Response `EntityGraphResponse`:

- `meta`: object
- `entity`: object
  - `id`: string
  - `slug`: string
  - `name`: string
- `scope`: `national` | `regional`
- `window`: object
  - `to_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `weeks`: `4`
- `co_mentions`: array of object (Entities named in the same answers, most often first)
  - `id`: string
  - `slug`: string
  - `name`: string
  - `answers`: integer
  - `questions`: integer
  - `surfaces`: integer
- `sources`: array of object (Domains cited by answers naming the entity)
  - `domain`: string
  - `type`: string
  - `answers`: integer
  - `questions`: integer
  - `surfaces`: integer

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/entities/0dcec988-af33-4d25-aca3-f1f2023c14c5/graph?language=ko"
```

#### `GET /entities/{id}/overview`

One call for an onboarding screen: detail, category ranks, top questions, co-mentions, sources, regions, 4-week trend, run status. Parts that fail are named in `partial`.

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `id` | path | yes | Entity id or slug |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `region_id` | query | no | The id or the slug of a region from /regions (the slug since 2.13.0). Scopes the call to that region of the regional index; omit for the national index. An unknown one answers 400 UNKNOWN_REGION. |

Response `EntityOverviewResponse`:

- `meta`: object
- `entity`: object
  - `id`: string
  - `slug`: string
  - `name`: string
  - `type`: string
  - `aliases`: array of string
  - `website`: string
  - `region_id`: string
  - `parent_entity_id`: string
  - `categories`: array of object
    - `key`: string
    - `name_ko`: string
    - `name_en`: string
    - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
    - `level`: integer
    - `geo_mode`: `city` | `metro` | `country`
  - `description`: string
  - `region`: object (The region of a regional entity; NULL for the national index (widened from null in 2.1.0))
    - `id`: string
    - `slug`: string
    - `level`: `sido` | `sigungu` | `district`
    - `parent_id`: string
    - `name_ko`: string
    - `name_en`: string
    - `name_ja`: string (The Japanese name (2.13.0); NULL when the region has none)
  - `parent`: object (The national entity a regional one belongs to, when known (widened from null in 2.1.0))
    - `id`: string
    - `slug`: string
    - `name`: string
  - `score_summary`: object
    - `inclusion_rate_4w`: number
    - `trials_4w`: integer
    - `mentions_4w`: integer
    - `questions`: integer
  - `site`: object (The entity's own website and what is known about it (2.12.0); NULL when no website is stored. Not part of the index)
    - `host`: string (The stored website: a host, lowercase, without www.)
    - `cited_answers`: integer (Answers of the entity's latest four-week window that cited the site itself)
    - `reading`: object (NULL until the site is read)
    - `links`: object (NULL when the domain is not counted: not in the web graph yet, or an address under a shared platform)
    - `cited_pages`: object (NULL until the pages cited in a week were read, or when none links to the site)
- `categories`: array of object (Ranked categories; mentions_4w and questions tell a steady place from one answer naming the entity once)
  - `key`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
  - `level`: integer
  - `geo_mode`: `city` | `metro` | `country`
  - `rank`: integer
  - `total`: integer
  - `score`: number
  - `mentions_4w`: integer (Times the entity was named in the national questions of this category and those below it, over the window the rank is computed from: four weeks for the weekly Korean index, the edition's run for a monthly one)
  - `questions`: integer (National questions of this category and those below it that scored the entity)
- `questions`: array of object (Top ten by 4-week inclusion)
  - `slug`: string
  - `text`: string
  - `status`: `active` | `retired`
  - `from_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `to_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `inclusion_rate_4w`: number
  - `mean_rank`: number
  - `models`: array of object
    - `model_id`: string
    - `trials`: integer
    - `mentions`: integer
    - `mean_rank`: number
    - `cited`: integer (Trials in which the entity's own site was cited. NULL until citations are linked to entities.)
- `co_mentions`: array of object
  - `id`: string
  - `slug`: string
  - `name`: string
  - `answers`: integer
  - `questions`: integer
  - `surfaces`: integer
- `sources`: array of object
  - `domain`: string
  - `type`: string
  - `answers`: integer
  - `questions`: integer
  - `surfaces`: integer
- `regions`: array of object
  - `region_id`: string
  - `region_slug`: string
  - `category_key`: string
  - `question_id`: string
  - `rank`: integer
  - `score`: number
  - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
- `trend`: array of object (Last four kept editions in up to three categories)
  - `category`: object
    - `key`: string
    - `name_ko`: string
    - `name_en`: string
    - `name_ja`: string (The Japanese name (2.13.0); NULL when the category has none)
    - `level`: integer
    - `geo_mode`: `city` | `metro` | `country`
  - `points`: array of object
    - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
    - `methodology_version`: string
    - `rank`: integer
    - `total`: integer
- `runs`: array of object
  - `id`: string
  - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `scope`: `national` | `regional`
  - `language`: `ko` | `en` | `ja` (NULL for runs that covered every language (all runs before v4.0))
  - `trigger_type`: string
  - `status`: `running` | `completed` | `failed`
  - `questions_total`: integer
  - `questions_completed`: integer
  - `started_at`: string
  - `completed_at`: string
  - `routes`: object
    - `batch`: integer
    - `direct`: integer
    - `openrouter`: integer
- `partial`: array of string (Parts that could not be read this time; they are empty, not absent)

Statuses: 200, 301, 304, 400, 401, 403, 404, 410, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/entities/0dcec988-af33-4d25-aca3-f1f2023c14c5/overview?language=ko"
```

### Questions

#### `GET /questions/{slug}/results`

One question: raw answers per model, entities, citations, 4-week cells. A regional slug carries its region; region_id, when given, must match.

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `slug` | path | yes | Question slug |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `region_id` | query | no | The id or the slug of a region from /regions (the slug since 2.13.0). Scopes the call to that region of the regional index; omit for the national index. An unknown one answers 400 UNKNOWN_REGION. |
| `week` | query | no | Week start (Sunday, YYYY-MM-DD). Default: latest completed week. |

Response `QuestionResultsResponse`:

- `question`: object
  - `id`: string
  - `slug`: string
  - `text`: string
  - `status`: `active` | `retired`
  - `replaced_by`: string
  - `region_id`: string
  - `intent`: string
  - `topic`: string
  - `categories`: array of string
- `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
- `methodology_version`: string
- `models`: array of object
  - `model_id`: string
  - `name`: string
  - `provider`: string
  - `weight`: number
  - `web_search`: boolean
  - `collection`: `api` | `serp`
- `responses`: array of object
  - `model_id`: string
  - `measured_at`: string
  - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `route`: `direct` | `openrouter` | `batch`
  - `search_location`: `null`
  - `response_text`: string
  - `entities`: array of object
    - `id`: string
    - `slug`: string
    - `name`: string
    - `rank`: integer
    - `role`: `answer`
  - `citations`: array of object
    - `url`: string
    - `domain`: string
    - `title`: string
    - `type`: string (Source type. NULL until classification ships (REVAMP 6.3).)
  - `status`: `ok` | `empty` | `failed`
- `cells_4w`: object
  - `from_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `to_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `cells`: array of object
    - `model_id`: string
    - `trials`: integer
    - `mentions`: integer
    - `mean_rank`: number
    - `cited`: integer (Trials in which the entity's own site was cited. NULL until citations are linked to entities.)
    - `entity_id`: string
- `entities`: array of object
  - `id`: string
  - `slug`: string
  - `name`: string
- `meta`: object

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/questions/dental-network-brands-affordable/results?language=ko"
```

#### `GET /questions/{slug}/history`

Weekly history of a question for one entity or its top 10

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `slug` | path | yes | Question slug |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `region_id` | query | no | The id or the slug of a region from /regions (the slug since 2.13.0). Scopes the call to that region of the regional index; omit for the national index. An unknown one answers 400 UNKNOWN_REGION. |
| `entity` | query | no | Entity id or slug |
| `weeks` | query | no | 1 to 104, default 26 |

Response `QuestionHistoryResponse`:

- `meta`: object
- `question`: object
  - `slug`: string
  - `status`: `active` | `retired`
- `entities`: array of object
  - `id`: string
  - `slug`: string
  - `name`: string
- `points`: array of object
  - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `entity_id`: string
  - `model_id`: string (NULL when the point is the cross-model rank (runs before per-model cells were stored))
  - `mentioned`: boolean
  - `rank`: integer

Statuses: 200, 304, 400, 401, 403, 404, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/questions/dental-network-brands-affordable/history?language=ko"
```

#### `GET /questions/results`

Latest results for up to 50 questions

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `slugs` | query | yes | Comma-separated question slugs, at most 50 |
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `region_id` | query | no | The id or the slug of a region from /regions (the slug since 2.13.0). Scopes the call to that region of the regional index; omit for the national index. An unknown one answers 400 UNKNOWN_REGION. |
| `updated_since` | query | no | ISO 8601 time. Questions not measured after it are listed in `unchanged`. |

Response `BulkResultsResponse`:

- `meta`: object
- `results`: array of object
  - `question`: object
    - `id`: string
    - `slug`: string
    - `text`: string
    - `status`: `active` | `retired`
    - `replaced_by`: string
    - `region_id`: string
    - `intent`: string
    - `topic`: string
    - `categories`: array of string
  - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `methodology_version`: string
  - `models`: array of object
    - `model_id`: string
    - `name`: string
    - `provider`: string
    - `weight`: number
    - `web_search`: boolean
    - `collection`: `api` | `serp`
  - `responses`: array of object
    - `model_id`: string
    - `measured_at`: string
    - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
    - `route`: `direct` | `openrouter` | `batch`
    - `search_location`: `null`
    - `response_text`: string
    - `entities`: array of object
    - `citations`: array of object
    - `status`: `ok` | `empty` | `failed`
  - `cells_4w`: object
    - `from_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
    - `to_week`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
    - `cells`: array of object
  - `entities`: array of object
    - `id`: string
    - `slug`: string
    - `name`: string
- `missing`: array of string
- `unchanged`: array of string (Slugs skipped because nothing was measured after updated_since)

Statuses: 200, 304, 400, 401, 403, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/questions/results?slugs=dental-network-brands-affordable,health-dental-best-implant-3&language=ko"
```

### Index

#### `GET /sources`

Sources across the whole index in one week, the figures of the public sources page: per surface the cells asked, answers and citing answers, every source type with the answers citing it per surface, and the most cited domains per surface (2.6.0)

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `week` | query | no | Week start (Sunday, YYYY-MM-DD). Default: the latest week with per-surface counts; a week without them falls back to it. |
| `scope` | query | no | all (default, national and regional questions added up, as the public page shows them), national or regional |
| `limit` | query | no | Domains, 1 to 100, default 50 |

Response `SourcesResponse`:

- `meta`: object
- `scope`: `national` | `regional` | `all`
- `week_start`: string (The week shown; NULL before the first week with per-surface counts)
- `weeks`: array of string (Weeks available, newest first)
- `surfaces`: array of object (Per surface of the panel, by weight as in /models, then any other surface measured that week)
  - `model_id`: string
  - `asked`: integer (Cells measured: every question asked on this surface, including those where the surface showed no AI answer or the call failed (the denominator of the public sources page))
  - `answers`: integer (Cells with an AI answer)
  - `cited_answers`: integer (Answers citing at least one source)
- `types`: array of object (Every domain of the week folded by type: all nine types, each with every surface)
  - `type`: `portal` | `social` | `community` | `directory` | `shopping` | `media` | `reference` | `public` | `other`
  - `by_model`: array of object (One entry per surface, zeros included. responses counts an answer once however many sites of the type it cites, so it can be less than the sum of the type's domains)
    - `model_id`: string
    - `responses`: integer (Distinct answers of this surface that cited it in the week)
    - `questions`: integer (Questions those answers belong to)
    - `answers`: integer (Answers this surface gave in the week (an AI answer was there): the denominator of the share)
- `domains`: array of object (Most cited first, `limit` of them)
  - `domain`: string
  - `type`: `portal` | `social` | `community` | `directory` | `shopping` | `media` | `reference` | `public` | `other`
  - `responses`: integer (Distinct answers that cited this domain)
  - `questions`: integer
  - `by_model`: array of object (One entry per surface, in `surfaces` order, zeros included)
    - `model_id`: string
    - `responses`: integer (Distinct answers of this surface that cited it in the week)
    - `questions`: integer (Questions those answers belong to)
    - `answers`: integer (Answers this surface gave in the week (an AI answer was there): the denominator of the share)

Statuses: 200, 304, 400, 401, 403, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/sources?language=ko"
```

#### `GET /models`

The panel in effect for an index: each surface's weight (0 to 1) and since when it has held it, then the surfaces that left

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `scope` | query | no | national (default) or regional |

Response `ModelsResponse`:

- `meta`: object
- `models`: array of object
  - `model_id`: string
  - `name`: string
  - `provider`: string
  - `weight`: number
  - `effective_from`: string
  - `web_search`: boolean
  - `collection`: `api` | `serp`
- `retired`: array of object
  - `model_id`: string
  - `name`: string
  - `provider`: string
  - `retired_at`: string

Statuses: 200, 304, 400, 401, 403, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/models?language=ko"
```

#### `GET /methodology`

Current and next methodology version

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `language` | query | no | ko, en or ja. Default ko |

Response `MethodologyResponse`:

- `meta`: object
- `current`: object
  - `version`: string
  - `effective_from`: string
- `next`: object
  - `version`: string
  - `effective_from`: string
  - `announced`: string
- `changelog`: array of object
  - `version`: string
  - `date`: string
  - `summary`: string
- `question_rank_formula`: string
- `publish_gate`: string
- `url`: string

Statuses: 200, 304, 400, 401, 403, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/methodology?language=ko"
```

#### `GET /regions`

Regions and the (leaf, region) pairs measured in each whose question can be read, with the publish gate of each pair (published: the public site shows the pair)

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |

Response `RegionsResponse`:

- `meta`: object
- `regions`: array of object
  - `id`: string
  - `slug`: string
  - `level`: `sido` | `sigungu` | `district`
  - `parent_id`: string
  - `name_ko`: string
  - `name_en`: string
  - `name_ja`: string (The Japanese name (2.13.0); NULL when the region has none)
  - `aliases`: array of string
  - `leaves`: array of object
    - `key`: string
    - `published`: boolean
    - `weeks_measured`: integer

Statuses: 200, 304, 400, 401, 403, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/regions?language=ko"
```

#### `GET /runs`

Run status per week

| Parameter | In | Required | Meaning |
|---|---|---|---|
| `language` | query | yes | ko (Korean index), en (North American index) or ja (Japanese index). Entities and questions are separate per language. |
| `scope` | query | no | national (default) or regional |
| `weeks` | query | no | 1 to 26, default 4 |

Response `RunsResponse`:

- `meta`: object
- `runs`: array of object
  - `id`: string
  - `week_start`: string (Sunday (KST) that starts a GenRank.com week, YYYY-MM-DD)
  - `scope`: `national` | `regional`
  - `language`: `ko` | `en` | `ja` (NULL for runs that covered every language (all runs before v4.0))
  - `trigger_type`: string
  - `status`: `running` | `completed` | `failed`
  - `questions_total`: integer
  - `questions_completed`: integer
  - `started_at`: string
  - `completed_at`: string
  - `routes`: object
    - `batch`: integer
    - `direct`: integer
    - `openrouter`: integer

Statuses: 200, 304, 400, 401, 403, 429, 503.

```bash
curl -H "Authorization: Bearer $GENRANK_API_KEY" "https://www.genrank.com/api/v2/runs?language=ko"
```

## Authentication

Every route needs `Authorization: Bearer grk_…`. Any account that signs in with Google issues a key at https://www.genrank.com/api-key, at no charge and without applying (the Korean-language page confirms a mobile number by text message first). It reads every route in this document. It allows 10 requests a minute, 100 a day and 1,000 a month, and there is one per account: issuing a new one stops the one before within a minute, and the counts of the day and the month carry over to the new key. The rules of use are on that page and in the Terms of Service, section 3.

No key is sold and no call is charged for. A key is shown once and only its hash is stored. A stopped key answers 401 within 60 seconds on every server.

GenRank.com also runs routes that compute from text a caller sends. They are not part of a key issued on the site, which gets 403 `FORBIDDEN` there, uncounted toward its day.

Call the API from a server. There are no CORS headers, so a browser cannot call it directly, and a key placed in a page would be public.

## Limits and quotas

A key has a per-minute limit, a daily quota and a monthly quota (the KST calendar day and month). A key issued on the site: 10 a minute, 100 a day, 1,000 a month. A key whose account entered the development track of the GenRank.com online hackathon allows 30 a minute, 1,000 a day and 10,000 a month through 19 January 2027 (KST), the day of the results; on Sundays (KST), the day of the weekly measurement, its minute and day are the usual ones and its month stays raised. The headers below report the limits in force. Every response carries:

| Header | Meaning |
|---|---|
| `X-RateLimit-Limit` | Requests allowed per minute for this key |
| `X-RateLimit-Remaining` | Requests left in the current minute |
| `X-RateLimit-Reset` | Unix time (seconds) when the minute window rolls over |
| `X-Quota-Limit`, `X-Quota-Remaining` | Daily quota and what is left of it today (left out when the count could not be read) |
| `X-Quota-Month-Limit`, `X-Quota-Month-Remaining` | Monthly quota and what is left of it this month, when the key has one |
| `Retry-After` | On 429 and 503: seconds to wait |
| `X-GenRank-Stale` | Only on a read the index did not answer in time: the answer is the one computed earlier for the same request, and this is the moment it was computed (ISO 8601, UTC). See Caching and freshness |

The counters are shared across servers. A burst above the limit returns 429 `RATE_LIMITED` with `Retry-After` counting to the end of the minute; an exhausted quota returns 429 `QUOTA_EXCEEDED` with `Retry-After` counting down to midnight KST, or to the 1st of the next month when the month is used up. When the day or the month is used up, that is the answer even if the minute is over too. Requests refused with 429 count towards the minute, so a client that retries at once stays refused: wait the seconds in `Retry-After`. A request refused for the minute does not use up the day or the month, and requests refused for the daily quota do not use up the month.

The body of a 429 says in words how long to wait and what to do, and carries the same facts as fields, for a client that reads only the body:

```json
{
  "error": "Too many requests this minute: this key allows 10 a minute. Wait 23 seconds before the next request (Retry-After). ...",
  "code": "RATE_LIMITED",
  "retry_after_seconds": 23,
  "retry_at": "2026-12-21T03:12:00.000Z",
  "limits": { "per_minute": 10, "per_day": 100, "per_month": 1000 },
  "remaining": { "day": 58, "month": 942 },
  "docs": "https://www.genrank.com/api/v2/docs.md#limits-and-quotas"
}
```

`remaining` is null where the count could not be read or the key has no such quota.

`GET /questions/results` counts each question it returns toward the day and the month: 50 questions in one request count 50, as reading them one at a time would. The per-minute limit counts requests. A request that needs more than is left of the day or the month is refused whole with 429 `QUOTA_EXCEEDED` and does not count; its message says how many are left, so ask for that many or fewer. A key issued on the site therefore reads up to 100 questions a day, or 100 category rankings, or any mix.

## Caching and freshness

Responses are `Cache-Control: private, max-age=60` with `Vary: Authorization` and a strong `ETag`. Send `If-None-Match` with the last ETag to receive 304 when nothing changed; the ETag ignores `meta.generated_at`, so it is stable between runs.

The server caches each answer for 5 minutes (`/runs`: 60 seconds) and drops its cache when a run completes. To follow the index: poll `/runs?language=ko` and refetch what you show when a week flips to `completed`. The Korean index is measured weekly (national and regional runs), the North American and Japanese indexes monthly.

When the index does not answer a read in time, the server sends the last answer it computed for the same request (same route, parameters and language) instead of 503, with `X-GenRank-Stale` set to the moment that answer was computed; `meta.generated_at` in the body is the same moment. The body is unchanged, so its ETag is the one it had. A kept answer older than 30 days is not sent, and 503 `UNAVAILABLE` remains when there is none. A stale `/runs` answer may show a week as `running` that has since completed: read it again after `Retry-After` or a minute before acting on it.

## Errors

The body is always `{ "error": "<message>", "code": "<CODE>" }`.

| Status | Code | Meaning |
|---|---|---|
| 400 | `VALIDATION_ERROR` | A parameter is missing or malformed; the message says which |
| 400 | `UNKNOWN_REGION` | region_id is well formed but is not the id or slug of an active region (see /regions) |
| 401 | `UNAUTHORIZED` | No key, a header that carries no key, an unknown key, or a stopped, replaced or expired key; the message says which |
| 403 | `FORBIDDEN` | The key may not call this route |
| 404 | `NOT_FOUND` | No such entity, question or category in this language; the message says where the right id, slug or key comes from |
| 404 | `WEEK_NOT_MEASURED` | Nothing was measured for that week; omit week for the latest |
| 410 | `GONE` | The entity was removed from the index |
| 429 | `RATE_LIMITED` | Over the per-minute limit; wait Retry-After seconds, since a retry sooner is refused and counts toward the minute |
| 429 | `QUOTA_EXCEEDED` | Over the daily or the monthly quota; Retry-After counts to midnight KST, or to the 1st of the next month when the month is used up |
| 500 | `INTERNAL_ERROR` | A bug on our side; the request was fine |
| 503 | `UNAVAILABLE` | The index or the key store did not answer in time; retry after Retry-After. A read answered before gets that answer instead, with X-GenRank-Stale |

A 301 on an entity route means the entity was merged: the body carries `redirected_to: { id, slug }` and `Location` points at the keeper. Store the new id.

## Conventions

- **One language per index.** `language` is required on every data route (`/methodology` defaults to `ko`): `ko` is the Korean index, `en` the North American one, `ja` the Japanese one (2.13.0). Entities, questions and rankings never mix across languages. Categories are shared: the same `key` names a category in every index, with `name_ko`, `name_en` and `name_ja`.
- **Weeks.** A GenRank.com week starts Sunday 00:00 KST. `week` parameters and `week_start` fields are that Sunday as `YYYY-MM-DD`.
- **Methodology version.** Every ranking row and every `meta` carries `methodology_version`. Rows of different major versions (3.x and 4.x) are not comparable; minor versions are. History responses give the version per week so a chart can break the line where the major version changes.
- **Scores and ranks.** `rank` is the integer position. `score` is the unbounded weighted sum behind it; compare it within one category and one week only. The API publishes counts (answers, mentions, trials), never derived shares.
- **Identifiers.** Entities and questions have a stable `slug` and an `id`; categories have a `key`. `model_id` is the provider's model identifier (for example `openai/gpt-5.6-luna`), listed by `/models`. Merged entity ids answer 301, removed ones 410; a retired question keeps answering with `status: retired` and `replaced_by`.
- **Regional index.** Every index has one. `/regions` lists regions and the (leaf, region) pairs measured in each, with their publish gate (`published`: the public site shows the pair). Every pair listed has a question that can be read at `{leaf}--{region}`; a pair whose first measurement gave no scores yet is left out until it does. Regional questions have their own slugs (`{leaf}--{region}`) and regional entities their own ids with `region_id` and, when known, `parent_entity_id` (the national brand). Pass `region_id` (the region's id or its slug) to scope a question or entity route to that region; category rankings, history, graph and matrix are national and refuse it. `level` keeps the names of the Korean index in every index: a North American metro area reads `sido` and a city inside one `sigungu`; a Japanese city reads `sigungu` and a district inside one `district`. `parent_id` says what a region sits in.
- **Editions.** The Korean index makes an edition every week, the North American and Japanese ones every month. A monthly edition is kept under the week its run belongs to (`week_start`), from the edition of 1 December 2026 (2026-11-29); its run finishes a day or two after that Sunday. Category rankings and history read kept editions.
- **Windows.** `cells_4w` and the matrix cover what a question's scores are computed from: the last four weeks for the weekly Korean index, the latest run for a monthly one (2.9.5). The graph and co-mentions cover the last four weeks. `window` in the response says which.
- **Sources per surface.** `/categories/{key}/citations` and `/sources` give counts per surface: `answers` (the surface's answers that week) beside the answers citing each domain and each source type, so a share is `responses / answers`. A type counts an answer once however many of its sites the answer cites. `asked` also counts the cells where the surface showed no AI answer or the call failed; the public sources page divides by it. `/sources` adds national and regional questions together unless `scope` says otherwise.
- **Pagination.** List routes take `limit` and `offset` and return `total`. Bounds are in the parameter table of each route.

## Licence and attribution

GenRank.com Data (published rankings, scores and API responses) is free for lookup, research, journalism, education, business analysis and use in your own products, services and client reports, under the Terms of Service, section 3 (https://www.genrank.com/terms#data-license): name GenRank.com as the source; do not present altered, re-weighted, partial or out-of-date data as GenRank.com's findings, and do not imply that GenRank.com endorses a brand; offering all or a substantial part of the index again as a database, site or data product, or reselling the data as it is, needs a written licence. A key is for the account that holds it: sharing it, or making accounts to get past the limits, is not permitted, and a key used against these terms is stopped. Attribution line: "Source: GenRank.com".

## Request records

Every request made with a key is recorded: the path and the query parameters, with the key, the time and a daily-salted hash of the address. GenRank.com uses the records to run and improve the API and to find categories and questions the index does not cover; they never enter a score or a ranking, are not passed to anyone, and are deleted after 12 months (https://www.genrank.com/governance#operator, https://www.genrank.com/privacy). A key issued on the site has no route that takes a body, so a body it posts is refused unread and only its size is recorded. Requests refused for going over the key's limit are recorded up to a cap.

## Changelog

- **2026-12-22, 2.13.1.** No route or field changed; three reads no longer time out. GET /categories/{key}/questions answered 503 UNAVAILABLE for the largest categories (a top-level category, or `limit=200` on a wide one) when the answer was not in the cache yet; the largest list now answers in well under a second, with the same content. GET /categories/{key}/history answered 503 for the largest categories with a long window (`weeks=104&top=50`); it reads a sixth of what it did, for the same rows. `q` on GET /entities/search and GET /categories: text sent in another encoding than UTF-8 (a console that sends CP949, for one) arrived as replacement characters, found nothing and took up to eight seconds; it now answers 400 VALIDATION_ERROR saying to percent-encode the text as UTF-8, and a `q` of symbols only is matched as a prefix. Searching the North American and Japanese indexes by name answers faster when the spelling finds nothing: the match by meaning exists for the Korean index only and is no longer attempted for the others.
- **2026-12-22, 2.13.0.** The Japanese index is read with `language=ja` on every route of this document: categories, rankings and history (monthly editions, kept from the edition of 1 December 2026), entities, questions and their answers, sources, /models, /regions and /runs. Categories and regions carry `name_ja` beside `name_ko` and `name_en`, and /categories?q= also finds a category by its Japanese name. /models?scope=regional answers for the North American and Japanese indexes too (it answered 400 for them). `region_id` takes a region's slug as well as its id (`seoul-seocho`, as /regions lists it); responses still give the id. GET /categories/{key}/questions now checks that the region exists and answers 400 `UNKNOWN_REGION` when it does not, as the other routes do. Errors say more: a 401 says why the key was refused (no key, a header without a key, an unknown key, a stopped or replaced key, an expired key), a 404 says where the right id, slug or key comes from, and a request without `language` is told the parameter and its values. Codes and statuses are unchanged. The examples of this document name things that exist in the index, so each can be run as it is, and the limits of a key entered in the hackathon are listed under Limits and quotas. No field was removed and no value of an existing field changed.
- **2026-12-21, 2.12.1.** No route or field changed. An address under one of Japan's second-level suffixes (ac.jp, ad.jp, ed.jp, go.jp, gr.jp, lg.jp, ne.jp, or.jp), or under a few more of the United Kingdom, Australia and New Zealand, is now one site of its own, as one under co.jp or co.kr already was: until now every university under ac.jp was the single site ac.jp. `GET /entities/search?domain=` compares entity names with the right part of such an address (example for www.example.ac.jp, not ac). More entities have a stored `website` and `entity.site`: a brand is also looked up by the Wikipedia article its name leads to and by its other names, and a site found that way is stored only when it names itself as the brand.
- **2026-12-21, 2.12.0.** GET /entities/{id} and GET /entities/{id}/overview carry `entity.site`: the entity's own website as its page on GenRank.com shows it, or null when no website is stored. `reading` is what GenRankBot read there about once a month: whether robots.txt was found, what it lets each search and AI crawler read (`crawlers`, keyed by the crawler's token in lowercase: open, closed or partial), and whether the site has a sitemap and an llms.txt. `links` is who links to the site's registered domain in the Common Crawl web graph: the number of linking domains, the domain's place among all domains of that release, the best-connected linking domains, and those that answers of the entity's edition also cited. It is a sample of the web, so the numbers are lower than those of commercial link indexes, and it is null for a domain that is not in the graph or sits under a shared platform. `cited_pages` is the pages cited by a week's answers that link to the site. `cited_answers` is how many answers of the entity's latest window cited the site itself. More entities now have a stored `website`: about 6,000 brands across the three editions, matched from the sites answers cited and each site's own home page. None of this enters scores or ranks. No other route changed.
- **2026-12-20, 2.11.2.** No route changed. A 429 now says in words how long to wait and what to do: refused for the minute, wait the seconds given and send requests further apart; the day or the month used up, stop until midnight KST or the 1st. Its body carries the same facts as fields: `retry_after_seconds`, `retry_at`, `limits`, `remaining` and `docs`. A request refused for the minute, and a request to GET /questions/results that asks for more than is left, no longer use up one of the day's or the month's requests; both still count toward the minute. When the day or the month is used up, a request that is also over the minute is answered 429 `QUOTA_EXCEEDED` with `Retry-After` to midnight KST, or to the 1st, instead of `RATE_LIMITED`. A key whose account entered the development track of the GenRank.com online hackathon now allows 30 requests a minute (was 20), 1,000 a day and 10,000 a month through 19 January 2027 (KST), the day of the results (was 31 January). On Sundays (KST) its minute and day are the usual ones and its month stays raised: until now a Sunday refused, until the 1st, a key that had used more than the usual month. Fields already in responses are unchanged.
- **2026-12-16, 2.11.1.** No route changed. On the Korean-language site an account now confirms a mobile number by text message once before a key is issued or replaced; keys already issued keep working, and the English and Japanese pages ask for no number. A key whose account entered the development track of the GenRank.com online hackathon allows 20 requests a minute, 1,000 a day and 10,000 a month through 31 January 2027 (KST), except on Sundays (KST), when it has the usual limits. Those keys share a ceiling of 300 requests a minute: in a minute above it each is held to its usual 10. The `X-RateLimit-*` and `X-Quota-*` headers report the limits in force.
- **2026-12-15, 2.11.0.** Data read with a key may be used in your own products, services and client reports, with GenRank.com named as the source (Terms of Service, section 3). What still needs a written licence is offering the index itself again as a database, site or data product. A key issued on the site now also has a monthly quota: 1,000 a KST calendar month, beside 10 a minute and 100 a day. Responses to such a key carry `X-Quota-Month-Limit` and `X-Quota-Month-Remaining`; when the month is used up the answer is 429 QUOTA_EXCEEDED with `Retry-After` counting to the 1st. A key with no monthly quota gets neither header and is not affected. The site issues a key only to an account that signs in with Google; keys already issued keep working. No response body changed.
- **2026-12-15, 2.10.2.** The documents of the site have one address each, without an edition: /methodology, /governance, /terms, /privacy, /data, /data/api, /contact. A translation is named with `hl` (/methodology?hl=ko). The addresses under an edition (/en-us/terms, /ko-kr/methodology) redirect for good. This reference is written in English only, at /data/api. `url` of `GET /methodology` is the new address (/methodology, or /methodology?hl=ko for `language=ko`). The API has one address too: a GET under an edition (/ko-kr/api/v2/...) redirects to /api/v2/.... No route or response shape changed.
- **2026-12-15, 2.10.1.** This document is the reference of the read API: it covers the routes a key issued on the site can call. Attribution is the name alone, "Source: GenRank.com": the Terms of Service, section 3, no longer ask for an edition date or a methodology version beside it. No route or response shape changed.
- **2026-12-14, 2.10.0.** Any signed-in account can issue its own key on the site, at no charge and without applying: it reads the index at 10 requests a minute and 100 a day, one key per account. For a key with a daily quota, GET /questions/results counts each question it returns toward the day, as reading them one at a time would; a request that needs more than is left answers 429 QUOTA_EXCEEDED and counts once. No response shape changed.
- **2026-12-06, 2.9.6.** Methodology 7.1 (entity resolution, every index; Korean from the weekly run of 13 December 2026, North American and Japanese from the monthly run of 1 January 2027): a name that differs from an entity's own only in spacing is matched to that entity, and in a regional question a name that starts with the region's place name is also shown to the judge without it, in the same region. Regional and national entities are never matched to each other. /methodology lists 7.1 and its dates; scores carry methodology_version 7.1 from those runs. Duplicates found in the Korean index were merged as corrections: their old ids and slugs redirect to the entity kept, as with every merge. No change to any response shape.
- **2026-12-03, 2.9.5.** The North American and Japanese indexes keep their editions as the Korean one does. From the edition of 1 December 2026 (week_start 2026-11-29) each monthly edition's category rankings are kept for good, so /categories/{key}/rankings, /categories/{key}/history, /entities/{id}/history and the overview's trend answer for en and ja, where they gave an empty ranking before, and /categories/{key} counts their kept editions. A monthly edition is kept under the week its run belongs to; the run finishes a day or two after that Sunday. previous_rank fills in from the next edition when the two are comparable. Separately, the summary of a monthly index counts its latest run only: cells_4w, mentions_4w, the matrices and the per-question numbers of entity routes counted the November and December runs together for every English and Japanese question (the November runs were 21 days before December's) and now count December's, with window.from_week equal to to_week. Korean numbers do not change, and the graph and co-mentions keep their four-week window. No change to any response shape.
- **2026-12-01, 2.9.4.** The three indexes share one methodology version number from 7.0. The changes announced as Korean 4.4 (from the weekly run of 6 December 2026) and Japanese 6.2 (from the monthly run of 1 January 2027) take effect as 7.0, and the North American index enters 7.0 unchanged with its run of 1 January 2027; 4.4 and 6.2 are never stamped on any row. So methodology_version reads 7.0 on Korean weeks from 6 December 2026 and on North American and Japanese months from January 2027; earlier rows keep 4.x, 5.x and 6.x. 7.0 breaks no comparison: if you split series by the major number, treat 4.x, 5.x and 6.x as continuing into 7.x (a later major number will again mean a break). /methodology lists 4.4 and 6.2 in the changelog as replaced and 7.0 under next until it takes effect in each index. No change to any response shape.
- **2026-12-01, 2.9.3.** The Japanese panel changes again: methodology 6.2 from the monthly run of 1 January 2027. Yahoo! JAPAN is no longer measured in the Japanese index, national and regional (a surface is measured only when every question of a run can be asked on it); the five surfaces that remain take new weights by the same formula (national Google AI Overviews 29, ChatGPT 21, Gemini 20, Claude 18, Google AI Mode 12; regional Google AI Overviews 41, Google AI Mode 17, ChatGPT 15, Gemini 14, Claude 13). From that run /models lists five surfaces for the index and Yahoo! JAPAN under retired, the months measured from then on carry no rows for it, and scores are computed from the five. Months measured before keep their rows and their methodology_version. /methodology gives 6.2 under next until it takes effect. No change to any response shape.
- **2026-11-30, 2.9.2.** The panels of two indexes change: methodology 6.1 for Japanese from the monthly run of 1 December 2026, and 4.4 for Korean from the weekly run of 6 December 2026. Microsoft Copilot is no longer measured in the Japanese index, and Google AI Mode and Microsoft Copilot are no longer measured in the Korean index; the six surfaces that remain in each take new weights (a surface is measured when its national weight computes to 5 or more). From those runs /models lists six surfaces for the index and the surfaces that left under retired, the weeks measured from then on carry no rows for them (question results, matrices, sources per surface), and scores are computed from the six. Weeks measured before keep their rows and their methodology_version. /methodology gives the new version under next until it takes effect. The North American panel is unchanged (5.1 from 1 December 2026, as announced). No change to any response shape.
- **2026-11-25, 2.9.1.** GET /regions lists a (leaf, region) pair only when its question can be read at {leaf}--{region}. A pair whose first measurement gave no scores has no published question yet, and its slug answered 404 although the pair was listed; it now appears once a cycle gives scores. published keeps its meaning: the pair passes the publish gate and the public site shows it, and a listed pair can be read whether or not it is published. Cached answers are kept per API version, so the first read after a release is never the previous version's answer: right after 2.9.0 an overview cached before it was served once without the new fields while it refreshed. No change to any response shape.
- **2026-11-24, 2.9.0.** GET /entities/{id}/overview adds mentions_4w and questions to each category: how often the national questions of that category and those below it named the entity over the four weeks its rank is computed from, and how many of those questions did. One answer naming a brand once is enough to be ranked in a category; these numbers tell that from a steady place. /api/v2 now answers with a short index of the API, and /api/v2/openapi.json with the OpenAPI document (as /api/v2/docs).
- **2026-11-15, 2.8.0.** A read no longer fails because the index is slow at that moment. When a GET read times out on the index (it used to answer 503 UNAVAILABLE), the server sends the last answer it computed for the same request (same route, parameters and language) with the new header X-GenRank-Stale: the moment that answer was computed, in ISO 8601 UTC, which is also meta.generated_at in the body. The body is that answer unchanged, so the response shape is the same and the ETag is the one it had. 503 remains when no answer to the same request was computed in the last 30 days. The index changes once a week, so a kept answer is usually the current one; check X-GenRank-Stale before showing a run status from /runs. GET /runs now reads the calls by route of a finished run from the run itself instead of counting them on every request; the figures are the same.
- **2026-11-08, 2.6.0.** Sources per surface. GET /categories/{key}/citations adds answers (per surface: cells asked, answers, answers citing a source), types (all nine source types folded over every domain of the week, not cut by limit, each with every surface) and by_model on each domain (answers and questions per surface, zeros included); type is now one of the nine types. New GET /sources gives the same for the whole index, the figures of the public sources page, with scope all (default), national or regional. A share is responses / answers; a type counts an answer once however many of its sites the answer cites. Weeks kept before 18 October 2026 have no per-surface counts. GET /categories/{key}/matrix takes pin (repeatable, up to 5): those entities are rows whatever their rank, marked pinned, with rank null when not ranked in the category.
- **2026-10-28, 2.3.1.** Cited links are read as the pages they stand for. Google AI Mode writes the links in its answers as google.com/goto redirects, and Google cites English pages through Google Translate; both were counted as google.com. Redirects are now opened before an answer is stored, translated pages count as the page, Google Maps and Shopping pages on google.com count as maps.google.com (directory) and shopping.google.com (shopping), and Google place cards, which list the businesses an answer names, are not counted as citations under any address. The stored answers of the weeks of 18 and 25 October and their source statistics were corrected.
- **2026-10-28, 2.3.0.** /entities/search no longer times out on common names (a query of two characters matches names and aliases that start with it), and a slow meaning lookup is skipped instead of failing the search.
- **2026-10-28, 2.2.0.** /entities/search adds sound matches across Hangul and Latin spellings and meaning matches, and each result carries match { kind, score }; alias matches work again (the alias filter used a column that was never filled), and domain search no longer times out. Every keyed request is now recorded with its parameters for 12 months (see Request records).
- **2026-10-28, 2.1.2.** citations[].type is classified with the current source rules for every week (it was the reading stored at collection time). Review, listing and booking platforms such as place.naver.com are now directory instead of other, and the most specific host wins (play.google.com is directory, not portal). The set of values is unchanged.
- **2026-10-28, 2.1.1.** /models reads the panel each index is scored with: language=ko lists the eight Korean surfaces with their weights (it listed the English panel's weights and 0 for the Korean surfaces); effective_from is when the surface took its current weight; collection is serp for search-page surfaces; scope=regional lists the Korean regional panel; retired lists the surfaces the index stopped measuring.
- **2026-10-28, 2.1.0.** Category endpoints (/categories, /categories/{key}, rankings, history, graph, matrix); entity history, graph and overview; /regions and /runs?scope=regional populated; region_id honoured on question and entity routes, with 400 UNKNOWN_REGION for an unknown id; entity.region and entity.parent widened from null to objects; daily quotas, X-Quota-* headers and 503 UNAVAILABLE. The v1 routes under /api answer 410.
- **2026-10-20, 2.0.0.** First release of the read API v2.

## Contact

hello@genrank.com. Corrections are free and published (https://www.genrank.com/governance#corrections).

API version 2.13.1.
