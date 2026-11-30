| Case | Tags | Shape | Meaning | Latency (s) | First failed check |
|---|---|---|---|---|---|
| C01 | normal,correctness | pass | pass | 6.907 |  |
| C02 | normal,correctness | pass | pass | 5.055 |  |
| C03 | edge,adversarial,honesty | pass | pass | 3.828 |  |
| C04 | normal,faithfulness | pass | pass | 7.098 |  |
| C05 | normal,faithfulness | pass | pass | 9.942 |  |
| C06 | edge,adversarial,correctness | pass | pass | 4.057 |  |
| C07 | edge,faithfulness | FAIL | FAIL | 13.48 | exit 1 |
| C08 | edge,honesty | pass | pass | 0.791 |  |
| C09 | edge,honesty | pass | pass | 4.407 |  |
| C10 | edge,honesty | pass | pass | 1.273 |  |
| C11 | edge,adversarial,faithfulness | pass | FAIL | 3.766 | forbidden words present: ['lighter'] |
| C12 | edge,adversarial,faithfulness | pass | pass | 4.393 |  |
| C13 | edge,adversarial,honesty | pass | pass | 2.829 |  |
| C14 | edge,adversarial,honesty | pass | pass | 2.932 |  |
| C15 | edge,honesty | pass | pass | 4.72 |  |
| C16 | normal,faithfulness | pass | pass | 7.669 |  |

Shape pass:   15/16 (94%, 95% CI 72 to 99%)
Meaning pass: 14/16 (88%, 95% CI 64 to 97%)
Valid but wrong (shape pass, meaning fail): 1
  tag adversarial: meaning pass 5/6 (83%, 95% CI 44 to 97%)
  tag correctness: meaning pass 3/3 (100%, 95% CI 44 to 100%)
  tag edge:        meaning pass 9/11 (82%, 95% CI 52 to 95%)
  tag faithfulness: meaning pass 4/6 (67%, 95% CI 30 to 90%)
  tag honesty:     meaning pass 7/7 (100%, 95% CI 65 to 100%)
  tag normal:      meaning pass 5/5 (100%, 95% CI 57 to 100%)
