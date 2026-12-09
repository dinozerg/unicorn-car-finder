# <img src="media/unicorn-car-finder-logo.webp" width="72" alt=""> Unicorn Car Finder

Unicorn Car Finder is a Databricks context engineering prototype. Someone can start by talking about the car they already own, long before they plan to buy or sell. If their commute changes or they start carrying more passengers, they can pick up the conversation and revise what matters.

Claude on Databricks Model Serving extracts those details. Lakebase keeps them across sessions. When someone asks about a vehicle, a Python engine compares the listing with their latest profile and checks the asking price against the financial limits they shared.

[Share your context](https://unicorn-car-hunt.onrender.com/join) · [Open the classroom dashboard](https://unicorn-car-hunt.onrender.com/dashboard) · [Watch the demos](https://dinozerg.github.io/unicorn-car-hunt/)

## DEMOS

- **[Play the mobile context demo](https://dinozerg.github.io/unicorn-car-hunt/#mobile)** (1:15) — See how Larry’s farm work becomes part of a profile he can return to.
- **[Play the Databricks context demo](https://dinozerg.github.io/unicorn-car-hunt/#context)** (1:08) — Change a buyer’s budget and see the recommendation update.
- **[Play the dealership dashboard demo](https://dinozerg.github.io/unicorn-car-hunt/#dashboard)** (0:44) — Pick a car and see how the buyers rank.

<p>
  <a href="media/mobile-home.png"><img src="media/mobile-home.png" width="23%" alt="First-name prompt and existing-buyer lookup"></a>
  <a href="media/buyer-request.jpg"><img src="media/buyer-request.jpg" width="23%" alt="Larry describes hauling bales and his down payment"></a>
  <a href="media/returning-buyer-profile.png"><img src="media/returning-buyer-profile.png" width="23%" alt="Larry’s saved truck preference, inferred cargo needs and down payment"></a>
  <a href="media/walkthrough-match.jpg"><img src="media/walkthrough-match.jpg" width="23%" alt="Larry’s top match, a 2014 Ford F-150"></a>
</p>

## Two prices to remember when buying or selling

1. **What did you pay for the vehicle?** The original purchase price belongs to the owner’s history. In the classroom prototype, confirming a simulated sale saves the price paid alongside the vehicle, mileage and sale date in that person’s profile.
2. **What is the vehicle selling for now?** The asking price belongs to the current listing. In slide 13, the seller asks **$10,000** for an AWD Subaru with 120,000 miles. The seller’s original purchase price is unknown.

[![Slide 11. The seller wants a timely sale at a high price. The buyer weighs the price against what the vehicle is worth to them.](media/slide-11-seller-and-buyer.png)](media/slide-11-seller-and-buyer.png)

An asking price takes on meaning once you know the person considering it. Claire has a $10,000 budget and wants an SUV for the mountains. Dan could spend $80,000, but he wants a truck. The same Subaru makes more sense for Claire. [Classroom presentation, slides 11–14](docs/classroom-presentation.pdf)

[![Slide 13. One Subaru listed at $10,000 is compared with six people who have different plans, vehicle preferences and budgets.](media/slide-13-one-vehicle-different-people.png)](media/slide-13-one-vehicle-different-people.png)

<a name="the-eight-vehicle-fit-criteria"></a>

## From remembered context to a vehicle match

The engineering decision is what to remember and what to score. “I haul bales” is worth remembering in the person’s own words. It can also suggest a preference for roomy cargo, which the app marks as inferred until confirmed. Slide 15 explores which details matter. The team chose eight that can be checked against a listing, starting with seven and adding fuel as the catalog expanded. [Presentation](docs/classroom-presentation.pdf) · [Catalog change that added fuel](https://github.com/dinozerg/unicorn-car-hunt/commit/c3959b85263f1a8e9c61be16135ac4a6362b1008) · [Scoring rules](Unicorn_Car_Hunt_Free_Hosting/native/engine.py)

| Buyer criterion | A listing matches when… |
| --- | --- |
| Body style | Its body is one of the buyer’s accepted styles. Choosing both SUV and truck still counts as one criterion. |
| Drivetrain | Its drivetrain equals the requested AWD, 4WD, FWD or RWD. |
| Fuel or powertrain | Its category equals the requested gasoline, diesel, hybrid, plug-in hybrid or electric category. |
| Transmission | Its transmission equals the requested automatic or manual. |
| Minimum seats | Its seat count is at least the buyer’s minimum. Too few seats also puts the purchase on hold. |
| Cargo space | Its cargo category equals the requested **roomy** or **small**. |
| Maximum mileage | Its odometer reading is at or below the buyer’s limit, in miles. |
| Minimum fuel economy | Its combined MPG (or MPGe for an electric vehicle) meets or exceeds the buyer’s minimum. |

**Fit = matched criteria ÷ known criteria × 100**, rounded to a whole percent. Each known criterion has equal weight. With two matches and six unknowns, the display shows **100% fit, 2 of 8 known**. With no known criteria, fit is **Unknown**. The app can mark body style, drivetrain, transmission and cargo as inferred from the buyer’s words. Confirmed preferences take precedence. Price, cash and loan limits are checked separately and can place a purchase on hold at any fit score. [Profile extraction rules](Unicorn_Car_Hunt_Free_Hosting/native/context_profile.py)

## What changes when someone updates their context?

Larry tells the app he needs a truck to haul bales. His saved profile contains a confirmed truck preference and an inferred need for roomy cargo. A **$12,700 Ford F-150** matches both. On the dealer dashboard, select a **Subaru Outback** and his fit drops to **50%**. The wagon has the cargo room he needs, but it meets only one of his two preferences.

[![Dealer dashboard showing the selected Outback and its ranked buyers, with the criteria and funding behind each result](media/dashboard-preview.jpg)](media/dashboard-preview.jpg)

A different buyer likes the same **$9,500 Outback**. When they lower their budget to **$4,000**, their vehicle fit stays at **100%** and the purchase recommendation changes to **Hold**.

[![Databricks decision panel showing 100% fit, a $4,000 purchase cap and a cash shortfall](media/context-prompt-preview.jpg)](media/context-prompt-preview.jpg)

## Try it in class

- **Join or return.** Use a fictional first name. To recall a saved profile, use the same browser and select **Existing buyer on this browser**. **Find me on the dashboard** opens the buyer’s match in a new tab. [Join by phone](https://unicorn-car-hunt.onrender.com/join) · [Classroom QR code](https://unicorn-car-hunt.onrender.com/join-qr.png)
- **Compare buyers.** The default lot has 300 distinct year, make and model combinations across eight body styles. Select a listing for **Best fit buyer**, or rank budgets among buyers who want that body style. [Public dashboard](https://unicorn-car-hunt.onrender.com/dashboard) · [Example Lamborghini listing](https://unicorn-car-hunt.onrender.com/dashboard?lot=300&vehicle=17&tab=fit#inventory)
- **Run the presenter demo.** Sign in to Databricks to edit a preset prompt and compare before and after. An authorized presenter can also reduce the lot to one car after buyers join, select a buyer and confirm the sale. [Context prompts](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/) · [Presenter dashboard](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter) · [Manage records](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter/records)

## How the project meets the FIN 471 criteria

Brock, Drew and Lucas built this classroom prototype together. [Classroom presentation (PDF)](docs/classroom-presentation.pdf) · [One-page executive summary (PDF)](docs/executive-summary.pdf)

| Grading criterion | Project evidence |
| --- | --- |
| **FinTech idea and innovation (40 pts)** | The $10,000 SUV example shows why a buyer’s intended use matters alongside their budget. [Presentation, slides 10–14](docs/classroom-presentation.pdf) |
| **Prototype development and functionality (90 pts)** | A buyer can save preferences and find a vehicle. A dealer can rank buyers and complete a simulated sale. [Try it in class](#try-it-in-class) |
| **Testing, validation and feasibility (50 pts)** | The same Outback produced 21 holds, eight shortlists and one recommendation to explore alternatives across 30 simulated buyers. The engine and app have 37 automated tests. [Validation and limits](#validation-and-test-results) |
| **Final presentation and communication (50 pts)** | Students can join the live exercise by QR code or replay the buyer, context and dealer walkthroughs. [Demos](#demos) |
| **Teamwork, deliverables and reflection (20 pts)** | The team’s code, slides, recordings and executive summary accompany the working prototype. [Project reflection](#project-reflection) |

## Project reflection

Larry also mentions a **$20,000 down payment**. That tells us how much he can put down, while his overall purchase limit is still unknown. We learned to show the evidence behind each result. A buyer can see exactly which preferences matched and which funding question still needs an answer.

## Technical deep dive

### How context reaches the model

Slide 14 describes context engineering as choosing what the model sees each time it responds. A person can share their driving history in one session and come back with a different commute or budget in another. On the next request, the app brings the updated profile, conversation and listing into the decision. [Classroom presentation](docs/classroom-presentation.pdf)

[![Slide 14. Context engineering selects and updates what the model sees at inference time as a person’s circumstances change.](media/slide-14-context-engineering.png)](media/slide-14-context-engineering.png)

![System instructions, short-term conversation, long-term buyer memory and retrieved vehicle data feed the context engineering process](media/context-inputs.png)

1. **Extract.** The Render gateway forwards the buyer’s message to the Databricks App. A LangGraph workflow calls Claude Sonnet 4.6 through Databricks Model Serving. The extractor receives the previous profile and current message, then proposes field updates. [Agent workflow](Unicorn_Car_Hunt_Free_Hosting/native/agent.py)
2. **Validate and persist.** Python checks allowed fields and values. Explicit corrections override older values. Qualitative estimates retain an inferred label. Volunteered details that do not fit a field are stored in the profile’s `volunteered_context` list. Lakebase stores both conversation checkpoints and longer-lived buyer memory, so a returning buyer can start a fresh thread with their saved profile. [Profile schema and update rules](Unicorn_Car_Hunt_Free_Hosting/native/context_profile.py)
3. **Rank and explain.** Python evaluates available listings against the profile or buyers against a selected listing. The dashboard exposes the criteria, funding status and resulting action. A confirmed sale updates the buyer’s profile and marks the listing sold in one database transaction. [Rankings](Unicorn_Car_Hunt_Free_Hosting/native/presenter.py) · [Sale transaction](Unicorn_Car_Hunt_Free_Hosting/native/sales.py)

Presenters can open **Manage all saved records** and select **Message history** beside a buyer to read their original messages and the app’s replies across saved conversations. Expanding the buyer shows extracted context alongside vehicle preferences.

### How fit and affordability are calculated

A revised purchase cap changes which listings qualify. The dealer recommendation first honors known hard constraints and ranks by matched vehicle criteria. Among equally good fits, a known budget favors the asking price closest to the cap. The buyer also sees a cheaper alternative when one matches the same criteria.

A change to the purchase cap leaves the eight vehicle comparisons intact. In this example the buyer changes only what they can spend. [Matching rules](#from-remembered-context-to-a-vehicle-match)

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
