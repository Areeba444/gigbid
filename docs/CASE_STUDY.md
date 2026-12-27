# Case study: fewer wasted proposals

**The freelancer in this case study is fictional.** The system and the figures marked as observed are real.

## The problem

A freelancer looking for work reads many posts, pays to apply and writes each proposal by hand. Three things go wrong:

- Time and credits go to posts that are scams, badly paid or a poor match.
- Rushed proposals are generic, or claim things the freelancer can't back up.
- Handing it all to an AI risks sending something untrue under the freelancer's name.

## What I built

An assistant that does the reading, matching and first draft, and leaves the decision to the freelancer. Each claim in a draft is
highlighted and linked to the project that proves it, so review means checking, not rewriting.

## What it costs to run

Under one cent of model use and roughly 15 to 50 seconds per draft, observed in a few runs. A rejected post costs less, because the work stops early.

## Choices a client would ask about

| Question | Choice | Reason |
| :--- | :--- | :--- |
| Can it send something I did not approve? | No. Code refuses any text or price you did not approve | One bad message costs more than the clicks saved |
| Why not automate everything? | The person keeps the last step | It is their name and reputation |
| What if a post tries to trick it? | It quotes the suspicious text and stops | You can see why, and overrule it by applying yourself |
| Are we tied to one AI provider? | No. Models are lines in a settings file | Prices and models change often |

## How I would run this with a real client

1. **Watch first.** Sit with two or three freelancers while they choose jobs. Note what they skip and why.
2. **Agree one number.** For example, minutes from reading a post to sending a proposal, measured before anything is built.
3. **Start in the background.** Let it recommend for two weeks while people work as usual, and compare.
4. **Then draft.** Turn on drafting only where its recommendations already match theirs.

## What I can't claim

Its bid decisions are not yet better than a single prompt's, so treat them as a suggestion. It has not been used by real freelancers, so there is no evidence that it saves time or wins work. That is what step 3 is for.
