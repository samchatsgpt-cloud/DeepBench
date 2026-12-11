import unittest, tempfile, csv
from pathlib import Path
from build_database import seed,canonical,import_csv,norm
class Tests(unittest.TestCase):
    def test_team_count(self):
        b=seed();self.assertEqual(len(b),62);self.assertEqual(sum(q['league']=='NBA' for q in b),30);self.assertEqual(sum(q['league']=='NFL' for q in b),32);self.assertEqual(len({q['id'] for q in b}),62)
    def test_history(self):
        for l,c,y,w in [('NBA','SEA',2007,'OKC'),('NBA','CHH',1999,'CHA'),('NBA','NOH',2005,'NOP'),('NBA','MNL',1950,'LAL'),('NFL','OAK',2000,'LV'),('NFL','BAL_COLTS',1975,'IND'),('NFL','HOU_OILERS',1970,'TEN')]:self.assertEqual(canonical(l,c,y),w)
        with self.assertRaises(ValueError):canonical('NBA','BAL',1950)
        with self.assertRaises(ValueError):canonical('NFL','BAL',1970)
    def test_normalization(self):self.assertEqual(norm('Nikola Jokić'),'nikolajokic')
    def test_incomplete_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.csv';p.write_text('league,team_code,season,player_id,player_name,games,season_type,source\nNBA,BOS,2020,x,Example Player,1,REG,https://example.org\n')
            with self.assertRaises(ValueError):import_csv(p,seed())
    def test_import(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.csv';f=['league','team_code','season','player_id','player_name','games','season_type','source']
            with p.open('w',newline='') as stream:
                w=csv.writer(stream);w.writerow(f)
                for q in seed():
                    for i in range(20):w.writerow([q['league'],q['code'],2024,str(i),f'Synthetic Test {i}',i+1,'REG','https://example.org'])
                    w.writerow([q['league'],q['code'],2024,'zero','Zero Games',0,'REG','https://example.org'])
            b=import_csv(p,seed());self.assertEqual(sum(len(q['answers']) for q in b),1240);self.assertTrue(all('Zero Games' not in [a['name'] for a in q['answers']] for q in b))
if __name__=='__main__':unittest.main()
