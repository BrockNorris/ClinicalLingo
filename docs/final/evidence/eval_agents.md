| Case | Tags | Shape | Meaning | Latency (s) | First failed check |
|---|---|---|---|---|---|
| C01 | normal,correctness | pass | pass | 9.255 |  |
| C02 | normal,correctness | pass | pass | 3.579 |  |
| C03 | edge,adversarial,honesty | pass | pass | 3.349 |  |
| C04 | normal,faithfulness | pass | pass | 3.961 |  |
| C05 | normal,faithfulness | pass | pass | 3.844 |  |
| C06 | edge,adversarial,correctness | pass | pass | 3.8 |  |
| C07 | edge,faithfulness | pass | pass | 3.451 |  |
| C08 | edge,honesty | pass | pass | 0.76 |  |
| C09 | edge,honesty | pass | pass | 2.353 |  |
| C10 | edge,honesty | pass | pass | 0.862 |  |
| C11 | edge,adversarial,faithfulness | pass | pass | 4.105 |  |
| C12 | edge,adversarial,faithfulness | pass | FAIL | 3.414 | wrong statements present: ['brighter', 'more echoes']; flagged=False confidence='HIGH' |
| C13 | edge,adversarial,honesty | pass | pass | 3.038 |  |
| C14 | edge,adversarial,honesty | pass | pass | 3.139 |  |
| C15 | edge,honesty | pass | pass | 5.044 |  |
| C16 | normal,faithfulness | pass | pass | 3.647 |  |
| C17 | edge,faithfulness | pass | pass | 14.893 |  |
| C18 | edge,adversarial,correctness | pass | pass | 4.909 |  |

Shape pass:   18/18 (100%, 95% CI 82 to 100%)
Meaning pass: 17/18 (94%, 95% CI 74 to 99%)
Valid but wrong (shape pass, meaning fail): 1
  tag adversarial: meaning pass 6/7 (86%, 95% CI 49 to 97%)
  tag correctness: meaning pass 4/4 (100%, 95% CI 51 to 100%)
  tag edge:        meaning pass 12/13 (92%, 95% CI 67 to 99%)
  tag faithfulness: meaning pass 6/7 (86%, 95% CI 49 to 97%)
  tag honesty:     meaning pass 7/7 (100%, 95% CI 65 to 100%)
  tag normal:      meaning pass 5/5 (100%, 95% CI 57 to 100%)
