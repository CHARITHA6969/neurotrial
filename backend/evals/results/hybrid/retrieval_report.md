# Retrieval eval: hybrid retriever

23 answerable cases, top-5 retrieval over 8 synthetic documents.

| Metric | Mean | 95% CI |
|---|---|---|
| evidence_recall | 1.00 | 1.00-1.00 |
| hit_at_1 | 0.83 | 0.65-0.96 |
| mrr | 0.90 | 0.80-0.98 |
| context_precision | 0.87 | 0.77-0.95 |

## By question type

| Type | evidence_recall | hit_at_1 | mrr | context_precision |
|---|---|---|---|---|
| distractor | 1.00 | 1.00 | 1.00 | 1.00 |
| lookup | 1.00 | 1.00 | 1.00 | 1.00 |
| multi_doc | 1.00 | 0.75 | 0.88 | 0.77 |
| paraphrase | 1.00 | 0.40 | 0.65 | 0.60 |

## Per case

| Case | Type | Recall | MRR | Top-ranked source |
|---|---|---|---|---|
| lookup-01 | lookup | 1.00 | 1.00 | arc201_velorastat_phase2.md |
| lookup-02 | lookup | 1.00 | 1.00 | arc305_velorastat_phase3.md |
| lookup-03 | lookup | 1.00 | 1.00 | arc305_velorastat_phase3.md |
| lookup-04 | lookup | 1.00 | 1.00 | pdx12_tremalin_parkinsons.md |
| lookup-05 | lookup | 1.00 | 1.00 | msr44_neuravex_ms.md |
| lookup-06 | lookup | 1.00 | 1.00 | epl7_calvaxin_epilepsy.md |
| lookup-07 | lookup | 1.00 | 1.00 | mig90_pentrelix_migraine.md |
| lookup-08 | lookup | 1.00 | 1.00 | als3_sotarimod_als.md |
| lookup-09 | lookup | 1.00 | 1.00 | sop_safety_monitoring.md |
| lookup-10 | lookup | 1.00 | 1.00 | sop_safety_monitoring.md |
| lookup-11 | lookup | 1.00 | 1.00 | msr44_neuravex_ms.md |
| lookup-12 | lookup | 1.00 | 1.00 | epl7_calvaxin_epilepsy.md |
| para-01 | paraphrase | 1.00 | 0.50 | arc201_velorastat_phase2.md |
| para-02 | paraphrase | 1.00 | 1.00 | pdx12_tremalin_parkinsons.md |
| para-03 | paraphrase | 1.00 | 0.25 | epl7_calvaxin_epilepsy.md |
| para-04 | paraphrase | 1.00 | 1.00 | msr44_neuravex_ms.md |
| para-05 | paraphrase | 1.00 | 0.50 | pdx12_tremalin_parkinsons.md |
| multi-01 | multi_doc | 1.00 | 1.00 | arc305_velorastat_phase3.md |
| multi-02 | multi_doc | 1.00 | 0.50 | arc201_velorastat_phase2.md |
| multi-03 | multi_doc | 1.00 | 1.00 | als3_sotarimod_als.md |
| multi-04 | multi_doc | 1.00 | 1.00 | als3_sotarimod_als.md |
| distract-01 | distractor | 1.00 | 1.00 | arc201_velorastat_phase2.md |
| distract-02 | distractor | 1.00 | 1.00 | arc305_velorastat_phase3.md |
