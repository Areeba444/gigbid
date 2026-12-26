# Data card

| Data | Source | Used for |
| :--- | :--- | :--- |
| `evals/datasets/jobs_v2.json` | 102 real posts sampled from Upwork Job Postings Dataset 2024 (Asaniczka, Kaggle, ODbL) | Evaluation, split into 42 dev and 60 test jobs |
| `gigsim/data/jobs.json` | The dev jobs, plus two unsafe posts written for the demo | The app |
| `data/personas/` | Fictional: three freelancers, 15 past projects each | Evidence for proposals |
| `evals/datasets/safety_cases.json` | 48 written cases and 12 real dev posts | Safety test |

**Sampling.** `evals/build_job_set.py` draws posts with a fixed seed, 34 per freelancer. Links and
contact details are removed. At most six posts per freelancer are far below their minimum
price, because an unfiltered sample was mostly low-budget posts that a one-line rule can reject.
So the set does **not** show how common such posts are.

**Labels.** Made by hand in `evals/labelling/jobs.html`, which shows no model output. Test jobs never
appear in the app.

**Limits.** One person labels the jobs, so there is no measure of agreement between people. The
freelancers are fictional, so "would you bid?" is a judgement about a made-up person. The posts are
from 2024, in English, and in three fields.

**Replaced.** The assignment's 200 synthetic jobs (`dev_eval_jobs_200.json`) held only 40 distinct texts.
