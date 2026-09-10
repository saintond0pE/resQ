import json, unittest

class TestFrontendIntegration(unittest.TestCase):

    def setUp(self):
        with open('frontend/client/src/data/bihar_districts.json', 'r', encoding='utf-8') as f:
            self.geojson = json.load(f)
        with open('frontend/client/src/data/biharDemoData.ts', 'r', encoding='utf-8') as f:
            content = f.read()
        json_str = content.replace('export const BIHAR_DISTRICTS = ', '').strip().rstrip(';')
        self.bihar_districts = json.loads(json_str)

    def test_bihar_geojson_feature_count(self):
        self.assertEqual(len(self.geojson['features']), 39)
        unique_names = set(f['properties']['district'] for f in self.geojson['features'] if f.get('properties', {}).get('district'))
        self.assertEqual(len(unique_names), 38)

    def test_bihar_districts_dataset_count(self):
        self.assertEqual(len(self.bihar_districts), 38)

    def test_patna_default_anchor(self):
        patna = next((d for d in self.bihar_districts if d['district_name'] == 'Patna'), None)
        self.assertIsNotNone(patna)
        self.assertEqual(patna['resq_score'], 82.0)
        self.assertEqual(patna['risk_level'], 'VERY_HIGH')
        self.assertEqual(patna['confidence'], 'HIGH')
        self.assertIn('thermal', patna)
        self.assertIn('actions', patna)

    def test_gaya_extreme_risk(self):
        gaya = next((d for d in self.bihar_districts if d['district_name'] == 'Gaya'), None)
        self.assertIsNotNone(gaya)
        self.assertEqual(gaya['resq_score'], 88.5)
        self.assertEqual(gaya['risk_level'], 'EXTREME')

    def test_risk_band_coverage(self):
        bands = set(d['risk_level'] for d in self.bihar_districts)
        self.assertIn('EXTREME', bands)
        self.assertIn('VERY_HIGH', bands)
        self.assertIn('HIGH', bands)
        self.assertIn('MODERATE', bands)
        self.assertIn('LOW', bands)

if __name__ == '__main__':
    unittest.main()
