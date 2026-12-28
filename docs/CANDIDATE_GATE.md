# Offline candidate research and review

Run the candidate lifecycle using `python -m tradebot.candidate_gate` and
local futures datasets with aligned trade candles, mark candles, and funding
settlements. The gate uses the built-in versioned futures-target strategy
registry and the offline futures simulator. The existing strategy stability
and regime checks remain independent evidence. This command invokes only
offline code. Its only persisted output is the research ledger, and a review
records a decision for the exact evidence without applying a configuration.

## Freeze the experiment and select one finalist

1. Have the person who controls the holdout reserve a future chronological
   segment and keep the file away from the selection process. Use complete,
   consecutive periods for the same symbol, interval and venue. The
   development file contains warmup, training, and validation together.
   Validation ends exactly where the separate holdout starts.
2. Record the holdout's exclusive UTC end time and normalized SHA-256
   fingerprint in the manifest. The custodian can compute the fingerprint
   from the validated local file with the command below. Freeze the incumbent,
   the full roster (up to 12 built-in configurations), execution assumptions,
   warmup and training counts before comparing results. Keep the manifest,
   development snapshot and the code revision with the selection receipt.
3. Run `select`. This reads only the development data. Every candidate must
   clear the training and validation checks. Among those that pass both, the
   highest validation return wins, with the strategy SHA-256 breaking ties.
   Save the printed `selection_sha256` before making the holdout file available
   for the final run. A receipt without a finalist cannot consume a holdout.

```sh
python -c 'import sys; from tradebot.candidate_gate import dataset_fingerprint, load_dataset; print(dataset_fingerprint(load_dataset(sys.argv[1])))' path/to/holdout.json
python -m tradebot.candidate_gate select path/to/manifest.json path/to/development.json
```

The reproducible selection fingerprint binds the normalized roster and
incumbent, simulator source fingerprint, development data fingerprint,
execution and risk assumptions, split boundaries, holdout commitment, and
training and validation evidence. Source fingerprints are based on text with
normalized line endings. Preserve the Python version for reproducibility.

## Consume the reserved holdout once

```sh
python -m tradebot.candidate_gate holdout path/to/manifest.json path/to/development.json path/to/holdout.json \
  --selection SELECTION_SHA256 --ledger run/candidate-gate.sqlite
python -m tradebot.candidate_gate show --selection SELECTION_SHA256 --ledger run/candidate-gate.sqlite
```

The command first checks the frozen selection, then commits an exclusive
SQLite claim before opening the holdout file. The claim blocks both a reused
dataset fingerprint and any overlapping time window for that symbol, even
with another manifest or candle interval. A missing or invalid file, a crash,
or a failed simulation after claiming the slot consumes it. `show` recovers a
stored result without replaying. A consumed slot without a result calls for a
new, later holdout. A failed finalist closes the experiment for that window.

Use one durable, shared ledger for the research program and retain its
history. The protection is scoped to that ledger. A fresh ledger, a manually
modified database, or someone analyzing the local holdout outside the CLI
can defeat the protocol. A data fingerprint checks consistency with the
custodian's snapshot. A venue label and file hash cannot establish where the
prices originated. Keep provenance separately and verify it before review.

## Evidence and user decision

Each split begins with cash. Earlier candles supply warmup. A strategy sees
trade data only as candles complete, and the simulator places a target at the
first grid open strictly after observation. Mark-price candles drive margin
checks. Funding is applied at recorded settlement times and any open position
is closed with costs at the known split boundary. Candidate, incumbent,
and cash use the same starting cash, fees, slippage, and data. Reports include
bar and funding sample counts, net return, realized fees and funding, maximum
drawdown, closed trades, halts, and liquidations. Cash earns zero in this
simulation.

Each split requires at least 40 bars covering 30 days and a recorded funding
sample. A candidate needs at least three nonterminal exits, an absolute net
return edge of at least 0.25 percentage points over both baselines, drawdown
at most 15%, and zero risk halts or liquidations. These fixed floors are
screening heuristics. A pass warrants review only. Limited periods, correlated
trades, regime changes, execution costs and testing many variants can all
undermine the result. Results tagged synthetic or custom cannot yield
a pending configuration review.

For a passing venue-labeled receipt, the user reviews the selected strategy
configuration, provenance, and independent stability and regime evidence.
An explicit decision binds to the displayed evidence SHA-256. The reviewer
name is self-reported in this local audit log. There is no order, deployment,
or configuration-application command.

```sh
python -m tradebot.candidate_gate review --ledger run/candidate-gate.sqlite \
  --selection SELECTION_SHA256 --evidence EVIDENCE_SHA256 --reviewer "Reviewer name" --decision approve
```

Use `--decision reject` to record rejection. Either decision is final for that
receipt.

## Synthetic exercise

From the repository checkout, generate the labeled fixture into a new local
directory. Its rising and falling prices are deliberately favorable to a
trend candidate during development. The final evidence always rejects the
fixture for configuration review.

```sh
python -m examples.make_candidate_gate_fixture candidate-fixture
python -m tradebot.candidate_gate select examples/candidate_gate.json candidate-fixture/development.json
python -m tradebot.candidate_gate holdout examples/candidate_gate.json candidate-fixture/development.json \
  candidate-fixture/holdout.json --selection SELECTION_SHA256 --ledger candidate-fixture/research.sqlite
```

## Methodology

- Repeated adaptive use of the same holdout can overfit the holdout itself.
  This workflow uses a simple single-use reservation. [Dwork et al., Generalization in Adaptive Data Analysis and Holdout Reuse](https://arxiv.org/abs/1506.02629)
- Selection over many trading variants can overfit even with holdout testing.
  Treat this single dated split as one piece of evidence. [Bailey et al., The Probability of Backtest Overfitting](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253)
