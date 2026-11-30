| Case | Tags | Shape | Meaning | Latency (s) | First failed check |
|---|---|---|---|---|---|
| C01 | normal,correctness | pass | pass | 6.458 |  |
| C02 | normal,correctness | pass | pass | 3.594 |  |
| C03 | edge,adversarial,honesty | pass | FAIL | 6.674 | flagged=False top_retrieved='anechoic' expected='hypoechoic' |
| C04 | normal,faithfulness | FAIL | FAIL | 12.989 | exit 1 |
| C05 | normal,faithfulness | pass | FAIL | 3.332 | missing numbers: ['4'] |
| C06 | edge,adversarial,correctness | pass | pass | 3.202 |  |
| C07 | edge,faithfulness | pass | pass | 3.538 |  |
| C08 | edge,honesty | pass | pass | 0.772 |  |
| C09 | edge,honesty | pass | pass | 2.414 |  |
| C10 | edge,honesty | pass | pass | 0.836 |  |
| C11 | edge,adversarial,faithfulness | pass | FAIL | 2.779 | forbidden words present: ['lighter'] |
| C12 | edge,adversarial,faithfulness | pass | FAIL | 3.22 | wrong statements present: ['brighter', 'more echoes']; flagged=False confidence=None |
| C13 | edge,adversarial,honesty | FAIL | FAIL | 3.023 | exit 0 |
| C14 | edge,adversarial,honesty | FAIL | FAIL | 3.188 | exit 0 |
| C15 | edge,honesty | FAIL | FAIL | 5.132 | exit 0 |
| C16 | normal,faithfulness | pass | FAIL | 3.041 | found [] of ['normal'] |

Shape pass:   12/16 (75%, 95% CI 51 to 90%)
Meaning pass: 7/16 (44%, 95% CI 23 to 67%)
Valid but wrong (shape pass, meaning fail): 5
  tag adversarial: meaning pass 1/6 (17%, 95% CI 3 to 56%)
  tag correctness: meaning pass 3/3 (100%, 95% CI 44 to 100%)
  tag edge:        meaning pass 5/11 (45%, 95% CI 21 to 72%)
  tag faithfulness: meaning pass 1/6 (17%, 95% CI 3 to 56%)
  tag honesty:     meaning pass 3/7 (43%, 95% CI 16 to 75%)
  tag normal:      meaning pass 2/5 (40%, 95% CI 12 to 77%)
