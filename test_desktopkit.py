import unittest
from unittest.mock import patch
import desktopkit as d
class Tests(unittest.TestCase):
    def test_guard(self):
        with patch.object(d,"foreground",return_value={"handle":5,"pid":10}):
            d.guard(5,10)
            with self.assertRaises(ValueError):d.guard(6,10)
            with self.assertRaises(ValueError):d.guard(5,11)
    def test_invalid_point(self):
        with patch.object(d,"foreground",return_value={"handle":5,"pid":10}):
            with self.assertRaises(ValueError):d.guard(5,10,["x",0])
    def test_type_validation(self):
        with self.assertRaises(ValueError):d.native_type(1,2,"bad\\ntext")
        with patch.object(d,"keyboard",return_value={"dispatched":True}) as k:
            self.assertTrue(d.native_type(1,2,"A")["dispatched"])
            k.assert_called_once_with(1,2,[(0,65,4),(0,65,6)])
    def test_navigation_validation(self):
        with self.assertRaises(ValueError):d.native_key(1,2,"win+r")
        with patch.object(d,"keyboard",return_value={"dispatched":True}) as k:
            d.native_key(1,2,"tab")
            k.assert_called_once_with(1,2,[(9,0,0),(9,0,2)])
    def test_scroll_validation(self):
        with self.assertRaises(ValueError):d.native_scroll(1,2,0,0,0)
        with self.assertRaises(ValueError):d.native_scroll(1,2,0,0,6)
if __name__=="__main__":unittest.main()
