# Unicorn Car Finder

**A FIN 471 project in AI context engineering by Brock, Drew and Lucas.** Used-car shoppers often enter the same filters on every site. Here, a buyer describes what they need and what they can spend. The app remembers those details and uses the latest ones each time it compares vehicles.

In the presentation, one dealer has a **$10,000 AWD SUV**. Claire wants an SUV for the mountains and has a $10,000 budget. Dan has $80,000 and wants a truck. Claire is the more promising match because the SUV fits both her intended use and her budget.

[Classroom presentation (PDF)](docs/classroom-presentation.pdf) · [One-page executive summary (PDF)](docs/executive-summary.pdf) · [Try the buyer app](https://unicorn-car-hunt.onrender.com/join)

## DEMOS

- **[Mobile buyer](https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/unicorn-car-finder-demo.mp4)** (1:15). Larry describes his farm work, reviews his saved profile and finds a Ford F-150.
- **[Databricks context prompts](https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/databricks-context-prompts.mp4)** (1:08). Lower the buyer’s budget and see the recommendation change for the same Subaru.
- **[Dealership dashboard](https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/dealership-dashboard.mp4)** (0:44). Pick one vehicle, rank the buyers and open a row to see why it matched.

<p>
  <a href="media/mobile-home.png"><img src="media/mobile-home.png" width="23%" alt="First-name prompt and existing-buyer lookup"></a>
  <a href="media/buyer-request.jpg"><img src="media/buyer-request.jpg" width="23%" alt="Larry describes hauling bales and his down payment"></a>
  <a href="media/returning-buyer-profile.png"><img src="media/returning-buyer-profile.png" width="23%" alt="Larry’s saved truck preference, inferred cargo needs and down payment"></a>
  <a href="media/walkthrough-match.jpg"><img src="media/walkthrough-match.jpg" width="23%" alt="Larry’s top match, a 2014 Ford F-150"></a>
</p>

## How the project meets the FIN 471 criteria

| Grading criterion | What the team demonstrated |
| --- | --- |
| **FinTech idea and innovation (40 pts)** | The slides connect used-car shopping to the “market for lemons.” A seller may know more about a car’s condition than a buyer. Buyer context helps answer a different part of the purchase decision. Does the car suit the buyer, and does it fit their budget? Condition still needs independent verification. [Presentation, slides 3–5 and 10–14](docs/classroom-presentation.pdf) |
| **Prototype development and functionality (90 pts)** | A buyer can join by phone, describe their needs, return to a saved profile and find their top match. A presenter can rank buyers for one listing and record a simulated sale that removes it from the lot. [Buyer app](https://unicorn-car-hunt.onrender.com/join) · [Classroom dashboard](https://unicorn-car-hunt.onrender.com/dashboard) |
| **Testing, validation and feasibility (50 pts)** | The same Outback produced **21 holds, 8 shortlists and 1 recommendation to explore alternatives** across 30 simulated buyers. The engine and app have 37 automated tests. These results show the rules respond to different buyers. Real sales would require verified listings, ownership costs and privacy controls. [Validation and test results](#validation-and-test-results) |
| **Final presentation and communication (50 pts)** | The slides explain the buyer and seller perspectives, walk through a financing example, and use a QR code to bring the class into the working app. The three recordings let a reviewer replay each view. [Slide deck](docs/classroom-presentation.pdf) · [Demos](#demos) |
| **Teamwork, deliverables and reflection (20 pts)** | Brock, Drew and Lucas are credited in the slides. The repository includes the working code, recordings, presentation, executive summary and a reflection on what the team learned. [Executive summary](docs/executive-summary.pdf) · [Project reflection](#project-reflection) |

## What changes when the buyer shares more?

**A preference and a spending limit answer different questions.** In the mobile demo, Larry asks for a truck and volunteers a $20,000 down payment. The app saves the truck preference and marks roomy cargo space as an inference from hauling bales. A $12,700 Ford F-150 matches both known preferences. His funding status stays open until he explains how he plans to pay.

In the Databricks demo, a buyer lowers the purchase cap to **$4,000**. The **$9,500 Outback** still matches every known vehicle preference, but the recommendation changes to **Hold**.

[![Databricks decision panel showing 100% fit, a $4,000 purchase cap and a cash shortfall](media/context-prompt-preview.jpg)](media/context-prompt-preview.jpg)

**The dealer can ask the question in reverse.** Select that Outback and Larry’s fit drops to **50%**. Its roomy cargo area matches, while its wagon body differs from the truck he wants.

[![Dealer dashboard showing the selected Outback and its ranked buyers, with the criteria and funding behind each result](media/dashboard-preview.jpg)](media/dashboard-preview.jpg)

## Try it in class

- **Join or return.** Use a fictional first name. To recall a saved profile, use the same browser and select **Existing buyer on this browser**. **Find me on the dashboard** opens the buyer’s match in a new tab. [Join by phone](https://unicorn-car-hunt.onrender.com/join) · [Classroom QR code](https://unicorn-car-hunt.onrender.com/join-qr.png)
- **Compare buyers.** The default lot has 300 distinct year, make and model combinations across eight body styles. Select a listing for **Best fit buyer**, or rank budgets among buyers who want that body style. [Public dashboard](https://unicorn-car-hunt.onrender.com/dashboard) · [Example Lamborghini listing](https://unicorn-car-hunt.onrender.com/dashboard?lot=300&vehicle=17&tab=fit#inventory)
- **Run the presenter demo.** Sign in to Databricks to edit a preset prompt and compare before and after. An authorized presenter can also reduce the lot to one car after buyers join, select a buyer and confirm the sale. [Context prompts](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/) · [Presenter dashboard](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter) · [Manage records](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter/records)

## Project reflection

The hardest design choice was deciding what to remember. Larry’s phrase “haul bales” supports a tentative cargo preference. His $20,000 down payment says nothing about the maximum price he is willing to pay. Showing **2 of 2 known preferences matched** alongside the funding status lets a buyer see both what the assistant learned and what it still needs to ask.

## Technical deep dive

### How context reaches the model

Slide 14 describes context engineering as choosing what the model sees each time it responds. In this app that includes instructions, the current conversation, facts the buyer has already shared and the selected listing. If the buyer corrects a detail, the next comparison uses the revised profile. [Classroom presentation](docs/classroom-presentation.pdf)

![System instructions, short-term conversation, long-term buyer memory and retrieved vehicle data feed the context engineering process](media/context-inputs.png)

1. **Extract.** The Render gateway forwards the buyer’s message to the Databricks App. A LangGraph workflow calls Claude Sonnet 4.6 through Databricks Model Serving. The extractor receives the previous profile and current message, then proposes field updates. [Agent workflow](Unicorn_Car_Hunt_Free_Hosting/native/agent.py)
2. **Validate and persist.** Python checks allowed fields and values. Explicit corrections override older values. Qualitative estimates retain an inferred label. Volunteered details that do not fit a field are stored in the profile’s `volunteered_context` list. Lakebase stores both conversation checkpoints and longer-lived buyer memory, so a returning buyer can start a fresh thread with their saved profile. [Profile schema and update rules](Unicorn_Car_Hunt_Free_Hosting/native/context_profile.py)
3. **Rank and explain.** Python evaluates available listings against the profile or buyers against a selected listing. The dashboard exposes the criteria, funding status and resulting action. A confirmed sale updates the buyer’s profile and marks the listing sold in one database transaction. [Rankings](Unicorn_Car_Hunt_Free_Hosting/native/presenter.py) · [Sale transaction](Unicorn_Car_Hunt_Free_Hosting/native/sales.py)

### How fit and affordability are calculated

The engine checks body style, drivetrain, fuel, transmission, minimum seats, cargo space, maximum mileage and minimum fuel economy. Fit is the share of **known** preferences the vehicle matches. With no known preferences, the result is **Unknown**.

| Same $9,500 AWD Outback | Fit | Funding | Recommendation |
| --- | --- | --- | --- |
| Buyer has shared no vehicle preferences or budget | Unknown | Unknown | Clarify context |
| Buyer wants AWD and at least five seats, with $12,000 in cash and a $12,000 purchase cap | 100% (2 of 2) | Cash covers asking price | Shortlist / verify |
| Same preferences, with cash and cap both reduced to $7,000 | 100% (2 of 2) | $2,500 short | Hold |

For financing, the engine calculates a monthly payment from the asking price, down payment, APR and term, then compares it with the buyer’s stated monthly limit. In the presentation, a $10,000 loan at 11% for 60 months costs about $217 per month. The estimate excludes taxes, fees, insurance and repairs. [Presentation, slides 17–19](docs/classroom-presentation.pdf) · [Decision engine](Unicorn_Car_Hunt_Free_Hosting/native/engine.py)

### Deployment requirements

| Component | Required resources and access |
| --- | --- |
| Public student gateway | A Render Python web service running FastAPI and Uvicorn. A dedicated Databricks OAuth machine-to-machine service principal needs **CAN USE** on the backend app. Set `UNICORN_APP_URL`, `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` in the hosting environment, with `DATABRICKS_AUTH_TYPE=oauth-m2m`. Students join without a Databricks account. |
| Databricks Apps runtime | The native FastAPI service runs the chat, LangGraph workflow and presenter routes. Bind serving resources as `model` and `embedding`. Configure authorized human presenters with `UNICORN_PRESENTER_IDS` and a persistent `UNICORN_SESSION_SECRET` to retain signed sessions across restarts. |
| Claude and embedding APIs | The app principal needs **CAN QUERY** on both serving endpoints. The project config selects Claude Sonnet 4.6 and `databricks-gte-large-en` with 1,024-dimensional embeddings. `ChatDatabricks` calls Claude using the app’s Databricks identity. |
| Lakebase memory | A Lakebase Autoscaling project and branch, mapped as the `postgres` resource with **CAN CONNECT AND CREATE**. In the `unicorn_memory` schema, `AsyncCheckpointSaver` stores thread history and `AsyncDatabricksStore` stores buyer-scoped memory. |
| Vehicle data and scoring | The bundled catalog, model-photo credits and Python engine support local inventory tools and deterministic scoring. The deployment guide also describes optional Unity Catalog inventory tools and MLflow tracing. |

[Deployment guide](Unicorn_Car_Hunt_Free_Hosting/README.md) · [App resource bindings](Unicorn_Car_Hunt_Free_Hosting/native/app.yaml) · [Model configuration](Unicorn_Car_Hunt_Free_Hosting/native/agent_config.yaml) · [Native dependencies](Unicorn_Car_Hunt_Free_Hosting/native/requirements.txt) · [Gateway dependencies](Unicorn_Car_Hunt_Free_Hosting/gateway/requirements.txt)

### What a Claude request costs

**About $0.02 for one illustrative model request.** At Anthropic’s standard Sonnet 4.6 API rates, 4,000 uncached input tokens cost $0.012 and 500 output tokens cost $0.0075. Together they cost **$0.0195**. The app calls the Databricks-hosted endpoint, where billing follows the workspace’s serving rates. A chat turn calls the extractor and response model and may call the model again after a tool returns. Dashboard ranking runs in Python. Actual session cost depends on call count, tokens, embeddings, hosting and Lakebase usage. [Anthropic Sonnet 4.6 pricing](https://platform.claude.com/docs/en/models/sonnet-4-6/overview) · [Databricks Model Serving pricing](https://www.databricks.com/product/pricing/proprietary-foundation-model-serving)

### Original design and implementation choices

The original marketplace comparison explains why the project starts with the buyer. It also sketches continuous discovery as a future direction. The classroom implementation evaluates its simulated inventory when a buyer or presenter requests a match.

![Project concept comparing marketplace filters with persistent buyer context, purchase readiness and personal value](media/marketplace-comparison.png)

| Original decision flow | Original hosting proposal |
| --- | --- |
| [![Design sketch connecting model serving, context, Lakebase and simulated listings to a deterministic decision engine](media/decision-design.png)](media/decision-design.png) | [![Proposed classroom hosting diagram showing QR access, a Streamlit frontend and Databricks services](media/hosting-proposal.png)](media/hosting-proposal.png) |

The delivered app uses the decision engine shown on the left. The team implemented the public QR entry point with Render and FastAPI, enabled Lakebase persistence and bundled the inventory with the app. The deployment requirements above describe the running design.

### Validation and test results

- **Reproducible results.** The 30-buyer cohort holds the vehicle constant and varies preferences and finances. The 11 engine tests and 26 application tests cover missing information, financial constraints, profile updates, same-browser recovery, inventory uniqueness, ranking and presenter access. [Cohort data](Unicorn_Car_Hunt_Free_Hosting/native/simulated_buyers.csv) · [Engine tests](Unicorn_Car_Hunt_Free_Hosting/native/test_engine.py) · [Application tests](Unicorn_Car_Hunt_Free_Hosting/tests/)
- **Classroom checks.** A same-browser lookup restored AWD and a $12,000 budget after refresh. Changing the lot from 300 vehicles to one preserved the buyer count. Selecting another listing updated fit, and shuffling preserved the ranking tab.
- **Inventory and limits.** The simulated lot supports 1–1,000 listings with stable IDs. Prices in the default lot average $25,466, with a median of $22,000. A real pilot would need actual asking prices, inspections, consent and retention rules, checks for biased inferences, and measured service cost and latency under load. The classroom prototype uses fictional details and makes no credit decisions. [Vehicle catalog](Unicorn_Car_Hunt_Free_Hosting/native/dealer_catalog.csv)

Run both suites from the repository root with the project dependencies installed.

```bash
python -m unittest discover -s Unicorn_Car_Hunt_Free_Hosting/tests
(cd Unicorn_Car_Hunt_Free_Hosting/native && python -m unittest test_engine)
```

**Credits and data.** The agent adapts the Databricks classroom Lakebase memory example. Development used OpenAI Codex. EPA/DOE vehicle data informed the catalog’s model years and specifications. Photos illustrate models and may recur across years. Each photo record identifies its source, creator and license. [FuelEconomy.gov data](https://www.fueleconomy.gov/feg/download.shtml) · [Photo credits](Unicorn_Car_Hunt_Free_Hosting/native/dealer_photos.json)
