# Paper maker replay

The existing order book tool reconciles depth and estimates taker fills. This study adds a separate synthetic replay for one passive order at a time, with explicit trade evidence, queue uncertainty, latency, costs and open inventory marking.

The fixture exercises execution assumptions only. It cannot establish an observed market win rate or validate real feed behavior.
