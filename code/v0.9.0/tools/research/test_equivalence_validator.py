"""Synthetic unit fixtures ONLY; never emit experimental samples or performance evidence."""
import unittest
from collections import Counter
from PIL import Image, ImageDraw
from validate_equivalence import expected_bag, equal_outside_mask, bayes_bound, MASK


class ValidatorUnit(unittest.TestCase):
    def test_hidden_fixtures(self):
        for total in (5,10):
            for label in (True,False):
                items, qty = expected_bag(total,label)
                self.assertEqual(len(items),12)
                self.assertEqual(len(qty),12)
                self.assertEqual(sum(n for item,n in zip(items,qty) if item=="health_potion"),total)
                self.assertEqual(any(n<5 for item,n in zip(items,qty) if item=="health_potion"),label)

    def test_balanced_bound(self):
        self.assertEqual(bayes_bound({"a":Counter({True:1,False:1}),"b":Counter({True:2,False:2})}),(3,0.5))

    def test_mixed_bound(self):
        self.assertEqual(bayes_bound({"a":Counter({True:1,False:1}),"b":Counter({True:2})}),(1,0.25))

    def test_empty_bound(self):
        with self.assertRaises(ValueError):
            bayes_bound({})

    def test_mask_inside(self):
        a=Image.new("RGB",(960,540),"black"); b=a.copy()
        x0,y0,x1,y1=MASK
        ImageDraw.Draw(b).rectangle((x0,y0,x1-1,y1-1),fill="white")
        self.assertTrue(equal_outside_mask(a,b))
        self.assertNotEqual(a.tobytes(),b.tobytes())

    def test_mask_outside(self):
        a=Image.new("RGB",(960,540),"black"); b=a.copy()
        b.putpixel((MASK[2],MASK[1]),(255,255,255))
        self.assertFalse(equal_outside_mask(a,b))

if __name__=="__main__":
    unittest.main(verbosity=2)
