# Version-Change Test Report

**Test date (UTC):** baseline 2026-12-15T17:03:13Z to 2026-12-15T17:10:12Z; changed 2026-12-15T17:19:47Z to 2026-12-15T17:29:33Z
**Analysed (UTC):** 2026-12-15T17:43:54Z
**Result:** RED (binomial zone RED)

## 1. Purpose
[One paragraph: what system was tested, which change, and why it matters.]

## 2. Fixed test inputs (a)
30 inputs, frozen 2026-12-15T15:44:34Z. SHA-256 hashes are listed in the appendix; hashes were re-checked before each run.

## 3. Configurations (b) and the change (c)
| Setting | Baseline | Changed |
| --- | --- | --- |
| adapter | anthropic | anthropic |
| model | claude-sonnet-4-6 | claude-sonnet-5-5 |
| temperature | 0 | None |
| top_p |  |  |
| seed |  |  |
| max_output_tokens | 1024 | 1024 |
| prompt_file | prompts/scoring_prompt.txt | prompts/scoring_prompt.txt |
| prompt_version | vrtest condensed ScopeIQ rubric v1 (single call) | vrtest condensed ScopeIQ rubric v1 (single call) |
| Model version returned by API | claude-sonnet-4-6 | claude-sonnet-5-5 |
| Repeats per input | 3 | 3 |

Config file hashes: baseline `49ec8ad7d0e25138`, changed `de2a60270572af7c`. Prompt hashes: baseline `9ccb9d64ae647235`, changed `9ccb9d64ae647235`.

## 4. Pre-registered thresholds
Committed before the changed run (see `config/thresholds.json` and its commit timestamp).
- Binomial zone (Basel construction): under the null that the change is pure noise, each candidate decision disagrees with the baseline modal decision with probability p0, estimated from baseline replicates (floor 0.01). GREEN if P(Bin(N, p0) <= X) < 0.95; RED if >= 0.9999; YELLOW otherwise.
- Overrides: RED if 1+ inputs flip two or more ladder steps; at least YELLOW if 30% or more of inputs move beyond the score tolerance.
- Score tolerance = 95th percentile of baseline score ranges times 1.0, floor 3.0 points.

## 5. Differences in outputs (d)
- Baseline noise band: 0.0 points; trigger for a material score change: 3.0 points.
- Inputs whose decision varied within the baseline repeats alone: 0.
- Binomial test: baseline disagreement rate p0 = 0.01 (raw 0.0); candidate decisions disagreeing with baseline X = **12 of 89**; P(Bin <= X) = 1.0; green up to 2, red from 6.
- Decision flips (modal decision changed): **3 of 30**; of which two or more ladder steps: 0.
- Inputs whose mean score moved beyond the trigger: **17 of 30**.
- Mean absolute score change: 3.719 points.
- Excess disagreement over baseline noise: 0.1348 (95% CI, clustered by input: [0.0449, 0.2386]).
- Ranking: Spearman correlation 0.9159; mean absolute rank shift 2.47; top-quintile overlap 6/6.
- Investability flips (between investable and non-investable decisions): 0.
- Decision exposure: $250,000 of capital would be allocated differently (95% CI [0, 750000]); 0.1667 of baseline allocation.
- Failed calls: baseline 0, changed 1.

| Input | Baseline mean | Changed mean | Change | Baseline decision | Changed decision | Flagged |
| --- | --- | --- | --- | --- | --- | --- |
| S01 | 47.6 | 39.6 | -8.0 | DECLINE | DECLINE | yes |
| S02 | 36.6 | 41.17 | +4.57 | DECLINE | DECLINE | yes |
| S03 | 72.6 | 71.37 | -1.23 | LEAN | LEAN |  |
| S04 | 49.7 | 46.43 | -3.27 | DECLINE | DECLINE | yes |
| S05 | 52.6 | 41.13 | -11.47 | REVIEW | DECLINE | yes |
| S06 | 36.6 | 33.53 | -3.07 | DECLINE | DECLINE | yes |
| S07 | 34.6 | 30.07 | -4.53 | DECLINE | DECLINE | yes |
| S08 | 52.1 | 50.27 | -1.83 | REVIEW | REVIEW |  |
| S09 | 37.6 | 39.07 | +1.47 | DECLINE | DECLINE |  |
| S10 | 72.6 | 74.63 | +2.03 | LEAN | LEAN |  |
| S11 | 47.6 | 54.53 | +6.93 | DECLINE | REVIEW | yes |
| S12 | 38.6 | 44.0 | +5.4 | DECLINE | DECLINE | yes |
| S13 | 72.6 | 74.75 | +2.15 | LEAN | LEAN |  |
| S14 | 37.6 | 40.63 | +3.03 | DECLINE | DECLINE | yes |
| S15 | 37.6 | 45.57 | +7.97 | DECLINE | DECLINE | yes |
| S16 | 34.6 | 35.03 | +0.43 | DECLINE | DECLINE |  |
| S17 | 46.6 | 49.87 | +3.27 | DECLINE | DECLINE | yes |
| S18 | 74.6 | 76.03 | +1.43 | LEAN | LEAN |  |
| S19 | 52.1 | 50.63 | -1.47 | REVIEW | REVIEW |  |
| S20 | 74.6 | 80.17 | +5.57 | LEAN | PROCEED | yes |
| S21 | 32.6 | 35.47 | +2.87 | DECLINE | DECLINE |  |
| S22 | 36.6 | 42.2 | +5.6 | DECLINE | DECLINE | yes |
| S23 | 47.6 | 48.7 | +1.1 | DECLINE | DECLINE |  |
| S24 | 32.6 | 33.67 | +1.07 | DECLINE | DECLINE |  |
| S25 | 41.6 | 47.53 | +5.93 | DECLINE | DECLINE | yes |
| S26 | 32.6 | 29.53 | -3.07 | DECLINE | DECLINE | yes |
| S27 | 55.1 | 50.87 | -4.23 | REVIEW | REVIEW | yes |
| S28 | 52.6 | 52.17 | -0.43 | REVIEW | REVIEW |  |
| S29 | 72.6 | 72.37 | -0.23 | LEAN | LEAN |  |
| S30 | 52.6 | 60.53 | +7.93 | REVIEW | REVIEW | yes |

[Describe one or two flagged cases in plain words: what moved and why it matters for an investment decision.]

## 6. Review decision (e)
Traffic light: **RED**
Decision: [Approve / Approve with conditions / Reject and revalidate]
Reasoning: [2-4 sentences.]
Reviewed by: Miranda Marwenze    Date: [YYYY-MM-DD]    Signature: ____________

## Appendix
- Raw outputs: `runs/` (one JSON line per call, with timestamps and output hashes)
- Repository commit: [hash and link]
- Input hashes:
  - S01.txt: `676f99c26c1a806a5dd2240b761e654a750c83fd8a6edfe9e6333d1c011a9411`
  - S02.txt: `639cb483dce38b8ee236265a824ff89522cce6b4fd8ff879ab886f6e857ecdfc`
  - S03.txt: `b01b1ee2b3554e45ecbccf90fe57f8c845c424b1605cdaf851f55514ca035ff3`
  - S04.txt: `b8bb60633ec42e829084919f7a3d5c222e2a3df18a389f91ef3cfba6d561e6a4`
  - S05.txt: `7de053d399ec384d03f8d3d8549a7e242f8a3ce7a0f9b2c586d5ce6418144ae1`
  - S06.txt: `a42cb18d37e8c177a693cf320f12a48d2cae7a9c2a4689ba0a6bce9b2172e54b`
  - S07.txt: `7a163954568c0464ad1603def39c1b0e46364a7671930913116c13e9747d0cb8`
  - S08.txt: `316ef6f327f3d00867c8bb59c082743b7e4be3d9888865e72d93318544e0420c`
  - S09.txt: `d724797a821f6ee74f6db5458678d2a30e702aeda551a4125dee324e017be682`
  - S10.txt: `eff7ecbc0842ec6a3197b7bfec29101bb98a22b8ebdd44c29f4c0a6175e73bf1`
  - S11.txt: `e4cf7992edf9632b9667ae02d792fea87e04f9d5d5ebb15574d697b3131e9930`
  - S12.txt: `322f70953d6a75fe597b884351868b19cea5db21a0251b5a9818f27ca1c5591c`
  - S13.txt: `180d4750af13eb95de4f50ecc9cdc08635a5af81e395adbfa38dd9cc9237649b`
  - S14.txt: `c1b8fb2432ad8d02514db24f6a2ab64d16bf18253499f9ec155b4a2d8f0a3d14`
  - S15.txt: `011257ebe373fa7f4932beb21fae607e58edf5319703962b018d7547c4a63d7e`
  - S16.txt: `5a87b64f673e581749b6bf0004ca80318c434c96323de443fd7612dedec6f4dd`
  - S17.txt: `115bdef9f6725f91fddb462f469f5cd2257610c9e768fbfda514cca42a0db127`
  - S18.txt: `1b92d250aef696e87278a81a896ab462a79b5041d6dbe43dda6d004839baa117`
  - S19.txt: `3b681a900a4b48fba613208086eeb4a413c941d772a45aec0062840536c5f0dc`
  - S20.txt: `093cc109abb8df3942fa34c2aaa59e46a492ae8494d2429e215a056c3c32dcff`
  - S21.txt: `15159bcd0ab187d577479c6b22dea746d469ed4b6478fbd83cb4a89c38b03715`
  - S22.txt: `3787e581571868e6c42ddfb127d930204346a18ffd69a3cc5309d1a0b9f085ec`
  - S23.txt: `888fb5993b250617cf4e0cdf325d6bb66a9f3a21d9b2915bdbf31bd3a1163645`
  - S24.txt: `2e6f6df55cb4fb6bbc3473d28d8c7fe1a7f2aaf72a2128923eaff0bfea6294f8`
  - S25.txt: `6a6f51a46967151fc4f8ef406f9d6de8d53d5a77374b68054ce18887c7aa989e`
  - S26.txt: `07b445f9f60b240ddf93b42228a97583247c7061d2c4cea110de0e18969fc0aa`
  - S27.txt: `f64b12ad184dd8ca5a80c4c1afa6028bd681a0525e622a047a20262fe4376ef0`
  - S28.txt: `2a4161b3962c465b0f5fd93b55c01d660bc1f9d59d94bfd0d57d2af2a9fd3ce2`
  - S29.txt: `d6e78f5185eaae1ae9941ac0a1db9cfe78e6ac1e4f34b70cc89d9a185d2a2b96`
  - S30.txt: `0cc9055cdf7f55e91e25358c29d5b7adc17ddc0894e922b14ddf403a4610c394`
