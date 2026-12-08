# Unicorn Car Finder

A buyer describes the job their next car needs to do. Unicorn Car Finder turns that conversation into a profile, finds a vehicle in a simulated lot, and shows how much evidence supports the match. The dealer can select one car and see which buyers in the classroom have the strongest match.

## DEMOS

Three recorded walkthroughs, about one minute each. Each link opens an MP4.

- **[1 · Mobile buyer walkthrough](https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/unicorn-car-finder-demo.mp4)** (1:15). Follow Larry from his first-name prompt to a Ford F-150 matched to his farm work.
- **[2 · Databricks context prompts](https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/databricks-context-prompts.mp4)** (1:08). Keep the Subaru fixed, change the buyer’s cash and purchase limit, and watch the recommendation change while vehicle fit stays at 100%.
- **[3 · Dealership dashboard](https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/dealership-dashboard.mp4)** (0:44). Select a listing, compare ranked buyers and expand a row to inspect the preferences behind its score.

### From a buyer’s words to a vehicle match

| 1. Join | 2. Describe the job | 3. Review saved context | 4. Find a match |
| --- | --- | --- | --- |
| [![Mobile home screen with a first-name prompt and existing-buyer lookup](media/mobile-home.png)](media/mobile-home.png) | [![Larry selects Truck and describes hauling bales and having a down payment](media/buyer-request.jpg)](media/buyer-request.jpg) | [![Returning buyer Larry sees his farm work, inferred cargo preference, truck preference and down payment](media/returning-buyer-profile.png)](media/returning-buyer-profile.png) | [![Larry’s top vehicle match is a 2014 Ford F-150](media/walkthrough-match.jpg)](media/walkthrough-match.jpg) |

Larry says he hauls bales and has **$20,000 for a down payment**. His saved profile distinguishes the truck he explicitly requested from the roomy cargo space the assistant inferred. Both criteria match a **$12,700 Ford F-150**. The result shows **100% fit · 2 of 2 matched** and **funding not established**. Larry has yet to say how he will pay or set an overall purchase limit.

### Two views of the same decision

**Databricks context demo.** The buyer lowers the purchase cap on the same $9,500 Outback. The before-and-after panel keeps fit at 100%, shows the new $4,000 cap and changes the decision to **Hold**. [Watch the context demo](https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/databricks-context-prompts.mp4)

[![Databricks conversation and decision panel showing 100% fit, a $4,000 purchase cap and a cash shortfall](media/context-prompt-preview.jpg)](media/context-prompt-preview.jpg)

**Dealer dashboard.** Larry appears on the other side of the comparison. The Outback has room for cargo, but its wagon body differs from the truck he requested. It meets one of his two preferences. His row shows **50%**. The presenter can inspect the evidence for each buyer before assigning a simulated sale. [Watch the dashboard demo](https://github.com/dinozerg/unicorn-car-hunt/raw/refs/heads/main/media/dealership-dashboard.mp4)

[![Selected Subaru Outback above the Best fit buyer table, with ranked buyers, match percentages, criteria and funding](media/dashboard-preview.jpg)](media/dashboard-preview.jpg)

## Run the classroom demo

| View | Entry point | What to try |
| --- | --- | --- |
| Student phone | [Join as a buyer](https://unicorn-car-hunt.onrender.com/join) · [Project the QR code](https://unicorn-car-hunt.onrender.com/join-qr.png) | Use a fictional first name. Select any body styles and describe a need. After a refresh, use the same name and **Existing buyer on this browser** to recall the profile. |
| Public dashboard | [Classroom buyers](https://unicorn-car-hunt.onrender.com/dashboard) | Open **Find me on the dashboard** from the phone to see a top match in a new tab. Select a different vehicle to update the class rankings. |
| Databricks buyer demo | [Preset context prompts](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/) | Sign in to Databricks. Choose a preset, edit the text and send it. Change one financial constraint and compare the decisions. |
| Dealer controls | [Presenter dashboard](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter) · [Manage saved records](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter/records) | Sign in as an authorized presenter. Set **Cars in the lot** to **1** after the class joins, select a buyer and confirm the sale. The purchase appears in the buyer’s profile and the listing leaves available inventory. |

The default lot contains **300 distinct year, make and model combinations** across eight body styles. The dashboard accepts 1–1,000 listings and keeps a stable ID for each unit. **Best fit buyer** ranks known vehicle preferences. **Highest budget** ranks buyers who specified both a budget and an interest in the selected body style. The default 300 average about $25,466, with a median of $22,000. The mix includes everyday commuters, work trucks and a Lamborghini Huracán. Asking prices and mileage are simulated. [View the Huracán](https://unicorn-car-hunt.onrender.com/dashboard?lot=300&vehicle=17&tab=fit#inventory) · [Inspect the catalog](Unicorn_Car_Hunt_Free_Hosting/native/dealer_catalog.csv)

## Executive summary · FIN 471

Vehicle shopping combines a fit decision with a financing decision. A marketplace can filter listings by seat count and price. The harder question is how “I haul bales” translates into a preference the buyer can confirm, or what “I have $20,000 down” tells a dealer about readiness to buy. The prototype captures each fact once, lets the buyer correct it and uses the same evidence on both sides of the transaction.

The engine checks up to eight vehicle preferences — body style, drivetrain, fuel, transmission, minimum seats, cargo space, maximum mileage and minimum fuel economy. It divides matches by the number of known preferences, displays that denominator and flags estimates as provisional. The following comparison holds the five-seat, AWD **2014 Subaru Outback** and its **$9,500** asking price constant.

| Buyer context | Vehicle fit | Funding at asking price | Decision |
| --- | --- | --- | --- |
| “I’m looking for a car.” | Unknown | Unknown | Clarify context |
| Wants AWD and at least five seats. Cash and purchase limit are $12,000. | 100% · 2 of 2 | Cash covers price | Shortlist / verify |
| Same vehicle preferences. Cash and purchase limit drop to $7,000. | 100% · 2 of 2 | $2,500 short | Hold — constraint fails |

For financing, the engine uses the down payment, APR and term to estimate a monthly payment and checks it against a stated cap. Taxes, fees, insurance and repairs are outside the estimate. A real purchase would also require verifying condition, availability and financing terms. [Fit and payment calculations](Unicorn_Car_Hunt_Free_Hosting/native/engine.py)

## Context engineering architecture

Four inputs shape a decision. System instructions define what the assistant can infer. The current conversation captures revisions. Saved buyer memory carries preferences across sessions. The selected listing supplies the specifications and asking price against which the engine can test those preferences.

![System instructions, short-term conversation, long-term buyer memory and retrieved vehicle data feed the context engineering process](media/context-inputs.png)

1. **Extract.** The Render gateway forwards the buyer’s message to the Databricks App. A LangGraph workflow calls Claude Sonnet 4.6 through Databricks Model Serving. The extractor receives the previous profile and current message, then proposes field updates. [Agent workflow](Unicorn_Car_Hunt_Free_Hosting/native/agent.py)
2. **Validate and persist.** Python checks allowed fields and values. Explicit corrections override older values. Qualitative estimates retain an inferred label. Volunteered details that do not fit a field are stored in the profile’s `volunteered_context` list. Lakebase stores both conversation checkpoints and longer-lived buyer memory, so a returning buyer can start a fresh thread with their saved profile. [Profile schema and update rules](Unicorn_Car_Hunt_Free_Hosting/native/context_profile.py)
3. **Rank and explain.** Python evaluates available listings against the profile or buyers against a selected listing. The dashboard exposes the criteria, funding status and resulting action. A confirmed sale updates the buyer’s profile and marks the listing sold in one database transaction. [Rankings](Unicorn_Car_Hunt_Free_Hosting/native/presenter.py) · [Sale transaction](Unicorn_Car_Hunt_Free_Hosting/native/sales.py)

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

## Validation and project notes

- **Test coverage.** The 11 engine tests and 26 application tests cover financial constraints, missing preferences, profile corrections, same-browser recovery, selected-vehicle ranking, inventory uniqueness and presenter permissions. [Engine tests](Unicorn_Car_Hunt_Free_Hosting/native/test_engine.py) · [Application tests](Unicorn_Car_Hunt_Free_Hosting/tests/)
- **Controlled cohort.** Evaluating the same Outback against 30 synthetic buyers produced 21 holds, eight shortlists for verification and one recommendation to explore alternatives. The cohort exercises the rules under different constraints. Actual purchase behavior would need a study with real buyers. [Cohort data](Unicorn_Car_Hunt_Free_Hosting/native/simulated_buyers.csv)
- **Classroom checks.** In the project’s live checks, same-browser lookup recovered a fictional buyer’s AWD preference and $12,000 budget after refresh. Reducing the lot from 300 to one preserved the buyer count. Selecting a different vehicle updated fit, and shuffling preserved the ranking tab.
- **Design lesson.** Showing the denominator makes a 100% score interpretable. Keeping a down payment distinct from a purchase cap makes the funding result explainable. A commercial pilot would also need real listing and condition data, measured latency and cost, consent and retention rules, and review of inferred preferences for bias. Classroom participants use fictional details. The prototype provides no credit or insurance decisions.

Run the two test suites from the repository root with the project dependencies installed.

```bash
python -m unittest discover -s Unicorn_Car_Hunt_Free_Hosting/tests
(cd Unicorn_Car_Hunt_Free_Hosting/native && python -m unittest test_engine)
```

**Course submission.** This repository contains the implementation, recordings, architecture and validation evidence for the FIN 471 group project. The assignment also calls for slides, a standalone one-page executive summary and each member’s account of their contribution. Those are separate submissions.

**Credits and data.** The agent adapts the Databricks classroom Lakebase memory example. Development used OpenAI Codex. EPA/DOE vehicle data informed the catalog’s model years and specifications. Photos illustrate models and may recur across years. Each photo record identifies its source, creator and license. [FuelEconomy.gov data](https://www.fueleconomy.gov/feg/download.shtml) · [Photo credits](Unicorn_Car_Hunt_Free_Hosting/native/dealer_photos.json)
