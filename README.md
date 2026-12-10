# Unicorn Car Hunt | FIN471 group capstone project

<img align="right" src="media/unicorn-car-finder-logo.webp" width="140" alt="">

Unicorn Car Finder is a Databricks context engineering prototype. A typical car search starts with listings and asks you to narrow them down with filters. **Unicorn Car Finder starts with you.** You describe how you use a car and what you value in your own words, even if buying one is still a long way off.

**[Try the app](https://unicorn-car-hunt.onrender.com/join)** — Enter a fictional first name to start the conversation.

The app remembers what you share across conversations. Each time you add a detail or change a preference, the model uses your latest message and saved profile to update what it knows about you. The next time you ask for a match, the app ranks available cars against that updated context and explains why they fit. A seller can start with a listing and see which buyers it suits and why.

## Project overview

- [Watch the demos](https://dinozerg.github.io/unicorn-car-finder/)
- [Project overview slides (PDF)](docs/classroom-presentation.pdf)
- [One-page executive summary (PDF)](docs/executive-summary.pdf)

### Interactive demos

Try the app with fictional buyer details and simulated vehicle listings and prices.

- [Try the conversation](https://unicorn-car-hunt.onrender.com/join) — Describe how you drive and what you can spend to build a fictional buyer profile.
- [Open the public dashboard](https://unicorn-car-hunt.onrender.com/dashboard) — Select a vehicle and project the buyer rankings to show which preferences matched.

<p>
  <a href="media/mobile-home.png"><img src="media/mobile-home.png" width="23%" alt="First-name prompt and existing-buyer lookup"></a>
  <a href="media/buyer-request.jpg"><img src="media/buyer-request.jpg" width="23%" alt="Larry describes hauling bales and his down payment"></a>
  <a href="media/returning-buyer-profile.png"><img src="media/returning-buyer-profile.png" width="23%" alt="Larry’s saved truck preference, inferred cargo needs and down payment"></a>
  <a href="media/walkthrough-match.jpg"><img src="media/walkthrough-match.jpg" width="23%" alt="Mobile match showing a truck and the preferences it satisfies"></a>
</p>

### Private admin dashboard (backend)

[Open the private admin dashboard](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter) — Requires a Databricks account with presenter access.

- Delete saved buyer records.
- Set the simulated lot size from 1 to 1,000 vehicles.
- Record a simulated vehicle sale to a buyer (experimental).

## Contents

- [The value of context for buyers and sellers](#the-value-of-context-for-buyers-and-sellers)
- [How Databricks Lakebase remembers a buyer](#how-databricks-lakebase-remembers-a-buyer)
- [How matching works](#from-remembered-context-to-a-vehicle-match)
- [Classroom guide](#try-it-in-class)
- [FIN 471 project criteria](#fin-471-project-criteria)
- [Technical deep dive](#technical-deep-dive)

## The value of context for buyers and sellers

Suppose a seller has one vehicle and several interested buyers. What would help each side decide whether it’s worth a closer look?

### No context

[![No Context. Six potential buyers face the same vehicle.](media/slide-12-no-context.png)](media/slide-12-no-context.png)

### With context

Once buyers describe how they drive and what they can spend, the seller can see who wants this kind of vehicle. A buyer can see which of their preferences it meets and whether the asking price fits their budget. [Project slides 12–13](docs/classroom-presentation.pdf)

[![No Context vs. Context. Two buyers want an SUV within their budgets. Another prefers a truck.](media/slide-13-one-vehicle-different-people.png)](media/slide-13-one-vehicle-different-people.png)

## How Databricks Lakebase remembers a buyer

When a buyer comes back and says “my budget has changed,” they can pick up where they left off. Lakebase Postgres keeps the conversation history for each thread and a separate profile that follows the buyer across conversations.

The Databricks App reads the buyer’s saved `structured_profile` and gives it to Claude with the new message. The app validates the proposed changes and writes the updated profile under the same buyer ID in `unicorn_memory.store`. A new budget can change which cars the buyer can afford while their seating and cargo preferences still guide the match. [Profile update workflow](Unicorn_Car_Hunt_Free_Hosting/native/agent.py)

[![Databricks Lakebase Postgres project dashboard showing the production branch and its primary compute](media/lakebase-project-dashboard.png)](media/lakebase-project-dashboard.png)

<a name="the-eight-vehicle-fit-criteria"></a>

## From remembered context to a vehicle match

The prototype starts with eight preferences a buyer can describe and the app can check against a listing. The table shows what counts toward fit today. Future versions could also consider a favorite make or model, or use a ZIP code to find cars within the distance someone is willing to travel. [Project slides](docs/classroom-presentation.pdf) · [Scoring rules](Unicorn_Car_Hunt_Free_Hosting/native/engine.py)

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

The dealer dashboard compares one listing with several saved profiles. Expand a buyer’s row to see which preferences matched and which details are still unknown.

[![Dealer dashboard showing the selected listing and its ranked buyers, with the criteria and funding behind each result](media/dashboard-preview.jpg)](media/dashboard-preview.jpg)

The context lab starts with an empty profile. The conversation appears beside the decision panel so you can see which details the app has picked up.

[![Full context lab showing a simulated listing, conversation and initial decision with no known preferences](media/context-lab.png)](media/context-lab.png)

A buyer can revise their budget while keeping the same vehicle preferences. The fit score can stay the same even when the new spending limit puts the purchase on hold.

## Average used-car prices

Across the period shown, the project’s chart draws on **11.48 million CarMax retail vehicle sales**. The average selling price rose from **$20,418 in fiscal 2020 to $26,121 in fiscal 2026**, a **27.9% increase** in nominal dollars.

[![Average CarMax used-car selling price, fiscal 2009–2026. Prices peaked at $28,251 in 2023. Source: CarMax earnings releases via Bloomberg Terminal.](media/carmax-used-car-selling-price.png)](media/carmax-used-car-selling-price.png)

Asking prices give a second point of reference. The average U.S. used-vehicle **listing price was $27,133** in October 2026. A buyer still has to decide whether a particular car is worth its price to them. A dealer trying to make a profitable sale needs to know who has a reason to buy that car at the asking price. [Cox Automotive’s October used-vehicle report](https://www.coxautoinc.com/insights/used-vehicle-inventory-october-2026/)

## Try it in class

- **Join or return.** Use a fictional first name. To reopen a demo profile on another browser or device, select **Returning user? Look up by first name**. Choose the entry by timestamp if a name matches multiple profiles. For an older profile, reopen it once in the original browser and enable cross-device lookup. Anyone who knows the name can reopen and edit an enabled demo profile. **Explore top vehicle matches** opens the public dashboard. After a profile loads, **See my top vehicle match** opens that buyer’s match in a new tab. [Join by phone](https://unicorn-car-hunt.onrender.com/join) · [Classroom QR code](https://unicorn-car-hunt.onrender.com/join-qr.png)
- **Compare buyers.** The default lot has 300 distinct year, make and model combinations across eight body styles. Select a listing for **Best fit buyer**, or rank budgets among buyers who want that body style. [Public dashboard](https://unicorn-car-hunt.onrender.com/dashboard)
- **Run the presenter demo.** Sign in to Databricks to edit a preset prompt and compare before and after. An authorized presenter can also reduce the lot to one car after buyers join, select a buyer and confirm the sale. [Context prompts](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/) · [Presenter dashboard](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter) · [Manage records](https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com/presenter/records)

## FIN 471 project criteria

| Criterion | Points | Project evidence |
| --- | ---: | --- |
| FinTech idea and innovation | 40 | [Buyer and seller example](#the-value-of-context-for-buyers-and-sellers) connects price, budget and intended use. |
| Prototype development and functionality | 90 | [Classroom demo](#try-it-in-class) covers profile creation, matching and a simulated sale. |
| Testing, validation and feasibility | 50 | [Validation results](#validation-and-test-results) cover 30 simulated buyers and automated tests. |
| Final presentation and communication | 50 | [Three walkthroughs](#project-overview) show the mobile, Databricks and dealer views. |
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

| Buyer context for the same simulated listing | Fit | Funding | Recommendation |
| --- | --- | --- | --- |
| Buyer has shared no vehicle preferences or budget | Unknown | Unknown | Clarify context |
| Two known preferences match. Cash and purchase cap cover the price. | 100% (2 of 2) | Cash covers asking price | Shortlist / verify |
| Same preferences. Cash and purchase cap now fall below the asking price. | 100% (2 of 2) | Cash shortfall | Hold |

For financing, the engine calculates a monthly payment from the asking price, down payment, APR and term, then compares it with the buyer’s stated monthly limit. The estimate excludes taxes, fees, insurance and repairs. [Presentation, slides 17–19](docs/classroom-presentation.pdf) · [Decision engine](Unicorn_Car_Hunt_Free_Hosting/native/engine.py)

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
- **Classroom checks.** A same-browser lookup restored a drivetrain preference and a purchase budget after refresh. Changing the lot from 300 vehicles to one preserved the buyer count. Selecting another listing updated fit, and shuffling preserved the ranking tab.
- **Inventory and limits.** The simulated lot supports 1–1,000 listings with stable IDs. A real pilot would need actual asking prices, inspections, consent and retention rules, checks for biased inferences, and measured service cost and latency under load. The classroom prototype uses fictional details and makes no credit decisions. [Vehicle catalog](Unicorn_Car_Hunt_Free_Hosting/native/dealer_catalog.csv)

Run both suites from the repository root with the project dependencies installed.

```bash
python -m unittest discover -s Unicorn_Car_Hunt_Free_Hosting/tests
(cd Unicorn_Car_Hunt_Free_Hosting/native && python -m unittest test_engine)
```

**Credits and data.** The agent adapts the Databricks classroom Lakebase memory example. Development used OpenAI Codex. EPA/DOE vehicle data informed the catalog’s model years and specifications. Photos illustrate models and may recur across years. Each photo record identifies its source, creator and license. [FuelEconomy.gov data](https://www.fueleconomy.gov/feg/download.shtml) · [Photo credits](Unicorn_Car_Hunt_Free_Hosting/native/dealer_photos.json)

## Team
- Drew
- Lucas
- Brock 
