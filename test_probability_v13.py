"""Run python -m unittest test_probability_v13 from the repository root."""
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.error import HTTPError
from datetime import datetime
import probability_engine as p
import probability_repair as r

NOW=p.parse_utc('2026-12-14T23:29:48Z')
class Clock(datetime):
    @classmethod
    def now(cls,tz=None):
        return NOW.astimezone(tz)

@patch.object(r,'datetime',Clock)
@patch.object(p,'datetime',Clock)
class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.q=dict(event_ticker='KXNBATOTAL-26DEC14ATLPHX',ticker='KXNBATOTAL-26DEC14ATLPHX-223',
            title='Full Game: Over 222.5 points scored?',status='active',close_time='2026-12-17T00:00:00Z',
            rules_primary='in the Atlanta vs Phoenix Pro Basketball game originally scheduled for Dec 14, 2026',
            observed_at_utc=NOW.isoformat(),yes_ask='0.43',yes_ask_size='2')
        self.market=dict(key='totals',last_update=NOW.isoformat(),
            outcomes=[dict(name=x,point=222.5,price=1.91) for x in ['Over','Under']])
        self.event=dict(sport_key='basketball_nba',id='abc',home_team='Phoenix Suns',away_team='Atlanta Hawks',
            commence_time='2026-12-15T02:10:00Z',bookmakers=[dict(key=k,markets=[self.market]) for k in ['a','b']])
        self.cfg=dict(weather_locations=[dict(code='MDW',lat=41.78,lon=-87.75,timezone='America/Chicago')])
    def test_dates(self):
        self.assertTrue(p.align_event(self.q,self.event))
        for d in ['13','15','16']:
            self.assertFalse(p.align_event(dict(self.q,event_ticker='KXNBATOTAL-26DEC'+d+'ATLPHX'),self.event))
        self.assertFalse(p.align_event(self.q,dict(self.event,sport_key='americanfootball_nfl')))
    def test_lines(self):
        self.assertEqual(p.market_spec(dict(self.q,series_ticker='KXNBATOTAL'),self.event)[2],222.5)
        self.assertEqual(p.market_spec(dict(series_ticker='KXNBASPREAD',title='Atlanta wins by over 1.5 points?'),self.event)[2],-1.5)
        self.assertIsNone(p.market_spec(dict(series_ticker='KXNBATOTAL',title='Over 222 points'),self.event))
    def test_supplement(self):
        def get(path,args=None):
            if args:return {'markets':[self.q]}
            return {'orderbook_fp':{'yes_dollars':[['0.40','4']],'no_dollars':[['0.57','2']]}}
        with patch.object(r.kalshi,'get',get):
            rows,diag=r.supplement_matching_sports([], [self.event],[])
        self.assertEqual(diag['quoted_supplements'],1)
        self.assertEqual(len(r.odds_evaluations(rows,[self.event],{},None)[0]),1)
        rows[0]['observed_at_utc']='2026-12-14T22:59:00Z'
        fresh,hist=r.odds_evaluations(rows,[self.event],{},None)
        self.assertFalse(fresh)
        self.assertNotIn('valuation',hist[0])
    def test_props(self):
        spec=p.player_spec(dict(series_ticker='KXNBAPTS',title='Test Player: 20+ points'))
        self.market.update(key='player_points')
        for x in self.market['outcomes']:x.update(description='Test Player',point=19.5)
        self.assertEqual(len(p.matched_book_probabilities(self.event,spec,45)),2)
        self.market['outcomes'][0]['point']=20.5
        self.assertFalse(p.matched_book_probabilities(self.event,spec,45))
    def test_old_or_future(self):
        for t in ['2026-12-14T22:00:00Z','2026-12-14T23:31:00Z']:
            self.market['last_update']=t
            self.assertFalse(p.matched_book_probabilities(self.event,('totals','Over',222.5,'total'),45))
    def test_rate_limit(self):
        with patch.object(p,'web_json',side_effect=HTTPError('',429,'limited',{},None)) as req:
            for _ in range(2):self.assertFalse(p.weather_research([],self.cfg,[],self.root))
            self.assertEqual(req.call_count,1)
    def test_cache(self):
        doc=dict(timezone='America/Chicago',daily_units={'temperature_2m_max':'°F'},
                 daily=dict(time=['2026-12-15'],temperature_2m_max=[35]))
        with patch.object(p,'web_json',return_value=doc) as req,patch.object(p,'ensure_calibration',return_value={}):
            for _ in range(2):p.weather_research([],self.cfg,[],self.root)
            self.assertEqual(req.call_count,1)
    def test_cap(self):
        cfg=dict(max_odds_api_credits_per_month=2)
        with patch.object(p,'web_json') as req:
            r.sports_odds_batch([dict(series_ticker='KXNBAGAME')],cfg,'test',self.root)
            req.assert_not_called()
