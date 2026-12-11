import unittest
from fetch_modern import nba_row,nfl_row,minutes
class TestSources(unittest.TestCase):
    def test_nba(self):
        r=dict(comment='',minutes='PT1M30S',season_year='2023-24',game_date='2024-01-01',teamTricode='BOS',personId='1',personName='Example',gameId='0022300001')
        self.assertEqual(nba_row(r,'REG'),('NBA','BOS',2024,'1','Example','REG','0022300001'))
        self.assertIsNone(nba_row(dict(r,comment='DNP - Coach Decision'),'REG'))
        self.assertIsNone(nba_row(dict(r,minutes='0:00'),'REG'))
    def test_nfl(self):
        r=dict(offense_snaps='0',defense_snaps='0',st_snaps='1',season='2019',game_type='WC',team='OAK',pfr_player_id='a',player='Example',game_id='abc')
        self.assertEqual(nfl_row(r),('NFL','LV',2019,'a','Example','POST','abc'))
        self.assertIsNone(nfl_row(dict(r,st_snaps='0')))
    def test_minutes(self):
        self.assertEqual(minutes('2:30'),2.5)
        self.assertEqual(minutes('PT30S'),.5)
