# CFTC positioning for offline paper research

This importer gives research code a point-in-time view of aggregate
positioning in the U.S. Commodity Futures Trading Commission (CFTC) Traders in
Financial Futures (TFF) Futures Only report. It uses the CFTC contract market code
as text, preserving leading zeros and distinguishing contracts that track the
same underlying, such as standard and Micro contracts.

## Prepare the input

Use a local UTF-8 CSV export from the CFTC Public Reporting Environment (PRE).
Use the Futures Only dataset and retain these columns. Column casing is
flexible.

- `Report_Date_as_YYYY_MM_DD`
- `CFTC_Contract_Market_Code`
- `Open_Interest_All`
- `Lev_Money_Positions_Long_All`
- `Lev_Money_Positions_Short_All`
- `FutOnly_or_Combined`, with `FutOnly` values

Keep the export bytes, their SHA-256 digest, and evidence that the **exact
vintage** was public by the timestamp used in research. Use one consistent
export scope per report date and vintage. The importer checks the digest
against the saved value. The evidence reference belongs with the research
record so it can be checked independently. Keep raw exports local.
[CFTC TFF Futures Only][tff] · [PRE download guide][guide]

## Align dates and releases

- **Report-as-of date** is the position snapshot date. **Availability timestamp**
  is when evidence places that exact vintage in the public domain, or a later
  verified observation time if the exact release instant is unknown. Supply a
  timezone-aware timestamp. For a documented time in Eastern time, record the
  correct offset for the release date.
- Historical weekly reports generally covered Tuesday positions and released
  Friday at 3:30 p.m. Eastern. The CFTC moved to a Wednesday and Friday release
  schedule starting December 16, 2026, with position dates generally on Monday
  and Wednesday. Holiday delays and other publication interruptions can change
  the timing. Use the release record for the vintage. A tentative schedule or
  a report date alone is insufficient evidence.
  [CFTC COT FAQ][faq] · [Schedule change][change] · [Release schedule][schedule]
- Keep original and later versions as separate files with separate evidence
  and timestamps. The CFTC FAQ describes its historical data as fixed once
  published. If you have evidence of a subsequently published version, it
  becomes eligible at its own timestamp. A later historical export needs
  evidence tying its values to the earlier vintage before it can be used at
  the earlier time. If that evidence is missing, use the confirmed later
  observation time or leave the vintage unavailable. [CFTC COT FAQ][faq]

## Read the feature

```python
from datetime import date, datetime

from tradebot.cot_positioning import load_cot_release, position_at

# Example dates and code. Supply your own local export, digest and evidence.
report_date = date(2026, 3, 10)
release = load_cot_release(
    "local-tff-futures-only.csv",
    report_as_of=report_date,
    available_at=datetime.fromisoformat("2026-03-13T19:30:00+00:00"),
    release_evidence=release_record_reference,
    expected_sha256=saved_export_sha256,
)
result = position_at(
    [release],
    contract_market_code="0TEST1",
    report_as_of=report_date,
    decision_at=datetime.fromisoformat("2026-03-13T20:00:00+00:00"),
)
net_share = None if result is None else result.position.leveraged_net_share
```

A lookup returns the latest visible vintage for the exact requested report
date. It returns `None` before publication or when the contract is absent in
that vintage. Blank counts or zero open interest yield an unavailable share
even when the position row is present. A genuine balanced net position yields
`0.0`. The share is leveraged-money longs minus leveraged-money shorts,
divided by total open interest. It is a fraction. Returned observations carry
their report date, evidence reference, availability time, and source digest.

CFTC positions and open interest are research context for paper simulations.
Use a separately sourced price series for any benchmark comparison, and use
the paper simulator's designated execution-price input for simulated fills,
costs, and liquidation calculations. This feature does not estimate strategy
performance. [CFTC explanatory notes][notes]

Source attribution goes to the U.S. Commodity Futures Trading Commission.
Its Web Policy permits reuse of U.S. government information and requests
acknowledgment. The policy also describes exceptions for third-party content.
This importer uses agency report fields. [CFTC Web Policy][policy]

[tff]: https://publicreporting.cftc.gov/stories/s/TFF-Futures-Only/98ig-3k9y/
[guide]: https://publicreporting.cftc.gov/stories/s/COT-Help/p2fg-u73y/
[faq]: https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm
[change]: https://www.cftc.gov/PressRoom/PressReleases/9336-26
[schedule]: https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm
[notes]: https://www.cftc.gov/MarketReports/CommitmentsofTraders/ExplanatoryNotes/index.htm
[policy]: https://www.cftc.gov/WebPolicy/index.htm
