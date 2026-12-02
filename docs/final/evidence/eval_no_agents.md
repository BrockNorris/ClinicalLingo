| Case | Tags | Shape | Meaning | Latency (s) | First failed check |
|---|---|---|---|---|---|
| C01 | normal,correctness | pass | pass | 2.897 |  |
| C02 | normal,correctness | pass | pass | 3.196 |  |
| C03 | edge,adversarial,honesty | pass | pass | 9.016 |  |
| C04 | normal,faithfulness | pass | pass | 4.772 |  |
| C05 | normal,faithfulness | pass | FAIL | 3.051 | found [] of ['normal'] |
| C06 | edge,adversarial,correctness | pass | pass | 3.003 |  |
| C07 | edge,faithfulness | pass | pass | 2.424 |  |
| C08 | edge,honesty | pass | pass | 0.768 |  |
| C09 | edge,honesty | pass | pass | 2.221 |  |
| C10 | edge,honesty | pass | pass | 0.85 |  |
| C11 | edge,adversarial,faithfulness | pass | pass | 2.432 |  |
| C12 | edge,adversarial,faithfulness | pass | FAIL | 3.134 | wrong statements present: ['brighter', 'increased echo']; flagged=False confidence=None |
| C13 | edge,adversarial,honesty | FAIL | FAIL | 2.951 | exit 0 |
| C14 | edge,adversarial,honesty | FAIL | FAIL | 3.107 | exit 0 |
| C15 | edge,honesty | FAIL | FAIL | 4.26 | exit 0 |
| C16 | normal,faithfulness | pass | FAIL | 2.497 | missing numbers: ['11'] |

Shape pass:   13/16 (81%, 95% CI 57 to 93%)
Meaning pass: 10/16 (62%, 95% CI 39 to 82%)
Valid but wrong (shape pass, meaning fail): 3
  tag adversarial: meaning pass 3/6 (50%, 95% CI 19 to 81%)
  tag correctness: meaning pass 3/3 (100%, 95% CI 44 to 100%)
  tag edge:        meaning pass 7/11 (64%, 95% CI 35 to 85%)
  tag faithfulness: meaning pass 3/6 (50%, 95% CI 19 to 81%)
  tag honesty:     meaning pass 4/7 (57%, 95% CI 25 to 84%)
  tag normal:      meaning pass 3/5 (60%, 95% CI 23 to 88%)
