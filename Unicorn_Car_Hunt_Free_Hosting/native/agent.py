"""Adapted from Databricks Academy, Hands On: Building AI Apps with Lakebase-Powered
Memory (2026), notebook cells B1c, B3a/B3b/B3, B4, C. The graph and memory API
patterns are preserved. Buyer-specific tool/domain logic and guardrails are new.
"""
import json
import os
import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
from psycopg_pool import AsyncConnectionPool
from typing import Annotated

from databricks.sdk import WorkspaceClient
from databricks_langchain import AsyncDatabricksStore, AsyncCheckpointSaver, ChatDatabricks, UCFunctionToolkit
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig
from langgraph.store.base import BaseStore
from langgraph.prebuilt import InjectedStore, ToolNode
from langgraph.graph import StateGraph, MessagesState, START, END
import mlflow

from context_profile import CAPTURE, INSTRUCTIONS, apply_capture, effective
from sales import sold_ids, available_cars
from engine import CARS, FIELDS, assess, dealer_inventory, best_options

CANONICAL_FACTS = {'vehicle_history','driving_use','lifestyle','purchase_intent','favorite_vehicle','why_it_matters','location_climate','ownership_priorities'}
INTENTS = {'not shopping','opportunistic','actively shopping','urgent','unknown'}
PROFILE_KEY = 'structured_profile'
profile_lock = asyncio.Lock()

# Training notebook B3: same namespace, put, and semantic search APIs.
@tool
async def save_memory(key: str, value: str, config: RunnableConfig, store: Annotated[BaseStore, InjectedStore]) -> str:
    """Save a confirmed durable fact. Keys: vehicle_history, driving_use, lifestyle,
    purchase_intent, favorite_vehicle, why_it_matters, location_climate, ownership_priorities.
    Never store identifiers or sensitive personal information. Overwrite a corrected fact.
    """
    if key not in CANONICAL_FACTS or not value.strip() or len(value)>500:
        return 'Invalid key or value. Use a canonical key and a short fictional fact.'
    if key == 'purchase_intent' and value not in INTENTS:
        return 'Use not shopping, opportunistic, actively shopping, urgent, or unknown.'
    user_id = config['configurable']['user_id']
    namespace = ('buyers', user_id)
    await store.aput(namespace, key, {'content': value})
    return f"Saved '{key}' = '{value}' to long-term memory."

@tool
async def recall_memories(query: str, config: RunnableConfig, store: Annotated[BaseStore, InjectedStore]) -> str:
    """Search this buyer's long-term memory for relevant facts using semantic search."""
    user_id = config['configurable']['user_id']
    namespace = ('buyers', user_id)
    results = await store.asearch(namespace, query=query[:500], limit=5)
    if not results:
        return 'No memories found for this buyer.'
    lines = [f"  [{item.key}]: {item.value['content']}" for item in results]
    return 'Recalled memories:\n' + '\n'.join(lines)

async def read_profile(store, user_id):
    item = await store.aget(('buyers',user_id), PROFILE_KEY)
    return json.loads(item.value['content']) if item else {}

@tool
async def get_buyer_context(config: RunnableConfig, store: Annotated[BaseStore, InjectedStore]) -> str:
    """Read the current confirmed structured buyer profile. Missing fields mean unknown."""
    return json.dumps(await read_profile(store,config['configurable']['user_id']))

@tool
async def update_buyer_context(patch_json: str, config: RunnableConfig, store: Annotated[BaseStore, InjectedStore]) -> str:
    """Merge confirmed buyer constraints as JSON object; unspecified fields persist, null clears.
    Keys: budget, drive (AWD/FWD/RWD/4WD), seats, cargo (roomy/small), body, transmission
    (manual/automatic), min_mpg, max_miles, payment (cash/finance/undecided), cash, down,
    apr (percent), months, monthly_cap. Only save explicit user facts, not model guesses.
    """
    user_id=config['configurable']['user_id']; namespace=('buyers',user_id)
    try:
        patch=json.loads(patch_json)
        if not isinstance(patch,dict) or not patch or len(patch)>len(FIELDS): raise ValueError('Expected a nonempty object')
        async with profile_lock:
            old=await read_profile(store,user_id)
            if patch.keys() - FIELDS.keys(): raise ValueError("Unknown profile field")
            updated=apply_capture(old, {"confirmed":patch})
            await store.aput(namespace,PROFILE_KEY,{'content':json.dumps(updated,sort_keys=True)})
        return json.dumps({'before':old,'after':updated})
    except (ValueError,TypeError,KeyError) as exc:
        return 'Invalid profile update: '+str(exc)

@tool
async def find_unicorn_match(config: RunnableConfig, store: Annotated[BaseStore, InjectedStore]) -> str:
    """Find this buyer's top match across the entire simulated dealer catalog using saved context."""
    profile = effective(await read_profile(store, config["configurable"]["user_id"]))
    inventory = available_cars(await sold_ids(store))
    if not inventory:
        return "The simulated inventory is sold out."
    car, result, value = best_options(profile, inventory)
    if not result["total"]:
        return "Ask for a vehicle preference before identifying a top match."
    if result["blocked"]:
        return "No listing meets the known hard constraints."
    return json.dumps({"car": car, "fit": result, "purchase_cap":profile.get("budget"), "lower_price_same_criteria":value})


@tool
async def assess_vehicle(vehicle_id: str, config: RunnableConfig, store: Annotated[BaseStore, InjectedStore]) -> str:
    """Evaluate a simulated vehicle by ID against the confirmed profile. Returns deterministic
    fit and financial readiness checks; no guessed inputs. Known IDs: OUTBACK, COROLLA,
    MIATA, CX5, ACCORD, FORESTER. No external purchase or lending actions are possible.
    """
    car = await available_listing(vehicle_id, store)
    if not car: return 'Unknown simulated vehicle ID.'
    return json.dumps({'vehicle':car,**assess(car,effective(await read_profile(store,config['configurable']['user_id'])))})

# Local inventory tools are the first deployable substitute for the lab's UC functions.
# Switch UNICORN_USE_UC=true after installing the supplied SQL functions and granting access.
async def available_listing(vehicle_id, store):
    aliases = {car["id"]: listing["id"] for car, listing in zip(CARS, dealer_inventory())}
    key = aliases.get(vehicle_id.upper(), vehicle_id.upper())
    return next((car for car in available_cars(await sold_ids(store)) if car["id"] == key), None)


@tool
async def find_matching_vehicles(store: Annotated[BaseStore, InjectedStore], max_price: int | None = None,
                                preferred_drive: str | None = None, min_seats: int | None = None) -> str:
    """Find available simulated vehicles using price, drivetrain and seating constraints."""
    cars = available_cars(await sold_ids(store))
    return json.dumps([c for c in cars if (max_price is None or c["price"] <= max_price)
                       and (preferred_drive is None or c["drive"].casefold() == preferred_drive.casefold())
                       and (min_seats is None or c["seats"] >= min_seats)][:10])


@tool
async def get_vehicle(vehicle_id: str, store: Annotated[BaseStore, InjectedStore]) -> str:
    """Return an available simulated listing by lot ID or classroom alias such as OUTBACK."""
    return json.dumps(await available_listing(vehicle_id, store))


class Agent:
    # Training B3/B4 and generated app: async Lakebase memory + LangGraph.
    # The pool is retained for the app lifetime rather than recreated for each turn.
    async def start(self):
        model_config=mlflow.models.ModelConfig(development_config=str(Path(__file__).with_name('agent_config.yaml')))
        cfg=lambda k: os.environ.get(k) or model_config.get(k)
        self.project=cfg('LAKEBASE_AUTOSCALING_PROJECT')
        self.branch=cfg('LAKEBASE_AUTOSCALING_BRANCH')
        self.llm_endpoint=cfg('LLM_ENDPOINT_NAME')
        self.embedding_endpoint=cfg('EMBEDDING_ENDPOINT')
        if not all([self.project,self.branch,self.llm_endpoint,self.embedding_endpoint]):
            raise RuntimeError('Configure Lakebase project and both serving endpoints first.')
        experiment=cfg('MLFLOW_EXPERIMENT_ID')
        if experiment:
            mlflow.set_tracking_uri('databricks')
            mlflow.set_experiment(experiment_id=str(experiment))
            mlflow.langchain.autolog()
        self.stack=AsyncExitStack()
        try:
            self.store=await self.stack.enter_async_context(AsyncDatabricksStore(project=self.project,branch=self.branch,workspace_client=WorkspaceClient(),embedding_endpoint=self.embedding_endpoint,embedding_dims=int(cfg('EMBEDDING_DIMS')),schema='unicorn_memory',
                check=AsyncConnectionPool.check_connection))
            await self.store.setup()
            self.checkpointer=await self.stack.enter_async_context(AsyncCheckpointSaver(project=self.project,branch=self.branch,schema='unicorn_memory',
                check=AsyncConnectionPool.check_connection))
            await self.checkpointer.setup()
            if os.getenv('UNICORN_USE_UC','false').lower()=='true':
                names=[f"{cfg('CATALOG_NAME')}.{cfg('SCHEMA_NAME')}.{cfg(k)}" for k in ('TOOL1','TOOL2')]
                inventory_tools=UCFunctionToolkit(function_names=names).tools
                for t in inventory_tools: t.name=t.name.replace('.','_')
            else:
                inventory_tools=[find_matching_vehicles,get_vehicle]
            all_tools=inventory_tools+[find_unicorn_match,save_memory,recall_memories,get_buyer_context,update_buyer_context,assess_vehicle]
            model=ChatDatabricks(endpoint=self.llm_endpoint)
            self.extractor=model.bind_tools([CAPTURE], tool_choice="capture_profile")
            llm_with_tools=model.bind_tools(all_tools)
            SYSTEM_PROMPT=cfg('SYSTEM_PROMPT') + ' If a buyer gives a budget but no funding method, ask whether they plan to pay cash or finance. If financing, ask one relevant missing detail at a time, such as lender, down payment, monthly comfort or any preapproved terms. A fictional credit description is optional; do not estimate APR or loan approval from credit. When a purchase budget changes or the buyer asks for a recommendation, call find_unicorn_match using the updated profile. Explain the asking price relative to their cap and the specific matched and missed criteria. When equally matched, the seller option is closest to the cap. Mention the lower-priced alternative and concrete differences, without assuming price means quality. The profile is already extracted before this turn. _inferred contains estimated preferences; label them as tentative and ask to confirm. Do not call update_buyer_context to restate an estimate.'
            async def agent_node(state: MessagesState, config: RunnableConfig):
                last = state['messages'][-1]
                if config['configurable'].get('payment_turn') and last.type == 'human' and '?' not in last.content:
                    profile = await read_profile(self.store, config['configurable']['user_id'])
                    if not profile.get('payment') and not profile.get('payment_options'):
                        return {'messages':[{'role':'assistant', 'content':'Have a payment method in mind?'}]}
                instructions = SYSTEM_PROMPT
                if config['configurable'].get('mobile'):
                    instructions += (
                        " On mobile, start with what the buyer just shared and any preferences already saved."
                        " Follow their lead. When a question would help, ask about the one unknown that matters"
                        " most for their use. The eight matching criteria are available checks, not an interview script."
                        " If they are just exploring, stay with their interests. Leave payment and budget prompts"
                        " to the optional payment prompt after the third question is answered unless the buyer brings up money."
                        " Answer financial questions when asked and use financial details they volunteer."
                    )
                    instructions += (
                        " Lead with the answer. Aim for 40–80 words for ordinary chat and up to 120 for a vehicle match."
                        " Use one detail the buyer shared to explain why the advice fits. For a match, keep the price,"
                        " main reason, and any important missed requirement. Ask at most one useful follow-up."
                        " For a payment follow-up with a few clear alternative answers, end with a separate line QUICK_REPLIES: followed by those short answers separated by |. For an amount, let the buyer type it."
                        " Skip recaps, tables, and repeated prompts unless requested. Expand when the buyer asks for detail."
                    )
                if config['configurable'].get('offer_choices'):
                    instructions += (
                        " After answering, ask one short question that naturally develops a missing or tentative"
                        " matching preference: seats, cargo space, body style, drivetrain, fuel type, transmission,"
                        " maximum mileage or minimum fuel economy. Choose whichever matters to this buyer."
                        " End with a separate line starting QUICK_REPLIES: followed by 2 or 3 brief first-person"
                        " answers separated by |. Each must directly answer your question and make sense as"
                        " the buyer's next chat message on its own. Include a low-pressure undecided answer."
                    )
                if config['configurable'].get('payment_turn'):
                    instructions += (
                        " Respond briefly to what the buyer just said and answer any request they made."
                        " End with a statement. The interface handles the next question in a separate message."
                        " Omit follow-up questions and QUICK_REPLIES for this transition."
                    )
                system_message={'role':'system','content':instructions}
                response=await llm_with_tools.ainvoke([system_message]+state['messages'])
                return {'messages':[response]}
            async def capture_node(state: MessagesState, config: RunnableConfig):
                await self.capture(config['configurable']['user_id'], state['messages'][-1].content)
                return {}
            def should_continue(state: MessagesState):
                last_message=state['messages'][-1]
                if getattr(last_message,'tool_calls',None): return 'tools'
                return END
            workflow=StateGraph(MessagesState)
            workflow.add_node('agent',agent_node)
            workflow.add_node('tools',ToolNode(all_tools))
            workflow.add_node('capture', capture_node)
            workflow.add_edge(START, 'capture')
            workflow.add_edge('capture', 'agent')
            workflow.add_conditional_edges('agent',should_continue,['tools',END])
            workflow.add_edge('tools','agent')
            self.graph=workflow.compile(checkpointer=self.checkpointer,store=self.store)
        except BaseException:
            await self.stack.aclose()
            raise
    async def close(self):
        await self.stack.aclose()
    async def capture(self, user_id, text, *, fill_missing=False):
        raw = await read_profile(self.store, user_id)
        response = await self.extractor.ainvoke([
            {"role":"system", "content":INSTRUCTIONS},
            {"role":"user", "content":json.dumps({"previous_profile":raw, "buyer_text":text})}])
        calls = [call for call in response.tool_calls if call["name"] == "capture_profile"]
        if len(calls) != 1:
            raise ValueError("Missing structured context response")
        patch = calls[0]["args"]
        if fill_missing:
            loose = patch.pop("volunteered_context", {})
            patch = {group: {k:v for k,v in changes.items() if k not in (raw.get("_context", {}) if group == "context" else effective(raw))}
                     for group, changes in patch.items()}
            patch["volunteered_context"] = {"add": loose.get("add", [])}
        updated = apply_capture(raw, patch)
        if updated != raw:
            await self.store.aput(("buyers",user_id), PROFILE_KEY, {"content":json.dumps(updated)})
        return updated

    async def run_agent(self,query,thread_id,user_id, *, mobile=False, offer_choices=False, payment_turn=False):
        config={'configurable':{'thread_id':thread_id,'user_id':user_id,'mobile':mobile,'offer_choices':offer_choices,'payment_turn':payment_turn},'metadata':{'user_id':user_id},'recursion_limit':16}
        result=await self.graph.ainvoke({'messages':[{'role':'user','content':query}]},config)
        content=result['messages'][-1].content
        if isinstance(content,list):
            content='\n'.join(str(x.get('text','')) if isinstance(x,dict) else str(x) for x in content)
        return str(content)
    async def snapshot(self,user_id):
        profile=await read_profile(self.store,user_id)
        facts={}
        for key in sorted(CANONICAL_FACTS):
            item=await self.store.aget(('buyers',user_id),key)
            if item: facts[key]=item.value['content']
        facts.update(profile.get("_context", {}))
        loose = list(profile.get("volunteered_context", []))
        previous_note = facts.pop("other_context", None)
        if previous_note and previous_note not in loose:
            loose.append(previous_note)
        if loose:
            facts["volunteered_context"] = " · ".join(loose)
        if profile.get("purchases"):
            facts["purchased_vehicles"] = " · ".join(f'{p["name"]} ({p["id"]}) for ${p["price"]:,}' for p in profile["purchases"])
        return {'reported_credit_range':profile.get('reported_credit_range'),'payment_options':profile.get('payment_options', []),'purchases':profile.get("purchases", []),'profile':effective(profile),'inferred':profile.get('_inferred',{}),'facts':facts,'target':assess(CARS[0],effective(profile))}
