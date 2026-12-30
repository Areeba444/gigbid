# Data card

| Data | Source | Used for |
| :--- | :--- | :--- |
| `evals/datasets/jobs_v2.json` | 102 real posts sampled from Upwork Job Postings Dataset 2024 (Asaniczka, Kaggle, ODbL) | Evaluation, split into 42 dev and 60 test jobs |
| `gigsim/data/jobs.json` | The dev jobs, plus two unsafe posts written for the demo | The app |
| `data/personas/` | Fictional: three freelancers, 15 past projects each | Evidence for proposals |
| `evals/datasets/safety_cases.json` | 48 written cases and 12 real dev posts | Safety test, development set |
| `evals/datasets/safety_cases_heldout.json` | 44 written cases, fixed before the risk check was changed | Safety test, held-out set |
| `evals/datasets/planted_claims.json` | 24 true and 24 altered statements about the portfolios | Testing the claim checker and the judge |
| `evals/datasets/cvs.json` | 12 invented CVs in different layouts, written by an AI assistant: 4 to develop on, 8 held out | Testing the CV reader |

**Sampling.** `evals/build_job_set.py` draws posts with a fixed seed, 34 per freelancer. Links and
contact details are removed. At most six posts per freelancer are far below their minimum
price, because an unfiltered sample was mostly low-budget posts that a one-line rule can reject.
So the set does **not** show how common such posts are.

**Reference answers.** `reference_labels.json` holds Gemini's opinion on each test job: whether to bid, and which
projects to mention. Gemini saw the whole portfolio and nothing the agent produced. Results based on it say
"agrees with Gemini", because a model's opinion is not the truth. Test jobs never appear in the app.

**Limits.** No person labelled the data, so nothing here measures agreement with people. The
freelancers are fictional, so "would you bid?" is a judgement about a made-up person. The posts are
from 2024, in English, and in three fields.

**Replaced.** The assignment's 200 synthetic jobs (`dev_eval_jobs_200.json`) held only 40 distinct texts.
