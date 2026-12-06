# Minimal Gold Calibration Example (Synthetic)

Use this domain-neutral 2-kept + 1-excluded mini-example to calibrate field granularity, column differentiation, decoupled quality scoring, and concrete locators.

## 1. `screening.csv` (Pass A vs Pass B separation & real authors)

| record_id | authors | year | document_type | candidate_source | pass_a_decision | pass_a_reason | pass_b_decision | screening_reason | full_text_status | final_decision |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `R01` | `Lin Chen; Priya Nair` | `2025` | `conference paper` | `Q01 official proceedings` | `keep` | `Directly addresses target task with empirical benchmark.` | `keep` | `Peer-reviewed full paper with open PDF and reproducible tables.` | `full_text` | `keep` |
| `R02` | `Marco Rossi; Hannah Weber` | `2026` | `journal paper` | `Q02 publisher search` | `keep` | `Directly addresses target task with hardware testbed.` | `keep` | `Peer-reviewed journal article; abstract/metadata accessible, full PDF paywalled.` | `abstract_only` | `keep` |
| `R03` | `Kenji Sato` | `2025` | `preprint` | `Q02 publisher search` | `keep` | `Topically relevant empirical study.` | `exclude` | `Preprint-only without peer-reviewed venue version under protocol.` | `full_text` | `exclude` |

*(If a candidate fails topical relevance in Pass A, set `pass_a_decision=exclude`, `pass_b_decision=not_applicable`.)*

## 2. `evidence_table.csv` (Distinct columns, `strong` vs `partial`, decoupled quality)

Notice how `R01` has `evidence_strength = strong` (open PDF checked) but `methodological_quality = moderate` (synthetic-only benchmark, no hardware validation), whereas `R02` has `evidence_strength = partial` (paywalled PDF) and `methodological_quality = moderate`:

- **`R01` (`ref_no = [1]`, `technical_route = graph-regularized estimation`)**
  - `datasets`: `SynthBench-10k (8k train / 1k val / 1k test, fixed seed)`
  - `method`: `Dual-branch ResNet-34 encoder with k-NN graph Laplacian regularization trained end-to-end for 60 epochs without external data.`
  - `comparators`: `Vanilla ResNet-34, PointNet++, and classic RANSAC solver on identical SynthBench splits.`
  - `outcomes`: `Mean L2 error (mm), 95th-percentile error (mm), GPU latency (ms)`
  - `key_findings`: `Reduces mean L2 error from 18.4 mm (ResNet-34) to 12.1 mm at 9.2 ms RTX-3090 latency; degrades by 31% under 40% occlusion.`
  - `limitations`: `Evaluated on synthetic renders only; no real-sensor noise or calibration drift tested.`
  - `evidence_strength`: `strong`
  - `evidence_checked`: `Full official PDF checked including architecture, split protocol, main benchmark Table 2, and occlusion ablation Fig. 5.`
  - `evidence_locator`: `Sec. 3.2, Table 2 (p. 6), Fig. 5 (p. 7)`
  - `methodological_quality`: `moderate`
  - `citable_claim`: `Graph Laplacian regularization lowers synthetic benchmark error over CNN baselines with sub-10 ms GPU latency, though severe occlusion and real-sensor transfer remain untested.`

- **`R02` (`ref_no = [2]`, `technical_route = graph-regularized estimation`)**
  - `datasets`: `LabRig-Real (1,200 calibrated hardware sequences); split sizes not_verified (paywalled full text)`
  - `method`: `Graph-regularized keypoint estimator coupled with robust M-estimator; optimizer and augmentation details not_verified.`
  - `comparators`: `Single-frame PnP baseline reported in abstract; full baseline list not_verified.`
  - `outcomes`: `Mean translation error (mm), convergence rate (%)`
  - `key_findings`: `Reports 14.8 mm mean translation error and 96.4% convergence on LabRig-Real hardware sequences.`
  - `limitations`: `Full ablation tables, compute hardware latency, and failure-case breakdown are behind paywall.`
  - `evidence_strength`: `partial`
  - `evidence_checked`: `verified: Official DOI metadata, author list, venue, and abstract quantitative summary on LabRig-Real. not_verified: Complete baseline table, split protocol, and latency setup in paywalled body.`
  - `evidence_locator`: `Publisher abstract and highlights page`
  - `methodological_quality`: `moderate`
  - `citable_claim`: `Bounded abstract evidence indicates graph-regularized estimation reaches 96.4% convergence on calibrated hardware sequences, subject to unverified baseline and split details.`

## 3. `claim_registry.csv` (Concrete locators & claim-specific sensitivity)

- `claim_id`: `C01`
- `claim_type`: `route`
- `claim`: `Graph-regularized estimation improves synthetic accuracy and shows bounded hardware feasibility, but occlusion robustness and cross-protocol latency remain open.`
- `supporting_refs`: `[1], [2]`
- `contradicting_refs`: ``
- `boundary_conditions`: `SynthBench-10k synthetic split [1] and LabRig-Real abstract summary [2] use different targets and metrics; no direct ranking.`
- `confidence`: `moderate`
- `partial_dependency`: `medium`
- `sensitivity_without_partial`: `Dropping partial study [2] removes real-hardware feasibility evidence while leaving synthetic benchmark gains [1] intact.`
- `evidence_locators`: `[1] Table 2 (p. 6), Fig. 5 (p. 7); [2] abstract`
- `draft_section`: `4.1`
