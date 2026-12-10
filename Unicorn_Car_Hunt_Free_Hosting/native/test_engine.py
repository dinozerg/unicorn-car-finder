import unittest, json
from engine import TARGET, CARS, PRESETS, assess, cohort, merge, rank_cars, monthly_payment, normalize
class Tests(unittest.TestCase):
    def test_budget_upgrade_preserves_fit_and_cash_limits(self):
        from engine import best_options
        inventory = [dict(TARGET, id=str(price), price=price) for price in (25000, 39000, 58000, 70000)]
        inventory.append(dict(TARGET, id='wrong-drive', drive='FWD', price=60000))
        for cap, expected in [(40000, 39000), (60000, 58000)]:
            top, fit, value = best_options({'drive':'AWD', 'budget':cap}, inventory)
            self.assertEqual((top['price'], fit['matches'], value['price']), (expected, 1, 25000))
        top, _, _ = best_options({'drive':'AWD','budget':60000,'payment':'cash','cash':40000}, inventory)
        self.assertEqual(top['price'], 39000)

    def test_baseline_unknown(self):
        a=assess(TARGET,{})
        self.assertIsNone(a['score']); self.assertEqual(a['budget'],'Unknown'); self.assertEqual(a['action'],'Clarify context')
        self.assertEqual(rank_cars({})[0][0]['id'],'FORESTER')
    def test_fit_and_readiness(self):
        p=PRESETS['Snow-country commuter'][0]; a=assess(TARGET,p)
        self.assertEqual(a['score'],100); self.assertEqual(a['action'],'Shortlist / verify')
        self.assertEqual(rank_cars(p)[0][0]['id'],'OUTBACK')
    def test_budget_shock(self):
        p=merge(PRESETS['Snow-country commuter'][0],{'budget':7000,'cash':7000})
        a=assess(TARGET,p); self.assertTrue(a['blocked']); self.assertEqual(a['score'],100)
    def test_student(self):
        p=PRESETS['City student'][0]; self.assertTrue(assess(TARGET,p)['blocked']); self.assertEqual(rank_cars(p)[0][0]['id'],'COROLLA')
    def test_enthusiast(self):
        self.assertEqual(rank_cars(PRESETS['Weekend enthusiast'][0])[0][0]['id'],'MIATA')
    def test_seats(self): self.assertTrue(assess(TARGET,{'seats':6})['blocked'])
    def test_context_override_clear(self):
        p=merge({'budget':12000,'drive':'AWD','seats':4},{'budget':7000,'drive':None})
        self.assertEqual(p,{'budget':7000,'seats':4})
    def test_financing(self):
        self.assertAlmostEqual(monthly_payment(10000,2000,0,40),200)
        self.assertAlmostEqual(monthly_payment(9500,1000,8,36),266.36,places=1)
        self.assertTrue(assess(TARGET,{'payment':'finance','down':1000,'apr':8,'months':36,'monthly_cap':200})['blocked'])
    def test_no_assumed_funding(self):
        a=assess(TARGET,{'budget':12000,'drive':'AWD'}); self.assertEqual(a['action'],'Shortlist / funding unknown')
    def test_invalid_fields(self):
        for field,value in [('budget',-1),('seats',4.5),('drive','jet'),('budget',True),('apr','nan')]:
            with self.assertRaises(ValueError): normalize(field,value)
    def test_cohort(self):
        rows=cohort(); self.assertEqual(len(rows),30); self.assertEqual(len(set(r['Buyer'] for r in rows)),30)
        self.assertEqual(rows[0]['Buyer'],'B01'); self.assertTrue(any(r['_blocked'] for r in rows)); self.assertTrue(any(not r['_blocked'] for r in rows)); self.assertTrue(all(r['Matches'].endswith('/6') for r in rows))
if __name__=='__main__': unittest.main(verbosity=2)
