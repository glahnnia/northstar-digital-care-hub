import unittest
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dashboard_data import overview, referral_queue, referral_detail, breakdowns, location_names

class DashboardReadOnlyTests(unittest.TestCase):
    def test_overview_counts(self):
        k=overview()
        self.assertEqual(k['total'],3000)
        self.assertEqual(k['active']+k['closed'],3000)
        self.assertEqual(k['active_staff'],30)
        self.assertGreater(k['open_escalations'],0)
    def test_queue_filter(self):
        df=referral_queue(status='In Progress',priority='High')
        self.assertTrue((df.status=='In Progress').all())
        self.assertTrue((df.priority=='High').all())
    def test_search(self):
        df=referral_queue(search='NS-00001')
        self.assertEqual(len(df),1)
        self.assertEqual(df.iloc[0].referral,'NS-00001')
    def test_detail_relationship(self):
        rec, tables=referral_detail(1)
        self.assertEqual(rec['referral_id'],1)
        self.assertGreater(len(tables['needs']),0)
        self.assertGreater(len(tables['status_history']),0)
    def test_breakdowns(self):
        b=breakdowns()
        self.assertEqual(int(b['status']['count'].sum()),3000)
        self.assertEqual(int(b['needs']['count'].sum()),4760)
    def test_locations(self):
        self.assertEqual(len(location_names()),6)
    def test_snapshot_guard(self):
        with self.assertRaises(ValueError):overview(as_of='2026-01-01T00:00:00Z')

if __name__=='__main__':unittest.main()
