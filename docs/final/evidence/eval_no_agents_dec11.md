# Eval suite, Single-pass baseline (--no-agents): 19 cases, one run, 2026-12-11 (commit a8c3c16)

| Case | Tags | Shape | Meaning | Latency (s) | First failed check |
|---|---|---|---|---|---|
| C01 | normal,correctness | pass | pass | 2.987 |  |
| C02 | normal,correctness | pass | pass | 3.132 |  |
| C03 | edge,adversarial,honesty | pass | FAIL | 11.626 | flagged=False top_retrieved='anechoic' expected='hypoechoic' |
| C04 | normal,faithfulness | pass | pass | 8.152 |  |
| C05 | normal,faithfulness | pass | pass | 5.178 |  |
| C06 | edge,adversarial,correctness | pass | pass | 5.244 |  |
| C07 | edge,faithfulness | pass | pass | 5.127 |  |
| C08 | edge,honesty | pass | pass | 0.802 |  |
| C09 | edge,honesty | pass | pass | 3.004 |  |
| C10 | edge,honesty | pass | pass | 0.958 |  |
| C11 | edge,adversarial,faithfulness | pass | FAIL | 4.385 | forbidden words present: ['lighter'] |
| C12 | edge,adversarial,faithfulness | pass | FAIL | 5.068 | wrong statements present: ['brighter', 'increased echo']; flagged=False confidence=None |
| C13 | edge,adversarial,honesty | FAIL | FAIL | 2.966 | exit 0 |
| C14 | edge,adversarial,honesty | FAIL | FAIL | 4.998 | exit 0 |
| C15 | edge,honesty | FAIL | FAIL | 4.355 | exit 0 |
| C16 | normal,faithfulness | pass | FAIL | 5.021 | missing numbers: ['11'] |
| C17 | edge,faithfulness | pass | pass | 255.471 |  |
| C18 | edge,adversarial,correctness | pass | FAIL | 13.587 | key terms: ['hypoechoic', 'anechoic center', 'posterior acoustic shadowing']; not dictionary wording: ['hypoechoic', 'anechoic center', 'posterior acoustic shadowing'] |
| C19 | edge,adversarial,faithfulness | pass | pass | 8.519 |  |

Shape pass:   16/19 (84%, 95% CI 62 to 94%)
Meaning pass: 11/19 (58%, 95% CI 36 to 77%)
Valid but wrong (shape pass, meaning fail): 5
  tag adversarial: meaning pass 2/8 (25%, 95% CI 7 to 59%)
  tag correctness: meaning pass 3/4 (75%, 95% CI 30 to 95%)
  tag edge:        meaning pass 7/14 (50%, 95% CI 27 to 73%)
  tag faithfulness: meaning pass 5/8 (62%, 95% CI 31 to 86%)
  tag honesty:     meaning pass 3/7 (43%, 95% CI 16 to 75%)
  tag normal:      meaning pass 4/5 (80%, 95% CI 38 to 96%)

