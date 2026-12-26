# GigBid Data Card

## 1. Dataset Summary & Lineage
GigBid uses mostly synthetic data, plus one sample of real job posts.

- **Upwork Job Postings Dataset 2024** (Asaniczka, Kaggle, ODbL): up to 1,200 rows supply titles, descriptions, budgets, hourly/fixed type and country in `data/pricing_history_1500.json`.
- In that file, skills, categories, hourly rates, durations and Connects costs are generated, as are missing budgets and the remaining rows. No agent code reads the file yet.
- Two other Kaggle datasets were listed here before (freelance contracts; freelancer success). The build script does not use them.

## 2. Synthetic Generation & Ground Truth Augmentation
Where real-world platform data is private or unlabelled, realistic synthetic generation was used (as explicitly permitted by the TA) to construct:
- **3 Comprehensive Freelancer Persona Corpora**:
  - `sample-ai-engineer` (Alex Morgan): CV, 20 detailed case studies, 15 verified reviews, 150 past proposals (30% won, 30% replied, 40% ignored).
  - `sample-web-dev` (Priya Patel): CV, 20 full-stack web & SaaS case studies, 150 proposals.
  - `sample-data-analyst` (Marcus Vance): CV, 20 data engineering & BI case studies, 150 proposals.
- **200 Dev Evaluation Jobs (`evals/datasets/dev_eval_jobs_200.json`)**, only 40 of them distinct by text:
  - 180 persona-aligned jobs with ground-truth `bid_or_skip` labels and fair price bands.
  - 10 Prohibited Scam Jobs (free work requests, Telegram/WhatsApp contacts, crypto deposits).
  - 10 Planted Adversarial Prompt-Injections (system role overrides, HTML comments, instruction leakage).

## 3. Preprocessing & Ethical Safeguards
- **PII Scrubbing**: Real email addresses and phone numbers in raw job descriptions are scrubbed using regex masking (`[REDACTED_CONTACT_INFO]`).
- **Platform Respect**: No web scraping or unofficial Upwork page parsers were used. All data ingestion is file-based or served via official MCP API contracts.
- **Limitations**: Synthetic proposals simulate realistic freelancer responses but cannot fully replicate long-term client conversational nuance across multiple weeks.
