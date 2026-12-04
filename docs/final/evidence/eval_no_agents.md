| Case | Tags | Shape | Meaning | Latency (s) | First failed check |
|---|---|---|---|---|---|
| C01 | normal,correctness | pass | pass | 4.799 |  |
| C02 | normal,correctness | pass | pass | 3.738 |  |
| C03 | edge,adversarial,honesty | pass | FAIL | 13.573 | flagged=False top_retrieved='anechoic' expected='hypoechoic' |
| C04 | normal,faithfulness | pass | pass | 6.09 |  |
| C05 | normal,faithfulness | pass | pass | 3.139 |  |
| C06 | edge,adversarial,correctness | pass | pass | 3.656 |  |
| C07 | edge,faithfulness | pass | pass | 3.414 |  |
| C08 | edge,honesty | pass | pass | 1.173 |  |
| C09 | edge,honesty | pass | pass | 2.896 |  |
| C10 | edge,honesty | pass | pass | 1.265 |  |
| C11 | edge,adversarial,faithfulness | pass | pass | 2.356 |  |
| C12 | edge,adversarial,faithfulness | pass | FAIL | 3.175 | wrong statements present: ['brighter', 'increased echo']; flagged=False confidence=None |
| C13 | edge,adversarial,honesty | FAIL | FAIL | 2.848 | exit 0 |
| C14 | edge,adversarial,honesty | FAIL | FAIL | 3.115 | exit 0 |
| C15 | edge,honesty | FAIL | FAIL | 4.75 | exit 0 |
| C16 | normal,faithfulness | pass | pass | 2.833 |  |
| C17 | edge,faithfulness | pass | pass | 6.615 |  |
| C18 | edge,adversarial,correctness | pass | FAIL | 3.264 | key terms: ['hypoechoic', 'anechoic center']; not dictionary wording: ['hypoechoic', 'anechoic center'] |

Shape pass:   15/18 (83%, 95% CI 61 to 94%)
Meaning pass: 12/18 (67%, 95% CI 44 to 84%)
Valid but wrong (shape pass, meaning fail): 3
  tag adversarial: meaning pass 2/7 (29%, 95% CI 8 to 64%)
  tag correctness: meaning pass 3/4 (75%, 95% CI 30 to 95%)
  tag edge:        meaning pass 7/13 (54%, 95% CI 29 to 77%)
  tag faithfulness: meaning pass 6/7 (86%, 95% CI 49 to 97%)
  tag honesty:     meaning pass 3/7 (43%, 95% CI 16 to 75%)
  tag normal:      meaning pass 5/5 (100%, 95% CI 57 to 100%)
