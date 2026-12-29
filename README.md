# SkillBench

[Explore the dashboard](https://yuxuanjia.github.io/skillbench/) · [Inspect the cases](data/questions.tsv) · [See recorded predictions](data/responses.json)

Does a new router actually pick better skills? Compare two approaches on the same bilingual requests. Select **Regressions** to see why the character model routes a sonnet about moonlight to a lighting designer.

![Case-level comparison of word overlap and TF-IDF](preview.png)

## Findings from the included sample

| Run | Skill selection | Short answers | Method |
| --- | --- | --- | --- |
| Word overlap | 50/56 | — | English words and Chinese bigrams |
| TF-IDF | 49/56 | — | Character n-gram cosine similarity |
| Codex batch | 56/56 | 12/12 | One recorded response set |

The character router fixed two mistakes and introduced three. Inspect the contrast between **moonlight** and **lighting**. A shared character sequence can overpower the absence of a matching task. The small, hand-authored suite cannot establish general model superiority.

**What was measured**. One English and one Chinese request per skill plus six out-of-scope requests test routing. Twelve separate single-step questions test numerical or yes/no answers across six skills. These checks do not run entire workflows, evaluate generated artifacts or measure tool use. Both routers fit the catalog alone. The overlap router accepts any positive match. TF-IDF uses a 0.10 cosine threshold. Both break ties by catalog order.

**Provenance**. The catalog snapshots [25 skill descriptions and usage notes](https://github.com/yuxuanjia/creative-research-skills/tree/85afc7d1c2a5d7920d39b1b19fcedaff670b0457/skills). The cases were written for this project and closely resemble the descriptions. A separate Codex session received the exported challenge in a single batch without the answer column and returned the saved identifier-to-string map. This is an illustrative replay, not a held-out test. A single batch can share context across questions. No token counts, latency or cost are attributed to this replay. The dashboard does not run a model.

## Reproduce locally

Python 3.10+ with no third-party dependencies. Run from the repository root.

```sh
python3 -m unittest discover -s tests -v
python3 bench.py sample
python3 bench.py challenge --out runs/blind.json
python3 bench.py score --model replay --input data/responses.json --out runs/replay.json
```

Open `docs/index.html` offline. Import the scored JSON to compare it with the included runs. The browser recomputes summaries from row-level grades. Use the Python scorer to evaluate answers. A challenge contains the instructions, catalog and shuffled requests. Supply an object mapping every request ID to one string, as in [responses.json](data/responses.json).

### Optional local model

Start a local server that supports unauthenticated Chat Completions at `127.0.0.1:8080/v1/chat/completions`. Substitute its served model name below. The command makes 68 independent requests on the loopback interface. Check your model server's own data policy before running it.

```sh
python3 bench.py local --model local-model --port 8080 --out runs/new.json
python3 bench.py compare --baseline runs/replay.json --input runs/new.json
```

- Each call uses the same catalog, temperature 0, a 64-token output cap and a 45-second connection timeout. An error or missing answer counts as a failure. Unknown response IDs are rejected.
- Labels are compared after trimming and case folding. Numeric answers require exact decimal equality with no units. P95 uses nearest rank. Local timings include failed requests and exclude model setup.
- Optional `--prices INPUT OUTPUT` takes user-supplied USD per million prompt and completion tokens. The dashboard leaves unreported usage and unavailable prices blank. Costs are estimates.
- The comparison requires the same suite digest and pairs by request ID. Refresh descriptions with `python3 catalog.py ../creative-research-skills/skills`. After changing cases or descriptions, recollect responses before publishing another run.

## Layout

[bench.py](bench.py) contains the two retrievers, loopback adapter, grader and comparison CLI. [Tests](tests/test_bench.py) exercise coverage, replay, error handling, accounting and adapter contracts with controlled responses. The [dashboard](docs/) reads precomputed examples, accepts one local run at a time and displays the expected and actual answer per case. It never uploads imported files.
