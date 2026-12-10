"""Transparent decision logic. No network or UI dependencies."""
from copy import deepcopy
from math import isfinite
import csv
import random
from functools import lru_cache
from pathlib import Path

# Fictional listing data for a controlled classroom experiment; no live pricing.
CARS = [
    dict(id='OUTBACK', name='2014 Subaru Outback', price=9500, miles=112000, drive='AWD', seats=5, cargo='roomy', body='wagon', transmission='automatic', mpg=26),
    dict(id='COROLLA', name='2016 Toyota Corolla', price=8200, miles=105000, drive='FWD', seats=5, cargo='small', body='sedan', transmission='automatic', mpg=32),
    dict(id='MIATA', name='2011 Mazda MX-5 Miata', price=10700, miles=83000, drive='RWD', seats=2, cargo='small', body='convertible', transmission='manual', mpg=24),
    dict(id='CX5', name='2015 Mazda CX-5', price=11800, miles=95000, drive='AWD', seats=5, cargo='roomy', body='SUV', transmission='automatic', mpg=27),
    dict(id='ACCORD', name='2013 Honda Accord', price=9000, miles=121000, drive='FWD', seats=5, cargo='small', body='sedan', transmission='manual', mpg=28),
    dict(id='FORESTER', name='2013 Subaru Forester', price=6900, miles=159000, drive='AWD', seats=5, cargo='roomy', body='SUV', transmission='automatic', mpg=23),
]
TARGET = CARS[0]
# kind, allowed values or numeric range, label. Null is unknown, never inferred as zero.
FIELDS = {
    'budget': ('int', (1, 500000), 'Maximum purchase price ($)'),
    'fuel': ('enum', ['gasoline', 'diesel', 'hybrid', 'plug-in hybrid', 'electric'], 'Preferred fuel or powertrain'),
    'drive': ('enum', ['AWD', 'FWD', 'RWD', '4WD'], 'Preferred drivetrain'),
    'seats': ('int', (1, 15), 'Minimum seats (required)'),
    'cargo': ('enum', ['roomy', 'small'], 'Preferred cargo space'),
    'body': ('enum', ['SUV', 'truck', 'sedan', 'coupe', 'hatchback', 'wagon', 'van', 'convertible', 'motorcycle'], 'Preferred body style'),
    'transmission': ('enum', ['automatic', 'manual'], 'Preferred transmission'),
    'min_mpg': ('int', (1, 200), 'Minimum combined MPG or MPGe (preference)'),
    'max_miles': ('int', (0, 500000), 'Maximum mileage (preference)'),
    'lender': ('enum', ['dealer', 'bank or credit union'], 'Financing source'),
    'payment': ('enum', ['cash', 'finance', 'undecided'], 'Purchase method'),
    'cash': ('int', (0, 500000), 'Cash available for this purchase ($)'),
    'down': ('int', (0, 500000), 'Down payment ($)'),
    'apr': ('float', (0, 50), 'Illustrative loan APR (%)'),
    'months': ('int', (1, 96), 'Loan term (months)'),
    'monthly_cap': ('int', (1, 10000), 'Maximum loan payment ($/month)'),
}
PREFERENCE_FIELDS = ('drive','seats','cargo','body','transmission','min_mpg','max_miles','fuel')

PRESETS = {
    'Snow-country commuter': ({'budget':12000,'drive':'AWD','seats':4,'cargo':'roomy','transmission':'automatic','max_miles':130000,'payment':'cash','cash':11000},
       'I used to drive a Civic and liked its low running costs. Now I regularly drive snowy roads and carry gear and three friends. I prefer AWD and automatic, want roomy cargo and under 130,000 miles. My purchase budget is $12,000, with $11,000 cash set aside.'),
    'City student': ({'budget':8500,'drive':'FWD','seats':4,'cargo':'small','min_mpg':30,'payment':'cash','cash':8500},
       'Mostly city driving. Four seats, low fuel cost (30 MPG or better), compact cargo, prefer FWD. I have $8,500 set aside and do not want to finance.'),
    'Weekend enthusiast': ({'budget':12000,'drive':'RWD','seats':2,'body':'convertible','transmission':'manual','max_miles':100000,'payment':'undecided'},
       'My previous manual car was a joy to drive. I want a manual RWD convertible for weekends, at least two seats, fewer than 100,000 miles, up to $12,000. Financing is undecided.'),
    'Start from scratch': ({}, 'No profile yet. Add only the context you choose.'),
}
DEMO_UPDATES = {
    'Budget shock: $7,000 cash only': {'budget':7000,'payment':'cash','cash':7000},
    'Lifestyle change: need 6 seats': {'seats':6},
    'Preference change: manual + convertible': {'transmission':'manual','body':'convertible','drive':'RWD','seats':2,'cargo':None},
}


def normalize(field, value):
    if field not in FIELDS: raise ValueError('Unknown field')
    if value is None: return None
    kind, domain, _ = FIELDS[field]
    if field == "body" and isinstance(value, list):
        if not value or len(value) > len(domain) or any(not isinstance(v, str) for v in value):
            raise ValueError("Choose one or more vehicle types")
        return list(dict.fromkeys(normalize("body", v) for v in value))
    if kind == 'enum':
        if not isinstance(value, str): raise ValueError('Expected text')
        for x in domain:
            if x.casefold() == value.strip().casefold(): return x
        raise ValueError('Not an allowed option')
    if isinstance(value, bool): raise ValueError('Expected number')
    try: v = float(value)
    except (TypeError, ValueError): raise ValueError('Expected number') from None
    if not isfinite(v) or not domain[0] <= v <= domain[1]: raise ValueError('Out of range')
    if kind == 'int':
        if not v.is_integer(): raise ValueError('Expected whole number')
        return int(v)
    return v


def merge(profile, patch):
    """Latest confirmed value wins; explicit null clears; unspecified facts persist."""
    result = deepcopy(profile)
    for k, v in patch.items():
        v = normalize(k, v)
        if v is None: result.pop(k, None)
        else: result[k] = v
    return result


def monthly_payment(price, down, apr, months):
    principal = max(price-down, 0)
    r = apr / 1200
    return principal / months if r == 0 else principal * r / (1 - (1+r)**(-months))


def assess(car, p):
    checks=[]
    for k in PREFERENCE_FIELDS:
        if k not in p: continue
        if k == 'fuel':
            actual = car.get('fuel', 'gasoline')
        else:
            actual = car['mpg'] if k=='min_mpg' else car['miles'] if k=='max_miles' else car[k]
        match = actual >= p[k] if k in ('seats','min_mpg') else actual <= p[k] if k=='max_miles' else actual == p[k]
        if k == "body" and isinstance(p[k], list):
            match = actual in p[k]
        checks.append({'field':k, 'criterion':FIELDS[k][2], 'wanted':p[k], 'actual':actual,'match':match})
    n = len(checks)
    matches = sum(c['match'] for c in checks)
    score = round(100*matches/n) if n else None
    seat_fail=any(c['field']=='seats' and not c['match'] for c in checks)
    budget = 'Unknown' if 'budget' not in p else 'Within cap' if car['price'] <= p['budget'] else 'Over cap'
    financial = 'Funding not established'; blocked = budget == 'Over cap'; payment = None
    if p.get('payment')=='cash' and 'cash' in p:
        blocked |= p['cash'] < car['price']
        financial = 'Cash covers asking price' if p['cash'] >= car['price'] else 'Cash shortfall'
    elif p.get('payment') in (None, 'undecided') and p.get('cash', 0) >= car['price']:
        financial = 'Cash covers asking price'
    elif p.get('payment')=='finance' and all(k in p for k in ('down','apr','months')):
        payment=monthly_payment(car['price'],p['down'],p['apr'],p['months'])
        if 'monthly_cap' in p:
            blocked |= payment > p['monthly_cap']
            financial = 'Illustrative payment within cap' if payment <= p['monthly_cap'] else 'Illustrative payment over cap'
        else: financial = 'Monthly cap unknown'
    if blocked or seat_fail: action='Hold — constraint fails'
    elif not n or budget=='Unknown': action='Clarify context'
    elif score < 60: action='Explore alternatives'
    elif financial=='Cash covers asking price' or financial=='Illustrative payment within cap': action='Shortlist / verify'
    else: action='Shortlist / funding unknown'
    return dict(score=score, matches=matches, total=n, checks=checks, budget=budget, financial=financial, blocked=bool(blocked or seat_fail), payment=payment, action=action)


def rank_cars(p, inventory=CARS):
    pairs=[(c,assess(c,p)) for c in inventory]
    def priority(pair):
        car, result = pair
        price = car['price']
        # For equal feasible matches, show the upper-budget option to the dealer.
        price_order = -price if p.get('budget') and result['total'] and not result['blocked'] else price
        requested = p.get('body') or []
        motorcycle_opt_in = requested == 'motorcycle' or 'motorcycle' in requested
        unsolicited_motorcycle = car.get('body') == 'motorcycle' and not motorcycle_opt_in
        return unsolicited_motorcycle, result['blocked'], -result['matches'], price_order, car['miles'], car['id']
    return sorted(pairs, key=priority)


def best_options(profile, inventory):
    ranked = rank_cars(profile, inventory)
    top, result = ranked[0]
    alternatives = (car for car, fit in ranked if not fit['blocked']
                    and fit['matches'] == result['matches'] and car['price'] < top['price']
                    and [c['match'] for c in fit['checks']] == [c['match'] for c in result['checks']])
    value = min(alternatives, key=lambda car: (car['price'], car['miles']), default=None)
    return top, result, value


def cohort():
    """Thirty synthetic buyers, same six preference checks and known cash/budget."""
    rng=random.Random(471)
    rows=[]
    for i in range(30):
        p={'budget':rng.choice([7000,8500,9500,11000,14000]),'cash':rng.choice([6500,8500,9500,12000,15000]),'payment':'cash',
           'drive':rng.choice(['AWD','AWD','FWD','RWD']), 'seats':rng.choice([2,4,5,6]),'cargo':rng.choice(['roomy','small']),
           'transmission':rng.choice(['automatic','automatic','manual']),'min_mpg':rng.choice([22,25,30,33]),'max_miles':rng.choice([90000,120000,150000])}
        if i==0: p.update(budget=12000,cash=11000,drive='AWD',seats=4,cargo='roomy',transmission='automatic',min_mpg=25,max_miles=130000)
        a=assess(TARGET,p)
        rows.append({'Buyer':f'B{i+1:02}', 'Fit (%)':a['score'], 'Matches':f"{a['matches']}/{a['total']}", 'Budget ($)':p['budget'], 'Cash ($)':p['cash'], 'Drivetrain':p['drive'], 'Seats':p['seats'], 'Action':a['action'], '_blocked':a['blocked']})
    return sorted(rows,key=lambda r:(r['_blocked'],-r['Fit (%)'],r['Buyer']))


@lru_cache(maxsize=1)
def _catalog():
    with Path(__file__).with_name("dealer_catalog.csv").open(encoding="utf-8") as source:
        cars = []
        for row in csv.DictReader(source):
            for key in ("price", "miles", "seats", "mpg"):
                row[key] = int(row[key])
            cars.append(row)
        return cars


def dealer_inventory(size=None, deal=0):
    """A fixed lot always contains the same listings in the same order."""
    cars = _catalog()
    if size is None:
        size = len(cars)
    if not 1 <= size <= len(cars):
        raise ValueError(f"Choose between 1 and {len(cars)} cars")
    if not deal:
        return cars[:size]
    # A rotated lot also offers one of each year/model before repeat units.
    rotated = cars[deal:] + cars[:deal]
    first_units, repeats = [], []
    seen = set()
    for car in rotated:
        if car["name"] in seen:
            repeats.append(car)
        else:
            seen.add(car["name"])
            first_units.append(car)
    return (first_units + repeats)[:size]
