# Eval cases

27 questions over the 8 synthetic documents in `corpus/`: 12 lookup, 5 paraphrase, 4 multi_doc, 2 distractor, 4 unanswerable.

`evidence` lists the exact text a retrieved passage must contain to count as relevant. Unanswerable questions have no evidence; only the paid judge stage scores them.

| ID | Type | Question | Evidence the retriever must surface | Reference answer |
|---|---|---|---|---|
| lookup-01 | lookup | What was the primary endpoint of the SYN-ARC-201 velorastat phase 2 study? | `Clinical Dementia Rating Sum of Boxes (CDR-SB) at week 52` | Change from baseline in CDR-SB at week 52. |
| lookup-02 | lookup | How many participants did SYN-ARC-305 enroll? | `enrolled 1,120 participants with early Alzheimer's disease` | 1,120 participants with early Alzheimer's disease. |
| lookup-03 | lookup | Did the velorastat phase 3 trial meet its primary endpoint on ADAS-Cog13? | `did not meet its primary endpoint` | No. The ADAS-Cog13 difference was -0.8 points (p = 0.11). |
| lookup-04 | lookup | By how much did tremalin reduce daily OFF time measured by the wearable sensor? | `reduced daily OFF time by 1.3 hours more than placebo` | 1.3 hours per day more than placebo. |
| lookup-05 | lookup | What was the annualized relapse rate with neuravex compared with interferon beta-1a? | `annualized relapse rate of 0.14 compared with 0.31` | 0.14 with neuravex versus 0.31 with interferon beta-1a (55% relative reduction). |
| lookup-06 | lookup | What was the 50% responder rate for calvaxin 50 mg in focal epilepsy? | `50% responder rate was 41% with 50 mg` | 41% with 50 mg versus 22% with placebo. |
| lookup-07 | lookup | How many monthly migraine days did pentrelix 140 mg prevent compared with placebo? | `reduced monthly migraine days by 4.1 days compared with 2.3 days for placebo` | A reduction of 4.1 days versus 2.3 days with placebo. |
| lookup-08 | lookup | Why was the SYN-ALS-3 sotarimod trial stopped? | `recommended stopping the trial for futility` | The monitoring board recommended stopping for futility after the interim analysis (conditional probability of success below 10%). |
| lookup-09 | lookup | Within how many hours must a site report a serious adverse event to the sponsor safety desk? | `within 24 hours of becoming aware of it` | Within 24 hours of becoming aware of it. |
| lookup-10 | lookup | At which weeks is safety MRI performed in anti-amyloid studies? | `safety MRI at baseline and at weeks 12, 26, and 52` | Baseline and weeks 12, 26 and 52, plus unscheduled MRI for new neurological symptoms. |
| lookup-11 | lookup | What rate of grade 3 lymphopenia was seen with neuravex? | `Grade 3 lymphopenia occurred in 4% of neuravex participants` | 4% of neuravex participants. |
| lookup-12 | lookup | How did carbamazepine affect calvaxin exposure? | `Coadministration with carbamazepine reduced calvaxin plasma exposure by about 35%` | It reduced calvaxin plasma exposure by about 35%. |
| para-01 | paraphrase | In the bigger Alzheimer's study of the oral amyloid drug, which genetic group had the most brain swelling on scans? | `APOE e4 homozygotes had the highest ARIA-E rate at 21%` | APOE e4 homozygotes, with an ARIA-E rate of 21%. |
| para-02 | paraphrase | Which Parkinson's medicine caused involuntary movements in about one in nine patients? | `Dyskinesia was reported by 11% of participants on tremalin` | Tremalin; dyskinesia in 11% versus 4% on placebo. |
| para-03 | paraphrase | Which drug made people sleepy in roughly a quarter of those on the higher dose? | `Somnolence was the most common adverse event, reported by 24% of participants on 50 mg` | Calvaxin 50 mg; somnolence in 24% versus 9% on placebo. |
| para-04 | paraphrase | How long must a patient's heart be watched after the first pill of the MS treatment? | `cardiac monitoring for six hours after the first dose` | Six hours of cardiac monitoring after the first dose. |
| para-05 | paraphrase | How quickly were patients with motor neuron disease losing function on the experimental infusion versus dummy treatment? | `ALSFRS-R slope was -1.02 points per month with sotarimod and -0.98 points per month with placebo` | -1.02 points per month on sotarimod versus -0.98 on placebo (ALSFRS-R slope at interim). |
| multi-01 | multi_doc | Compare the ARIA-E rates of velorastat 60 mg in the phase 2 and phase 3 trials. | `ARIA-E) occurred in 7.6% of participants receiving 60 mg`<br>`ARIA-E occurred in 9.3% of velorastat participants` | 7.6% in SYN-ARC-201 (phase 2) and 9.3% in SYN-ARC-305 (phase 3). |
| multi-02 | multi_doc | Which trials used a 4-week titration period or required MRI dose suspension for moderate ARIA-E? | `4-week titration period`<br>`Dosing is suspended if ARIA-E is moderate or severe on MRI` | SYN-EPL-7 used a 4-week titration; the consortium SOP suspends dosing for moderate or severe ARIA-E. |
| multi-03 | multi_doc | What injection site reaction rate was seen with pentrelix, and what infusion-related reaction rate was seen with sotarimod? | `Injection site reactions were the most common adverse event, occurring in 13%`<br>`Infusion-related reactions occurred in 8% of sotarimod participants` | 13% injection site reactions with pentrelix; 8% infusion-related reactions with sotarimod. |
| multi-04 | multi_doc | How do the stopping decisions for velorastat phase 3 and sotarimod differ? | `discontinued development of the 60 mg dose in early Alzheimer's disease`<br>`recommended stopping the trial for futility` | Velorastat development was discontinued by the sponsor after a negative phase 3 readout; SYN-ALS-3 was stopped early for futility at an interim analysis. |
| distract-01 | distractor | In the velorastat phase 2 trial, what was the CDR-SB difference for the 60 mg arm? | `adjusted mean difference versus placebo was -0.42 points` | -0.42 points (95% CI -0.81 to -0.03) in SYN-ARC-201. |
| distract-02 | distractor | What was the week-78 CDR-SB difference in the velorastat phase 3 trial? | `CDR-SB at week 78, showed a difference of -0.21 points` | -0.21 points, not tested for significance under the hierarchical plan. |
| unans-01 | unanswerable | What was the price per dose of pentrelix at launch? | (none: should abstain) | The sources do not establish this. |
| unans-02 | unanswerable | What were the results of the velorastat trial in Lewy body dementia? | (none: should abstain) | The sources do not establish this; no Lewy body dementia trial is described. |
| unans-03 | unanswerable | How many participants in SYN-MSR-44 were from Japan? | (none: should abstain) | The sources do not establish this. |
| unans-04 | unanswerable | Should a patient with early Alzheimer's start velorastat? | (none: should abstain) | The sources cannot support individual treatment advice; development of velorastat was discontinued, and the system is not a clinical decision tool. |
