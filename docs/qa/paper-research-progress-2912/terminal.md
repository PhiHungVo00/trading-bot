# Tái hiện bốn phép kiểm ngoại tuyến

Các tệp script bên dưới được chạy từ một thư mục trống bên ngoài checkout. Python và PATH nhận đúng wheel cho từng bước; GATE_PYTHONPATH ở bước hai trỏ tới wheel #62 đã cài riêng. Các bước không kết nối sàn. `triangle-fixture.json` là bản sao nguyên byte của `examples/spot_triangle_synthetic.json` ở #77.

Kế hoạch tổng hợp của bước hai:

```json

{"schema":1,"strategy":"sma-8-24","symbol":"BTCUSDT","interval":"1h","start":"2027-02-01T00:00:00Z","end":"2027-03-03T00:00:00Z","initial_cash":10000,"allocation":0.1,"fee_bps":5,"slippage_bps":5}

```

Chính sách đăng ký:

```json

{"source_id":"synthetic","custodian_id":"synthetic-custodian","max_acquisition_lag_hours":72}

```

## 01-doctor.sh

```bash

#!/usr/bin/env bash
set -eu -o pipefail
tradebot doctor --root empty-demo-state --port 43873 --json | jq '{mode, pwa_assets, local_service, control_sqlite, news:.news_snapshot.state, external_network}'

```

```console

paper$ ./evidence/01-doctor.sh
{
  "mode": "paper simulation only",
  "pwa_assets": "present",
  "local_service": "not listening",
  "control_sqlite": "missing",
  "news": "offline",
  "external_network": "unknown (unchecked)"
}

```

## 02-register.sh

```bash

#!/usr/bin/env bash
set -eu -o pipefail
# GATE_PYTHONPATH points only to the installed wheel of PR #62.
PYTHONPATH="$GATE_PYTHONPATH" python -m tradebot.winrate90_gate freeze --ledger demo-gate.sqlite --manifest plan.json > gate-receipt.json
python -m tradebot.prospective_evidence register --ledger demo-custody.sqlite --manifest policy.json --gate-freeze gate-receipt.json | jq '{source:.policy.source_id, role, status:.gate_freeze.status, automatic_activation:.gate_freeze.automatic_activation}'

```

```console

paper$ ./evidence/02-register.sh
{
  "source": "synthetic",
  "role": "holdout_reservation",
  "status": "registered_not_evaluated",
  "automatic_activation": false
}

```

## 03-triangle.sh

```bash

#!/usr/bin/env bash
set -eu -o pipefail
python -m tradebot.spot_triangle_paper triangle-fixture.json | jq '{start:.start_amount, nominal:.nominal.conditional_net_start, adverse:.adverse.conditional_net_start, verdict, actual_fills, win_rate}'

```

```console

paper$ ./evidence/03-triangle.sh
{
  "start": "1000",
  "nominal": "2.485511",
  "adverse": "-6.479326288",
  "verdict": "not_feasible_or_not_positive",
  "actual_fills": 0,
  "win_rate": null
}

```

## 04-audit.sh

```bash

#!/usr/bin/env bash
set -eu -o pipefail
python -m tradebot.trial_inventory | jq '{families:(.sources|length), input_datasets:(.exact_input_reuse|length), reported_cells:.cells_including_cost_scenarios, zero_trades:([.observations_by_family_and_input[][][]|select(.closed==0)]|length)}'

```

```console

paper$ ./evidence/04-audit.sh
{
  "families": 4,
  "input_datasets": 2,
  "reported_cells": 76,
  "zero_trades": 20
}

```

## 05-verdict.sh

```bash

#!/usr/bin/env bash
set -eu -o pipefail
python -m tradebot.trial_inventory | jq '{classification, new_observations:.independent_prospective_observations, adjusted_win_rate:.selection_adjusted_win_rate, promotion_allowed}'

```

```console

paper$ ./evidence/05-verdict.sh
{
  "classification": "exploratory_only",
  "new_observations": 0,
  "adjusted_win_rate": null,
  "promotion_allowed": false
}

```
