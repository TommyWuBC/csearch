"""Fine-tune a cross-encoder reranker on .work/ce/train.jsonl with a listwise loss: one changed function against
NEG hard negatives per request (softmax cross-entropy). A random 150 training requests are held out for validation.

  uv run python experiments/2026-11-research/ce_train.py <name> [base=Alibaba-NLP/gte-reranker-modernbert-base]
        [epochs=1] [maxlen=384] [negs=15] [lr=2e-5] [accum=4]
Saves .work/ce/<name>/ and logs validation acc@1 (the gold ranked first among all its candidates).
"""

from __future__ import annotations

import json
import random
import sys
import time

import torch
from lib import WORK
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

DEV = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


def score(model, tok, query: str, texts: list[str], maxlen: int) -> torch.Tensor:
    enc = tok([query] * len(texts), texts, truncation="longest_first", max_length=maxlen, padding=True,
              return_tensors="pt").to(DEV)
    return model(**enc).logits.squeeze(-1).float()


@torch.no_grad()
def validate(model, tok, rows: list[dict], maxlen: int) -> float:
    model.eval()
    hits = 0
    for r in rows:
        s = score(model, tok, r["query"], r["pos"] + r["neg"], maxlen)
        hits += int(s.argmax()) < len(r["pos"])
    model.train()
    return hits / len(rows)


def main() -> None:
    name = sys.argv[1]
    args = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
    base = args.get("base", "Alibaba-NLP/gte-reranker-modernbert-base")
    epochs, maxlen, negs = int(args.get("epochs", 1)), int(args.get("maxlen", 384)), int(args.get("negs", 15))
    lr, accum = float(args.get("lr", 2e-5)), int(args.get("accum", 4))
    rows = [json.loads(line) for line in (WORK / "ce/train.jsonl").read_text().splitlines()]
    random.Random(0).shuffle(rows)
    val, train = rows[:150], rows[150:]
    tok = AutoTokenizer.from_pretrained(base)
    model = AutoModelForSequenceClassification.from_pretrained(base, num_labels=1).to(DEV)
    print(f"{name}: base {base}, {len(train)} train / {len(val)} val groups, device {DEV}", flush=True)
    print(f"  val acc@1 before training: {validate(model, tok, val, maxlen):.3f}", flush=True)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    total = epochs * len(train) // accum
    sched = get_linear_schedule_with_warmup(opt, int(0.05 * total), total)
    rng, t0, step, running = random.Random(1), time.time(), 0, 0.0
    model.train()
    for epoch in range(epochs):
        rng.shuffle(train)
        for i, r in enumerate(train, 1):
            texts = [rng.choice(r["pos"])] + rng.sample(r["neg"], min(negs, len(r["neg"])))
            s = score(model, tok, r["query"], texts, maxlen)
            loss = torch.nn.functional.cross_entropy(s.unsqueeze(0), torch.zeros(1, dtype=torch.long, device=DEV))
            (loss / accum).backward()
            running += loss.item()
            if i % accum == 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                sched.step()
                opt.zero_grad()
                step += 1
            if i % 400 == 0:
                print(f"  epoch {epoch + 1} group {i}/{len(train)} loss {running / 400:.3f} "
                      f"({time.time() - t0:.0f}s)", flush=True)
                running = 0.0
        print(f"  epoch {epoch + 1} done ({time.time() - t0:.0f}s): val acc@1 {validate(model, tok, val, maxlen):.3f}",
              flush=True)
    out = WORK / "ce" / name
    model.save_pretrained(out)
    tok.save_pretrained(out)
    (out / "train_args.json").write_text(json.dumps({"base": base, **args}))
    print(f"saved {out}", flush=True)


if __name__ == "__main__":
    main()
