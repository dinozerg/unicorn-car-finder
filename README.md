# Unicorn Car Hunt | FIN471 group capstone project

Ask an AI, “I want a new car. What should I look for?” Then give it one driver’s real car history and ask again. **Unicorn Car Hunt is a live before-and-after demo of context engineering:** the class watches the same AI revise its answer as it learns what this driver enjoyed, what ownership actually cost them, and what has changed in their life.

A “unicorn” is personal. The eventual goal is a scout that can recognize a listing worth interrupting this driver for, even when they’re happy with their current car. The classroom demo starts one step earlier: can the AI explain what would make a car worth their attention?

## What the class sees

| Stage | What we give the AI | What we show on screen |
| --- | --- | --- |
| **Before** | Only “I want a new car. What should I look for?” | Save the first answer as it comes back. With no driver history, even a sensible answer could apply to almost anyone. |
| **After** | The presenter’s real ownership history in their own words: what they drove, what they loved, what bothered them, and why they kept or sold each car. Add relevant details they choose to share, such as age, location, household drivers, and current insurance cost. | Repeat the original question. For each priority the AI infers, display the driver’s words beside it. The presenter can tell the class which inferences ring true. |
| **Live update** | The presenter adds a fact, corrects an inference, or supplies a new cost while the class watches. | Rerun immediately with the updated context. Put the old and revised answers side by side. Ask the AI to identify the exact detail that changed its judgment and what still holds. |

**Illustrative live exchange** (the presenter will supply their own history). A driver says, “I miss my old hatchback. I could take it anywhere downtown.” The AI might infer that easy parking matters. The driver adds, “Parking was fine. What I miss is being able to leave my bike inside after work.” Now the AI has a reason to ask whether the bike fits inside with the seats up. The class can point to the sentence that changed the inference.

## Where the money enters

Introduce an actual insurance quote during the live update. The AI can compare it with the driver’s current premium, show the annual difference, and ask whether the experience is worth that amount to them. Age and location provide context for obtaining a quote. The quote itself supplies the price. Purchase timing and spending limits come from the driver.

## Running the comparison in Databricks

Use one notebook and a model-serving endpoint the group can access. Keep the model, instructions, and opening question fixed. Use three cells to build the input in stages: question alone, question plus driver profile, then question plus profile and the latest update. Call the endpoint with `ai_query` for each stage and keep the earlier outputs visible. The live update happens when the presenter enters the new detail and reruns the last cell.

Status: demo design. The group still needs to supply the presenter’s car history and verify endpoint access in its Databricks workspace.

[Databricks guide to ai_query](https://docs.databricks.com/aws/en/large-language-models/ai-query)
