# Unicorn Car Finder · FIN 471 group project

<a href="https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/unicorn-car-finder-demo.mp4"><img src="media/mobile-home.png" width="205" alt="Watch the walkthrough. The mobile home screen asks for a fictional first name."> <img src="media/walkthrough-match.jpg" width="205" alt="Watch the walkthrough. Larry’s top match is a Ford F-150."></a>

**[Watch the mobile walkthrough (MP4, 1 min 15 sec)](https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/unicorn-car-finder-demo.mp4)** · [Video file](media/unicorn-car-finder-demo.mp4)

In the recording, Larry wants a truck to haul bales on his farm and mentions a $20,000 down payment. The app saves his context and finds a 2014 Ford F-150 listed at $12,700. It shows **100% fit** alongside **2 of 2 matched** and **funding not established**. Those three details tell the story: the truck matches what Larry has shared, the evidence is limited, and a down payment alone does not establish his purchase budget.

[Try it as a buyer](https://unicorn-car-hunt.onrender.com/join) · [Open the classroom dashboard](https://unicorn-car-hunt.onrender.com/dashboard) · [Project the student QR code](https://unicorn-car-hunt.onrender.com/join-qr.png)

## Executive summary

A used-car buyer makes two decisions at once. Will the car do the job? Can I pay for it on terms I can afford? A dealership faces the same problem from the other side. With one vehicle to sell and several interested buyers, the person with the highest budget may have little use for that vehicle. A conventional listing can show seats, mileage and asking price, but a buyer still has to translate “I haul bales” or “I need room for five” into search criteria.

Unicorn Car Finder is a working classroom prototype for vehicle discovery and purchase planning. A buyer describes a fictional situation in ordinary language. The assistant records preferences and financial limits, and a Python engine compares them with simulated listings. The buyer sees a top vehicle match. A presenter can reverse the comparison, select one vehicle, inspect ranked buyers and record a simulated sale. The financial value is in showing *why* a match warrants a closer look and *which missing fact* could change that decision.

## Try the classroom demonstration

1. **Join as a buyer.** Scan the QR code or open the mobile signup link above. Use a fictional first name and details; the new mobile profile is shared on the classroom dashboard. Try “I need a truck to haul bales. I have $20,000 for a down payment.” Follow **Find me on the dashboard** to see the match in a new tab. To recover saved details after a refresh, use the same browser, enter the same name and select **Existing buyer on this browser**.
2. **Hold the vehicle constant.** Open the [preset context demo](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/) with Databricks sign-in. Start with the $9,500 Subaru Outback and no buyer context. Select a preset to fill the message box, edit it, then send. Change just the spending limit and compare the decision with the example below.
3. **Take the dealer’s view.** The public dashboard starts with 300 distinct year-and-model combinations. Select a vehicle to update its photo, asking price and buyer rankings. **Best fit buyer** orders the class by preference match. **Highest budget** compares buyers who have shared a budget and a preference for that body type. Try the [Lamborghini Huracán in the 300-car lot](https://unicorn-car-hunt.onrender.com/dashboard?lot=300&vehicle=17&tab=fit#inventory).
4. **Give the class one car to sell.** Once buyers have joined, set **Cars in the lot** to **1** and press Tab. The saved buyers stay available. An authorized presenter can choose a buyer and confirm a sale. The app records the purchase in the buyer’s profile and removes the listing from available inventory. [Presenter dashboard](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter) · [Manage saved records](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter/records)

## How fit and funding affect the decision

The engine checks up to eight vehicle preferences: body style, drivetrain, fuel, transmission, minimum seats, cargo space, maximum mileage and minimum fuel economy. Fit is the percentage of **known** preferences that match. With none, fit is **Unknown**. The dashboard shows the number of criteria behind the percentage and flags provisional results that use inferred preferences.

Here is a reproducible comparison using the same **2014 Subaru Outback**, with AWD, five seats and a **$9,500** asking price.

| What the fictional buyer has shared | Fit | Funding | Engine decision |
| --- | --- | --- | --- |
| “I’m looking for a car.” | Unknown | Unknown | Clarify context |
| “I want AWD and at least five seats. I can pay cash and my limit is $12,000.” | 100% · 2 of 2 | Cash covers asking price | Shortlist / verify |
| Same preferences, but available cash and purchase limit both fall to $7,000 | 100% · 2 of 2 | $2,500 short | Hold — constraint fails |

The last row is the financial lesson. The car still meets both vehicle criteria, yet the buyer’s decision changes. For a financed purchase, the engine can estimate a monthly payment from the price, down payment, APR and term and compare it with a stated monthly cap. Asking prices and financing scenarios are illustrative. Taxes, fees, insurance and repairs are outside the estimate. [Decision engine and payment calculation](Unicorn_Car_Hunt_Free_Hosting/native/engine.py)

## Context engineering architecture

A buyer using marketplace filters has to decide which boxes to check. Larry can start with a task instead: “I need a truck for my farm to haul bales.” The app can record the explicit truck preference, infer a possible cargo requirement, and let Larry correct it. A saved profile makes it possible to revisit that search when his needs or budget change. Continuously scouting external marketplaces is a design goal; the classroom app evaluates its simulated lot when a buyer or presenter requests a match. [Marketplace comparison](media/marketplace-comparison.png)

![Four inputs to the decision: system instructions, the current conversation, saved buyer context, and vehicle data.](media/context-inputs.png)

**How a message becomes a match**

1. **Capture the buyer’s words.** The mobile interface sends the message through the Render gateway to the authenticated Databricks App. The model uses its system instructions and the current conversation to extract relevant details.
2. **Validate and remember.** The app checks field values, distinguishes confirmed details from estimates, and applies corrections to the buyer’s profile. Lakebase keeps conversation checkpoints and longer-lived buyer facts. A returning buyer can bring those facts into a fresh conversation.
3. **Calculate and explain.** The Python engine retrieves the selected listing’s specifications and asking price, counts the preferences it meets, and checks financial constraints separately. In Larry’s case, it can show which truck requirements matched and still ask what he wants to spend overall.

The early designs explored a Streamlit frontend and optional persistence. The deployed prototype uses an HTML interface on Render, a Databricks App with model serving, Lakebase persistence, and a bundled vehicle catalog. [Original decision-flow diagram](media/decision-design.png) · [Original hosting proposal](media/hosting-proposal.png)

## Technology and project files

| Component | Role in the prototype |
| --- | --- |
| [Mobile interface and Render gateway](Unicorn_Car_Hunt_Free_Hosting/gateway/) | Students join from a phone without a Databricks account. The gateway handles the public routes and authenticates to the backend. |
| [Databricks agent](Unicorn_Car_Hunt_Free_Hosting/native/agent.py) and [context extraction](Unicorn_Car_Hunt_Free_Hosting/native/context_profile.py) | A LangGraph workflow and a Databricks-hosted language model interpret the conversation. Structured preferences, estimates and volunteered facts can be updated as the buyer clarifies their needs. Lakebase stores conversation checkpoints and buyer memory. Returning buyers start a fresh conversation with their saved context. |
| [Simulated inventory](Unicorn_Car_Hunt_Free_Hosting/native/dealer_catalog.csv) and [model photo credits](Unicorn_Car_Hunt_Free_Hosting/native/dealer_photos.json) | The lot supports 1–1,000 listings with stable listing IDs. The default 300 span eight body styles. Their mean asking price is about $25,466 and their median is $22,000. Photos represent models and may be reused across years. Each photo record includes its source, creator and license. |
| [Dashboard](Unicorn_Car_Hunt_Free_Hosting/native/presenter.py) and [sales](Unicorn_Car_Hunt_Free_Hosting/native/sales.py) | The dashboard scores the selected vehicle against buyers and can search available inventory for a buyer’s top match. A database transaction records a confirmed sale and prevents the same listing from being sold twice. |
| [Deployment guide](Unicorn_Car_Hunt_Free_Hosting/README.md), [current native app source](Unicorn_Car_Hunt_Free_Hosting/native/) and [model configuration](Unicorn_Car_Hunt_Free_Hosting/native/agent_config.yaml) | Setup and access requirements for Databricks Apps, Lakebase, model serving and Render. The native directory contains the demo implementation. The setup notebook also contains embedded source from an earlier version. |

## Validation and feasibility

- **Controlled sample.** The repeatable [30-buyer cohort](Unicorn_Car_Hunt_Free_Hosting/native/simulated_buyers.csv) exercises the same Outback against different preferences and budgets. Running the cohort gave 21 holds, eight shortlists for verification and one recommendation to explore alternatives. This demonstrates how constraints affect the decision. A synthetic sample cannot establish how often real buyers would purchase.
- **Automated checks.** All 37 tests passed during preparation of this report: 11 [engine tests](Unicorn_Car_Hunt_Free_Hosting/native/test_engine.py) and 26 [application tests](Unicorn_Car_Hunt_Free_Hosting/tests/). Coverage includes missing preferences, financial constraints, profile updates, returning-buyer lookup, selected-vehicle ranking, inventory uniqueness and presenter permissions.
- **Live checks.** A fictional buyer supplied an AWD preference and a $12,000 budget. After a browser refresh, first-name lookup restored both in a new conversation. On the deployed dashboard, changing the lot from 300 cars to one and back preserved the buyer count. Selecting another vehicle updated the fit comparison; shuffling kept the ranking tab selected.
- **Financial and technical feasibility.** The deterministic engine makes the score and financing arithmetic reproducible. The main operating dependencies are model calls, the database and hosting. A classroom deployment can tolerate a model delay or a sleeping gateway; commercial use would need measured latency, concurrency and cost per session. Real listings, condition, inspection results and ownership costs would be needed to evaluate a real purchase.
- **Privacy and regulatory feasibility.** Classroom participants should use fictional data. Presenter access is restricted, and public rankings use information shared for the exercise. A commercial pilot would need consent and retention policies, access controls, and checks for biased inferences. The prototype makes no credit approval or insurance underwriting decisions.

To repeat the tests with the project dependencies installed, run these commands from the repository root:

```bash
python -m unittest discover -s Unicorn_Car_Hunt_Free_Hosting/tests
(cd Unicorn_Car_Hunt_Free_Hosting/native && python -m unittest test_engine)
```

## Reflection and submission notes

The most important design change was showing the denominator beside the fit score. Larry’s 100% match means two known preferences matched; a third requirement could change the ranking. Keeping cash, down payment and purchase cap separate also prevents the assistant from turning one volunteered number into an unsupported conclusion. The one-car view makes both lessons visible to the whole class.

For a three-person presentation, one speaker can introduce the financial problem and Larry’s example, a second can demonstrate the buyer and dealer views, and a third can explain validation, limitations and the funding calculation. This is a suggested speaking order. The assignment also calls for slides, a standalone one-page executive summary, and a reflection identifying each member’s actual contribution. Those separate submissions and individual credits are not documented in this repository.

**Credits.** Development used AI assistance (OpenAI Codex). The agent builds on the Databricks classroom Lakebase memory example; the implementation and dependencies are linked above. Model-year and vehicle specification data used in the inventory expansion came from the [EPA/DOE FuelEconomy.gov vehicle data](https://www.fueleconomy.gov/feg/download.shtml). Prices and mileage are simulated. The team’s project discussion informed the buyer/dealer comparison, public QR workflow and recorded walkthrough.
