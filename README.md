# Unicorn Car Finder

<img align="right" src="media/unicorn-car-finder-logo.webp" width="140" alt="">

Unicorn Car Finder is a Databricks context engineering prototype. A typical car search starts with listings and asks you to narrow them down with filters. **Unicorn Car Finder starts with you.** You describe how you use a car and what you value in your own words, even if buying one is still a long way off.

The app remembers what you share across conversations. Each time you add a detail or change a preference, the model uses your latest message and saved profile to update what it knows about you. The next time you ask for a match, the app ranks available cars against that updated context and explains why they fit. A seller can start with a listing and see which buyers it suits and why.

[Share your context](https://unicorn-car-hunt.onrender.com/join) · [Open the classroom dashboard](https://unicorn-car-hunt.onrender.com/dashboard) · [Watch the demos](https://dinozerg.github.io/unicorn-car-hunt/)

## DEMOS

- [Mobile app](https://dinozerg.github.io/unicorn-car-hunt/#mobile) (1:15) — Turn a description of farm work into a saved vehicle preference.
- [Databricks context prompts](https://dinozerg.github.io/unicorn-car-hunt/#context) (1:08) — Change a budget and see the recommendation update.
- [Dealer dashboard](https://dinozerg.github.io/unicorn-car-hunt/#dashboard) (0:44) — Select a vehicle and compare buyers.

<p>
  <a href="media/mobile-home.png"><img src="media/mobile-home.png" width="23%" alt="First-name prompt and existing-buyer lookup"></a>
  <a href="media/buyer-request.jpg"><img src="media/buyer-request.jpg" width="23%" alt="Larry describes hauling bales and his down payment"></a>
  <a href="media/returning-buyer-profile.png"><img src="media/returning-buyer-profile.png" width="23%" alt="Larry’s saved truck preference, inferred cargo needs and down payment"></a>
  <a href="media/walkthrough-match.jpg"><img src="media/walkthrough-match.jpg" width="23%" alt="Larry’s top match, a 2014 Ford F-150"></a>
</p>

## Contents

- [The value of context for buyers and sellers](#the-value-of-context-for-buyers-and-sellers)
- [How matching works](#from-remembered-context-to-a-vehicle-match)
- [Classroom guide](#try-it-in-class)
- [FIN 471 project criteria](#fin-471-project-criteria)
- [Technical deep dive](#technical-deep-dive)

## The value of context for buyers and sellers

Suppose a dealer has an **all-wheel-drive Subaru listed for $10,000** and six potential buyers. Which of them would have a reason to buy it?

### No context

[![No Context. Six potential buyers face the same vehicle.](media/slide-12-no-context.png)](media/slide-12-no-context.png)

### With context

For Claire, the Subaru answers two questions at once. She wants an SUV for mountain driving, and the asking price fits her $10,000 budget. For the seller, Claire and Kendra are promising leads because both want an SUV and can afford this one. Dan can spend $80,000, but his next conversation should be about a truck. The same remembered details help each side decide whether a sale is worth pursuing. [Project slides 12–13](docs/classroom-presentation.pdf)

[![No Context vs. Context. Claire and Kendra both want an SUV and can afford the Subaru. Dan has an $80,000 budget and wants a truck.](media/slide-13-one-vehicle-different-people.png)](media/slide-13-one-vehicle-different-people.png)

<a name="the-eight-vehicle-fit-criteria"></a>

## From remembered context to a vehicle match

The team chose eight preferences that can be checked against a vehicle listing. Slide 15 explores which details matter. The first catalog supported seven criteria, and fuel type became the eighth as the catalog expanded. [Presentation](docs/classroom-presentation.pdf) · [Catalog change that added fuel](https://github.com/dinozerg/unicorn-car-hunt/commit/c3959b85263f1a8e9c61be16135ac4a6362b1008) · [Scoring rules](Unicorn_Car_Hunt_Free_Hosting/native/engine.py)

| Buyer preference | Match rule |
| --- | --- |
| Body style | Any selected style. Multiple selections count once. |
| Drivetrain | Requested AWD, 4WD, FWD or RWD |
| Fuel or powertrain | Requested gasoline, diesel, hybrid, plug-in hybrid or electric |
| Transmission | Requested automatic or manual |
| Minimum seats | At least the requested count. Too few seats also puts the purchase on hold. |
| Cargo space | Requested size (roomy or small) |
| Maximum mileage | Odometer at or below the limit |
| Minimum fuel economy | Combined MPG or MPGe at or above the minimum |

**Fit = matched criteria ÷ known criteria × 100**, rounded to a whole percent. Each known criterion has equal weight. With two matches and six unknowns, the display shows **100% fit, 2 of 8 known**. With no known criteria, fit is **Unknown**. The app can mark body style, drivetrain, transmission and cargo as inferred from the buyer’s words. Confirmed preferences take precedence. Price, cash and loan limits are checked separately and can place a purchase on hold at any fit score. [Profile extraction rules](Unicorn_Car_Hunt_Free_Hosting/native/context_profile.py)

## What changes when someone updates their context?

Larry tells the app he needs a truck to haul bales. His saved profile contains a confirmed truck preference and an inferred need for roomy cargo. A **$12,700 Ford F-150** matches both. On the dealer dashboard, select a **Subaru Outback** and his fit drops to **50%**. The wagon has the cargo room he needs, but it meets only one of his two preferences.

[![Dealer dashboard showing the selected Outback and its ranked buyers, with the criteria and funding behind each result](media/dashboard-preview.jpg)](media/dashboard-preview.jpg)

The context lab opens with the **$9,500 Outback** and zero known preferences. The conversation and decision panel appear side by side.

[![Full context lab showing the Subaru Outback, conversation, and initial decision with 0 of 8 criteria known](media/context-lab.png)](media/context-lab.png)

In the [context demo](https://dinozerg.github.io/unicorn-car-hunt/#context), the buyer later lowers their budget to **$4,000**. Vehicle fit stays at **100%**, but the recommendation changes to **Hold**.

## Average used-car prices

Across the period shown, the project’s chart draws on **11.48 million CarMax retail vehicle sales**. The average selling price rose from **$20,418 in fiscal 2020 to $26,121 in fiscal 2026**, a **27.9% increase** in nominal dollars.

[![Average CarMax used-car selling price, fiscal 2009–2026. Prices peaked at $28,251 in 2023. Source: CarMax earnings releases via Bloomberg Terminal.](media/carmax-used-car-selling-price.png)](media/carmax-used-car-selling-price.png)

Asking prices give a second point of reference. The average U.S. used-vehicle **listing price was $27,133** in October 2026. A buyer still has to decide whether a particular car is worth its price to them. A dealer trying to make a profitable sale needs to know who has a reason to buy that car at the asking price. [Cox Automotive’s October used-vehicle report](https://www.coxautoinc.com/insights/used-vehicle-inventory-october-2026/)

## Try it in class

- **Join or return.** Use a fictional first name. To recall a saved profile, use the same browser and select **Existing buyer on this browser**. **Find me on the dashboard** opens the buyer’s match in a new tab. [Join by phone](https://unicorn-car-hunt.onrender.com/join) · [Classroom QR code](https://unicorn-car-hunt.onrender.com/join-qr.png)
- **Compare buyers.** The default lot has 300 distinct year, make and model combinations across eight body styles. Select a listing for **Best fit buyer**, or rank budgets among buyers who want that body style. [Public dashboard](https://unicorn-car-hunt.onrender.com/dashboard) · [Example Lamborghini listing](https://unicorn-car-hunt.onrender.com/dashboard?lot=300&vehicle=17&tab=fit#inventory)
- **Run the presenter demo.** Sign in to Databricks to edit a preset prompt and compare before and after. An authorized presenter can also reduce the lot to one car after buyers join, select a buyer and confirm the sale. [Context prompts](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/) · [Presenter dashboard](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter) · [Manage records](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter/records)

## FIN 471 project criteria

[Classroom presentation (PDF)](docs/classroom-presentation.pdf) · [One-page executive summary (PDF)](docs/executive-summary.pdf)

| Criterion | Points | Project evidence |
| --- | ---: | --- |
| FinTech idea and innovation | 40 | [Subaru example](#the-value-of-context-for-buyers-and-sellers) connects price, budget and intended use. |
| Prototype development and functionality | 90 | [Classroom demo](#try-it-in-class) covers profile creation, matching and a simulated sale. |
| Testing, validation and feasibility | 50 | [Validation results](#validation-and-test-results) cover 30 simulated buyers and automated tests. |
| Final presentation and communication | 50 | [Three walkthroughs](#demos) show the mobile, Databricks and dealer views. |
| Teamwork, deliverables and reflection | 20 | [Presentation](docs/classroom-presentation.pdf) and [executive summary](docs/executive-summary.pdf) accompany the prototype. |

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

| Component | Technology | Access or configuration |
| --- | --- | --- |
| Student gateway | Render, FastAPI, Uvicorn | OAuth service principal with `CAN USE` on the backend app |
| Backend | Databricks Apps, LangGraph | Bind `model` and `embedding`. Configure presenter IDs and a persistent session secret. |
| Model serving | Claude Sonnet 4.6, GTE Large (1,024 dimensions) | App principal with `CAN QUERY` on both endpoints |
| Memory | Lakebase Autoscaling | Bind `postgres` with `CAN CONNECT AND CREATE`. Store checkpoints and buyer profiles in `unicorn_memory`. |
| Inventory | Bundled vehicle catalog, Python scoring engine | Model photos and attribution ship with the catalog. |

The gateway uses `UNICORN_APP_URL`, `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET` and `DATABRICKS_AUTH_TYPE=oauth-m2m`. The backend uses `UNICORN_PRESENTER_IDS` and `UNICORN_SESSION_SECRET`.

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
