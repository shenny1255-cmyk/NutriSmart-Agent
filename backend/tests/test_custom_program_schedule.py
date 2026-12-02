import random
import unittest
from app.services.program_schedule import split_periods
from app.services.weighted_schedule import make_schedule,meal_key,matches

class CustomProgramTests(unittest.TestCase):
    def test_every_valid_combination(self):
        for months in range(1,13):
            for count in range(months,months*30//7+1):
                periods=split_periods(months,count)
                self.assertEqual(len(periods),count)
                self.assertEqual(sum(periods),months*30)
                self.assertTrue(all(7<=d<=30 for d in periods))
                self.assertLessEqual(max(periods)-min(periods),1)
    def test_invalid(self):
        for m,n in [(0,1),(13,13),(3,2),(3,13),(1,0)]:
            with self.assertRaises(ValueError): split_periods(m,n)
    def test_preferences_and_no_repeat_when_available(self):
        candidates=[{'meals':[{'name':f'{"Yến mạch" if i<7 else "Cơm"} {i} bữa {slot}', 'kcal':600} for slot in range(3)],'exercise':{'name':'Đi bộ' if i%2 else 'Đạp xe','duration_min':30,'calories_kcal':100}} for i in range(30)]
        out=make_schedule(candidates,7,1800,['Yến mạch'],['Đi bộ'],rng=random.Random(10))
        self.assertEqual(out['allocation']['repeated_meals'],0)
        self.assertEqual(out['allocation']['meal_preference_actual'],round(6/21,4))
        self.assertEqual(out['allocation']['exercise_preference_actual'],round(5/7,4))
        self.assertEqual(len(out['days']),7)
    def test_shortage_disclosed(self):
        candidate={'meals':[{'name':f'Cơm {i}','kcal':600} for i in range(3)],'exercise':{'name':'Đi bộ'}}
        out=make_schedule([candidate],30,1800,[],[],rng=random.Random(1))
        self.assertEqual(out['allocation']['repeated_meals'],87)
        self.assertEqual(out['allocation']['meal_preference_target'],0)
    def test_unicode(self):
        self.assertFalse(matches('Cà chua',['Cá']))
        self.assertTrue(matches('米饭 鸡肉',['鸡肉']))
        self.assertEqual(meal_key('Cơm [100g]'),meal_key('Cơm [150g]'))
if __name__=='__main__': unittest.main()
