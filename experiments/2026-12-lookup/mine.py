"""Mine real "where is X" questions answered by a maintainer's code link. GitHub API only (gh CLI); no model calls.

  uv run python experiments/2026-12-lookup/mine.py [--since=YYYY-MM-DD --until=YYYY-MM-DD] [--set=fresh|held] [repo ...]
  (default: REPOS + MORE, 2024-06-01 onward; another date range writes candidates.<since>.jsonl)
Per repo: issue and discussion search for threads whose comments link into the repo's own source
(`"<repo>/blob"`, created from 2024-06-01, so the snapshot is inside our clones' history), keep threads that read
like a lookup question, then keep comments by someone other than the asker, with a maintainer-ish association, that
link to a line of a Python/JS/TS source file. Thread text is untrusted data: stored, never executed.
Output: experiments/2026-11-research/.work/lookup/candidates.jsonl (one row per thread; resumable per repo).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "2026-11-research/.work/lookup"
SINCE, UNTIL = "2024-06-01", "*"
# Large, active Python/JS/TS projects that answer questions on GitHub. Most are already cloned for the research sets.
REPOS = [
    "pydantic/pydantic", "fastapi/fastapi", "huggingface/transformers", "huggingface/diffusers", "huggingface/datasets",
    "huggingface/peft", "huggingface/trl", "huggingface/accelerate", "langchain-ai/langchain", "pandas-dev/pandas",
    "scikit-learn/scikit-learn", "matplotlib/matplotlib", "pytest-dev/pytest", "python/mypy", "pypa/pip",
    "python-poetry/poetry", "encode/httpx", "celery/celery", "scrapy/scrapy", "sphinx-doc/sphinx", "sympy/sympy",
    "astropy/astropy", "pydata/xarray", "mwaskom/seaborn", "streamlit/streamlit", "gradio-app/gradio",
    "apache/airflow", "PrefectHQ/prefect", "mlflow/mlflow", "optuna/optuna", "bokeh/bokeh", "wagtail/wagtail",
    "sqlalchemy/sqlalchemy", "ansible/ansible", "saleor/saleor", "mitmproxy/mitmproxy", "pylint-dev/pylint",
    "Textualize/textual", "Textualize/rich", "aio-libs/aiohttp", "zulip/zulip", "vllm-project/vllm",
    "vitejs/vite", "vuejs/core", "sveltejs/svelte", "sveltejs/kit", "nuxt/nuxt", "withastro/astro",
    "remix-run/react-router", "TanStack/query", "vitest-dev/vitest", "microsoft/playwright", "puppeteer/puppeteer",
    "prettier/prettier", "eslint/eslint", "babel/babel", "nestjs/nest", "honojs/hono", "excalidraw/excalidraw",
    "tldraw/tldraw", "mui/material-ui", "storybookjs/storybook", "facebook/docusaurus", "mrdoob/three.js",
    "mermaid-js/mermaid", "n8n-io/n8n", "payloadcms/payload", "directus/directus", "TryGhost/Ghost",
    "twentyhq/twenty", "tailwindlabs/tailwindcss", "outline/outline", "facebook/react", "typescript-eslint/typescript-eslint",
    "colinhacks/zod", "trpc/trpc", "prisma/prisma", "webpack/webpack", "rollup/rollup", "angular/angular",
]
# Second wave (2026-12-01), added after the first 78 questions were built and before any scoring.
MORE = [
    "encode/starlette", "fastapi/sqlmodel", "pallets/click", "pallets/jinja", "psf/black", "python-attrs/attrs",
    "marshmallow-code/marshmallow", "getsentry/sentry-python", "ray-project/ray", "Lightning-AI/pytorch-lightning",
    "keras-team/keras", "huggingface/huggingface_hub", "openai/openai-python", "BerriAI/litellm",
    "run-llama/llama_index", "deepset-ai/haystack", "microsoft/autogen", "langchain-ai/langgraph", "explosion/spaCy",
    "networkx/networkx", "scipy/scipy", "statsmodels/statsmodels", "plotly/plotly.py", "plotly/dash",
    "ibis-project/ibis", "dbt-labs/dbt-core", "kedro-org/kedro", "litestar-org/litestar", "reflex-dev/reflex",
    "pypa/hatch", "pdm-project/pdm", "home-assistant/core", "django/channels", "celery/kombu", "tortoise/tortoise-orm",
    "vercel/next.js", "vercel/ai", "vercel/swr", "expressjs/express", "fastify/fastify", "typeorm/typeorm",
    "drizzle-team/drizzle-orm", "apollographql/apollo-client", "graphql/graphql-js", "reduxjs/redux-toolkit",
    "pmndrs/zustand", "pmndrs/react-three-fiber", "ant-design/ant-design", "vuetifyjs/vuetify", "solidjs/solid",
    "preactjs/preact", "lit/lit", "jestjs/jest", "cypress-io/cypress", "socketio/socket.io", "axios/axios",
    "statelyai/xstate", "react-hook-form/react-hook-form", "ajv-validator/ajv", "microsoft/TypeScript",
    "supabase/supabase", "strapi/strapi", "medusajs/medusa", "calcom/cal.com", "immich-app/immich",
    "discordjs/discord.js", "pixijs/pixijs", "apache/echarts", "markedjs/marked", "parcel-bundler/parcel",
    "nrwl/nx", "pnpm/pnpm", "yarnpkg/berry", "npm/cli", "shikijs/shiki", "unjs/nitro", "remix-run/remix",
    "gatsbyjs/gatsby", "vuejs/vitepress", "mobxjs/mobx", "date-fns/date-fns", "chartjs/Chart.js",
]
# Fresh confirmation set (2026-12-06, fixed before mining; `--set=fresh`): repos absent from REPOS/MORE and from the
# lookup v1 split, for the one-shot confirmation of later lookup work. Same filters and review rules as v1.
FRESH = [
    "sgl-project/sglang", "volcengine/verl", "OpenRLHF/OpenRLHF", "EleutherAI/lm-evaluation-harness",
    "pytorch/torchtune", "pytorch/ao", "pytorch/vision", "microsoft/DeepSpeed", "NVIDIA/NeMo", "huggingface/lerobot",
    "huggingface/smolagents", "huggingface/text-generation-inference", "huggingface/optimum", "unslothai/unsloth",
    "axolotl-ai-cloud/axolotl", "stanfordnlp/dspy", "pydantic/pydantic-ai", "crewAIInc/crewAI", "chroma-core/chroma",
    "open-webui/open-webui", "langflow-ai/langflow", "dagster-io/dagster", "dask/dask", "numpy/numpy", "jax-ml/jax",
    "ultralytics/ultralytics", "openai/whisper", "comfyanonymous/ComfyUI", "marimo-team/marimo",
    "jupyterlab/jupyterlab", "holoviz/panel", "netbox-community/netbox", "paperless-ngx/paperless-ngx",
    "apache/superset", "frappe/frappe", "Rapptz/discord.py", "python-telegram-bot/python-telegram-bot",
    "aiogram/aiogram", "ManimCommunity/manim", "napari/napari", "scikit-image/scikit-image", "python-pillow/Pillow",
    "geopandas/geopandas", "pymc-devs/pymc", "sktime/sktime", "unit8co/darts", "HypothesisWorks/hypothesis",
    "nedbat/coveragepy", "tox-dev/tox", "pypa/setuptools", "sqlalchemy/alembic", "encode/uvicorn",
    "encode/django-rest-framework", "getmoto/moto", "localstack/localstack", "wandb/wandb", "mkdocs/mkdocs",
    "pyinstaller/pyinstaller", "pyvista/pyvista", "fastapi/typer", "pallets/werkzeug", "psycopg/psycopg",
    "redis/redis-py", "beeware/toga", "kivy/kivy",
    "mozilla/pdf.js", "TanStack/router", "TanStack/table", "vuejs/router", "vuejs/pinia", "vueuse/vueuse",
    "QwikDev/qwik", "electron/electron", "facebook/lexical", "ueberdosis/tiptap", "immerjs/immer", "Effect-TS/effect",
    "mswjs/msw", "nodejs/undici", "Automattic/mongoose", "sequelize/sequelize", "knex/knex", "mikro-orm/mikro-orm",
    "kysely-org/kysely", "taskforcesh/bullmq", "redis/ioredis", "getsentry/sentry-javascript", "backstage/backstage",
    "nocodb/nocodb", "refinedev/refine", "marmelab/react-admin", "mantinedev/mantine", "chakra-ui/chakra-ui",
    "radix-ui/primitives", "floating-ui/floating-ui", "maplibre/maplibre-gl-js", "openlayers/openlayers",
    "Leaflet/Leaflet", "phaserjs/phaser", "BabylonJS/Babylon.js", "playcanvas/engine", "expo/expo",
    "software-mansion/react-native-reanimated", "react-navigation/react-navigation", "ionic-team/ionic-framework",
    "quasarframework/quasar", "element-plus/element-plus", "unocss/unocss", "withastro/starlight", "mdx-js/mdx",
    "11ty/eleventy", "TypeStrong/typedoc", "tj/commander.js", "yargs/yargs", "webdriverio/webdriverio",
    "jsdom/jsdom", "cheeriojs/cheerio", "fabricjs/fabric.js", "konvajs/konva", "plotly/plotly.js", "josdejong/mathjs",
    "moment/luxon", "iamkun/dayjs", "fabian-hiller/valibot", "sinclairzx81/typebox", "pmndrs/jotai", "pmndrs/valtio",
    "reduxjs/redux", "ngrx/platform", "angular/components", "adonisjs/core", "koajs/koa", "feathersjs/feathers",
    "keystonejs/keystone", "sanity-io/sanity", "apollographql/apollo-server", "dotansimha/graphql-code-generator",
    "urql-graphql/urql", "facebook/relay", "firebase/firebase-js-sdk", "aws-amplify/amplify-js",
    "serverless/serverless", "langchain-ai/langchainjs", "openai/openai-node", "mochajs/mocha", "postcss/postcss",
    "stylelint/stylelint", "primefaces/primevue", "denoland/std", "elysiajs/elysia",
]
SOURCE = re.compile(r"\.(?:py|pyi|ts|tsx|mts|cts|js|jsx|mjs|cjs)$")
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR", "CONTRIBUTOR"}
# A lookup question: asks where something is, which code does it, or how a mechanism works.
CUE = re.compile(
    r"\bwhere\b|\bwhich (?:file|function|class|method|module|part|code|line|component)s?\b|"
    r"\bhow (?:does|do|is|are)\b[^?.\n]{0,80}\b(?:work|works|handled|implemented|computed|calculated|determined|"
    r"decided|generated|chosen|resolved|parsed|called|triggered|loaded|registered|stored|applied|used)\b|"
    r"\b(?:implementation of|implemented|responsible for|source code|the code (?:that|which|for|where)|"
    r"logic (?:for|of|behind)|located|locate|defined)\b", re.I)
# Thread-level filter applied before fetching comments: bug reports and feature requests belong to the change task.
QUESTION = re.compile(r"\?\s*$|^\W*(?:question|q:|how|where|which|what|why|is|are|does|do|can|could|should)\b", re.I)
BODY_CUE = re.compile(r"\bwhere (?:is|are|does|do|can i find|in the (?:code|source))\b|"
                      r"\bwhich (?:file|function|class|method|module)\b|\bhow does\b[^.?\n]{0,60}\bwork", re.I)


# Held-out set 3 for program R90 (2026-12-21, fixed before mining; `--set=held`): repos absent from REPOS, MORE,
# FRESH and from every benchmark and clone so far. Same filters and review rules as v1 and the fresh set.
HELD = """
    jupyter/notebook ipython/ipython jupyter/nbconvert ipython/ipykernel voila-dashboards/voila spyder-ide/spyder
    pypa/pipenv pypa/virtualenv pypa/build pypa/twine pypa/pipx pre-commit/pre-commit wntrblm/nox PyCQA/isort
    PyCQA/flake8 falconry/falcon tornadoweb/tornado sanic-org/sanic bottlepy/bottle pallets/quart benoitc/gunicorn
    Delgan/loguru hynek/structlog joke2k/faker FactoryBoy/factory_boy getsentry/responses kevin1024/vcrpy
    pydantic/pydantic-settings boto/boto3 aws/sagemaker-python-sdk docker/docker-py ansible/ansible-lint
    saltstack/salt prompt-toolkit/python-prompt-toolkit jazzband/pip-tools jazzband/django-debug-toolbar
    pennersr/django-allauth django-cms/django-cms graphql-python/graphene strawberry-graphql/strawberry
    coleifer/peewee MongoEngine/mongoengine python-trio/trio agronholm/anyio encode/httpcore urllib3/urllib3
    paramiko/paramiko pytorch/ignite pytorch/rl UKPLab/sentence-transformers huggingface/evaluate huggingface/setfit
    Lightning-AI/litgpt Lightning-AI/torchmetrics facebookresearch/hydra omry/omegaconf google/flax pyro-ppl/numpyro
    arviz-devs/arviz Nixtla/statsforecast DLR-RM/stable-baselines3 Farama-Foundation/Gymnasium microsoft/promptflow
    microsoft/graphrag agno-agi/agno camel-ai/camel letta-ai/letta mem0ai/mem0 Aider-AI/aider All-Hands-AI/OpenHands
    browser-use/browser-use hiyouga/LLaMA-Factory abetlen/llama-cpp-python dottxt-ai/outlines
    instructor-ai/instructor Arize-ai/phoenix explodinggradients/ragas confident-ai/deepeval qdrant/qdrant-client
    rq/rq flyteorg/flytekit zenml-io/zenml Netflix/metaflow great-expectations/great_expectations sqlfluff/sqlfluff
    tobymao/sqlglot holoviz/holoviews altair-viz/altair esphome/esphome OctoPrint/OctoPrint freqtrade/freqtrade
    OpenBB-finance/OpenBB mkdocstrings/mkdocstrings squidfunk/mkdocs-material python-jsonschema/jsonschema
    readthedocs/readthedocs.org element-hq/synapse certbot/certbot pyg-team/pytorch_geometric biopython/biopython
    scverse/scanpy mne-tools/mne-python nilearn/nilearn sunpy/sunpy Unidata/MetPy pvlib/pvlib-python
    rasterio/rasterio PostHog/posthog getsentry/sentry modelcontextprotocol/python-sdk invoke-ai/InvokeAI
    zauberzeug/nicegui mealie-recipes/mealie beetbox/beets borgbackup/borg httpie/cli Kozea/WeasyPrint
    qutebrowser/qutebrowser emberjs/ember.js alpinejs/alpine bigskysoftware/htmx hotwired/turbo preactjs/signals
    marko-js/marko stenciljs/core react-bootstrap/react-bootstrap palantir/blueprint adobe/react-spectrum
    shadcn-ui/ui tailwindlabs/headlessui ariakit/ariakit primefaces/primereact TanStack/form TanStack/virtual
    jaredpalmer/formik jquense/yup ianstormtaylor/slate slab/quill codemirror/dev microsoft/monaco-editor
    recharts/recharts plouc/nivo airbnb/visx vega/vega-lite observablehq/plot mapbox/mapbox-gl-js CesiumGS/cesium
    visgl/deck.gl pmndrs/drei aframevr/aframe websockets/ws sindresorhus/got sindresorhus/ky hapijs/hapi
    balderdashy/sails loopbackio/loopback-next meteor/meteor redwoodjs/redwood brianc/node-postgres
    porsager/postgres sidorares/node-mysql2 redis/node-redis unjs/unbuild egoist/tsup privatenumber/tsx
    TypeStrong/ts-node jasmine/jasmine avajs/ava testing-library/react-testing-library
    testing-library/dom-testing-library karma-runner/karma styled-components/styled-components emotion-js/emotion
    vanilla-extract-css/vanilla-extract chakra-ui/panda effector/effector nanostores/nanostores graphql/graphiql
    dotansimha/graphql-yoga ardatan/graphql-tools hayes/pothos MichalLytek/type-graphql moment/moment lodash/lodash
    ReactiveX/rxjs immutable-js/immutable-js ionic-team/capacitor facebook/react-native
    software-mansion/react-native-gesture-handler callstack/react-native-paper eclipse-theia/theia
    appsmithorg/appsmith ToolJet/ToolJet Budibase/budibase documenso/documenso formbricks/formbricks
    umami-software/umami RocketChat/Rocket.Chat toeverything/AFFiNE laurent22/joplin bitwarden/clients
    jitsi/jitsi-meet misskey-dev/misskey lobehub/lobe-chat danny-avila/LibreChat Mintplex-Labs/anything-llm
    FlowiseAI/Flowise langfuse/langfuse mastra-ai/mastra modelcontextprotocol/typescript-sdk
    huggingface/transformers.js tensorflow/tfjs hexojs/hexo markdown-it/markdown-it remarkjs/remark
    highlightjs/highlight.js oclif/oclif vadimdemedes/ink SBoudrias/Inquirer.js lerna/lerna changesets/changesets
    semantic-release/semantic-release Hopding/pdf-lib foliojs/pdfkit diegomura/react-pdf exceljs/exceljs
    parallax/jsPDF aws/aws-cdk parse-community/parse-server nodemailer/nodemailer winstonjs/winston pinojs/pino
    jaredhanson/passport panva/jose nextauthjs/next-auth better-auth/better-auth clerk/javascript hey-api/openapi-ts
    swagger-api/swagger-ui Redocly/redoc
""".split()


def asks(t: dict) -> bool:
    if t["kind"] == "discussion":
        return not re.search(r"idea|rfc|announce|show|feature|poll|bug", t.get("category", ""), re.I)
    return bool(any(re.search(r"question|usage|help|support|discussion", lb, re.I) for lb in t.get("labels", []))
                or QUESTION.search(t["title"]) or CUE.search(t["title"]) or BODY_CUE.search(t["body"][:1500]))


def gh(*args: str) -> str:
    for attempt in range(5):
        p = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
        if p.returncode == 0:
            return p.stdout
        if "rate limit" in (p.stderr + p.stdout).lower() or "secondary" in p.stderr.lower():
            time.sleep(60 * (attempt + 1))
            continue
        raise RuntimeError(f"gh api {' '.join(args)[:120]}: {p.stderr[:300]}")
    raise RuntimeError("gh api: rate limited 5 times")


def links(repo: str, text: str) -> list[dict]:
    owner, name = (re.escape(x) for x in repo.split("/"))
    pat = re.compile(rf"https://github\.com/{owner}/{name}/blob/([^/\s]+)/([^\s#)\]>\"'?]+)#L(\d+)(?:-L(\d+))?", re.I)
    out = []
    for ref, path, a, b in pat.findall(text):
        if SOURCE.search(path):
            out.append({"ref": ref, "path": path, "start": int(a), "end": int(b or a)})
    return out


def issues(repo: str) -> list[dict]:
    q = f'repo:{repo} "{repo.split("/")[1]}/blob" in:comments is:issue created:{SINCE}..{UNTIL}'
    rows, page = [], 1
    while page <= 10:
        time.sleep(2.2)  # search API: 30 requests per minute
        res = json.loads(gh("-X", "GET", "search/issues", "-f", f"q={q}", "-f", "per_page=100", "-f", f"page={page}"))
        rows += res["items"]
        if len(res["items"]) < 100:
            break
        page += 1
    return [{"kind": "issue", "number": i["number"], "url": i["html_url"], "title": i["title"],
             "body": i.get("body") or "", "created": i["created_at"], "asker": i["user"]["login"],
             "labels": [lb["name"] for lb in i.get("labels", [])]} for i in rows]


def issue_comments(repo: str, n: int) -> list[dict]:
    raw = gh(f"repos/{repo}/issues/{n}/comments?per_page=100")
    return [{"author": c["user"]["login"], "assoc": c["author_association"], "date": c["created_at"],
             "body": c.get("body") or ""} for c in json.loads(raw)]


DISC = """query($q: String!, $after: String) { search(query: $q, type: DISCUSSION, first: 50, after: $after) {
  pageInfo { hasNextPage endCursor }
  nodes { ... on Discussion { number url title body createdAt author { login } category { name }
    comments(first: 50) { nodes { author { login } authorAssociation createdAt body isAnswer
      replies(first: 30) { nodes { author { login } authorAssociation createdAt body } } } } } } } }"""


def discussions(repo: str) -> list[dict]:
    q = f'repo:{repo} "{repo.split("/")[1]}/blob" created:{SINCE}..{UNTIL}'
    out, after = [], None
    for _ in range(20):
        time.sleep(2.2)
        args = ["graphql", "-f", f"query={DISC}", "-f", f"q={q}"] + (["-f", f"after={after}"] if after else [])
        s = json.loads(gh(*args))["data"]["search"]
        for d in s["nodes"]:
            if not d:
                continue
            cs = []
            for c in d["comments"]["nodes"]:
                for x in [c] + c["replies"]["nodes"]:
                    cs.append({"author": (x["author"] or {}).get("login", ""), "assoc": x["authorAssociation"],
                               "date": x["createdAt"], "body": x["body"] or "", "answer": bool(x.get("isAnswer"))})
            out.append({"kind": "discussion", "number": d["number"], "url": d["url"], "title": d["title"],
                        "body": d["body"] or "", "created": d["createdAt"], "asker": (d["author"] or {}).get("login", ""),
                        "category": d["category"]["name"], "comments": cs})
        if not s["pageInfo"]["hasNextPage"]:
            break
        after = s["pageInfo"]["endCursor"]
    return out


def answers(repo: str, t: dict) -> list[dict]:
    return [{**c, "links": ls} for c in t["comments"] if c["author"] != t["asker"] and c["assoc"] in TRUSTED
            and not c["author"].endswith("[bot]") and (ls := links(repo, c["body"]))]


def mine(repo: str) -> list[dict]:
    threads = issues(repo) + discussions(repo)
    keep = []
    for t in threads:
        if not asks(t):
            continue
        if t["kind"] == "issue":
            t["comments"] = issue_comments(repo, t["number"])
        if ans := answers(repo, t):
            keep.append({"repo": repo, **{k: v for k, v in t.items() if k != "comments"}, "body": t["body"][:3000],
                         "cue": bool(CUE.search(t["title"]) or CUE.search(t["body"][:800])),
                         "answers": [{**a, "body": a["body"][:3000]} for a in ans]})
    print(f"{repo}: {len(threads)} threads with links, {len(keep)} question threads with maintainer links", file=sys.stderr, flush=True)
    return keep


def _selfcheck() -> None:
    t = "see https://github.com/a/b/blob/main/src/x.py#L10-L20 and https://github.com/a/b/blob/3f2e1d/c.ts#L5, not " \
        "https://github.com/a/b/blob/main/README.md#L1"
    assert links("a/b", t) == [{"ref": "main", "path": "src/x.py", "start": 10, "end": 20},
                               {"ref": "3f2e1d", "path": "c.ts", "start": 5, "end": 5}]
    assert CUE.search("Where is the retry delay computed?") and CUE.search("How does caching work in X")
    assert not CUE.search("Crash on startup with Python 3.13")
    assert asks({"kind": "issue", "title": "How does pydantic implement __eq__?", "body": ""})
    assert not asks({"kind": "issue", "title": "Crash when saving a model", "body": "in a model where x is set"})


if __name__ == "__main__":
    _selfcheck()
    OUT.mkdir(parents=True, exist_ok=True)
    opts = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--"))
    SINCE, UNTIL = opts.get("since", SINCE), opts.get("until", UNTIL)
    tag = "" if SINCE == "2024-06-01" else f".{SINCE}"
    fresh, held, set4 = opts.get("set") == "fresh", opts.get("set") == "held", opts.get("set") == "set4"
    SET4 = [r for r in (Path(__file__).parent / "set4_repos.txt").read_text().splitlines() if r and not r.startswith("#")]
    if set4:  # held-out set 4 (R90b): new repos only
        tag = f".set4{tag}"
        assert not set(SET4) & set(REPOS + MORE + FRESH + HELD) and len(set(SET4)) == len(SET4), "set 4 repos must be new"
    set5 = opts.get("set") == "set5"
    SET5 = [r for r in (Path(__file__).parent / "set5_repos.txt").read_text().splitlines() if r and not r.startswith("#")]
    if set5:  # held-out set 5 (LOG 2026-12-25): new repos only
        tag = f".set5{tag}"
        assert not set(SET5) & set(REPOS + MORE + FRESH + HELD + SET4) and len(set(SET5)) == len(SET5), "set 5 must be new"
    if fresh:  # separate files: v1 candidate files (and their card positions) stay untouched
        tag = f".fresh{tag}"
        assert not set(FRESH) & set(REPOS + MORE), "fresh repos must be new"
    if held:
        tag = f".held{tag}"
        assert not set(HELD) & set(REPOS + MORE + FRESH) and len(set(HELD)) == len(HELD), "held repos must be new"
    path, done_path = OUT / f"candidates{tag}.jsonl", OUT / f"mined_repos{tag}.txt"
    done = {json.loads(x)["repo"] for x in path.read_text().splitlines()} if path.exists() else set()
    done |= set(done_path.read_text().split()) if done_path.exists() else set()
    for repo in [a for a in sys.argv[1:] if not a.startswith("--")] or (FRESH if fresh else HELD if held else SET4 if set4 else SET5 if set5 else REPOS + MORE):
        if repo in done:
            continue
        try:
            rows = mine(repo)
        except RuntimeError as exc:
            print(f"{repo}: FAILED {exc}", file=sys.stderr, flush=True)
            continue
        with path.open("a") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        with done_path.open("a") as f:
            f.write(repo + "\n")
