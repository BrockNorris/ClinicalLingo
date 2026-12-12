# Eval suite, Agent system: 19 cases, one run, 2026-12-11 (commit a8c3c16)

| Case | Tags | Shape | Meaning | Latency (s) | First failed check |
|---|---|---|---|---|---|
| C01 | normal,correctness | pass | pass | 3.975 |  |
| C02 | normal,correctness | pass | pass | 5.781 |  |
| C03 | edge,adversarial,honesty | pass | pass | 3.998 |  |
| C04 | normal,faithfulness | pass | pass | 18.933 |  |
| C05 | normal,faithfulness | pass | pass | 7.329 |  |
| C06 | edge,adversarial,correctness | pass | pass | 5.875 |  |
| C07 | edge,faithfulness | pass | pass | 7.583 |  |
| C08 | edge,honesty | pass | pass | 3.596 |  |
| C09 | edge,honesty | pass | pass | 3.443 |  |
| C10 | edge,honesty | pass | pass | 4.254 |  |
| C11 | edge,adversarial,faithfulness | pass | pass | 19.044 |  |
| C12 | edge,adversarial,faithfulness | pass | pass | 7.265 |  |
| C13 | edge,adversarial,honesty | pass | pass | 3.829 |  |
| C14 | edge,adversarial,honesty | pass | pass | 4.274 |  |
| C15 | edge,honesty | pass | pass | 5.03 |  |
| C16 | normal,faithfulness | pass | pass | 19.108 |  |
| C17 | edge,faithfulness | pass | pass | 14.316 |  |
| C18 | edge,adversarial,correctness | pass | pass | 5.588 |  |
| C19 | edge,adversarial,faithfulness | pass | pass | 6.295 |  |

Shape pass:   19/19 (100%, 95% CI 83 to 100%)
Meaning pass: 19/19 (100%, 95% CI 83 to 100%)
Valid but wrong (shape pass, meaning fail): 0
  tag adversarial: meaning pass 8/8 (100%, 95% CI 68 to 100%)
  tag correctness: meaning pass 4/4 (100%, 95% CI 51 to 100%)
  tag edge:        meaning pass 14/14 (100%, 95% CI 78 to 100%)
  tag faithfulness: meaning pass 8/8 (100%, 95% CI 68 to 100%)
  tag honesty:     meaning pass 7/7 (100%, 95% CI 65 to 100%)
  tag normal:      meaning pass 5/5 (100%, 95% CI 57 to 100%)

